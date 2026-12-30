"""Conversa com as APIs externas: Open-Meteo (clima) e BrasilAPI (feriados).

Aqui só entra o que é "pedir, conferir e devolver". Quem grava na landing e no
BigQuery é o main.py.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from datetime import date

import requests

from ingestao.carregadores.comum import ErroCarga

logger = logging.getLogger("ingestao_externo")

URL_CLIMA = "https://archive-api.open-meteo.com/v1/archive"
URL_FERIADOS = "https://brasilapi.com.br/api/feriados/v1"

# Nomes originais da API: a raw guarda o dado como chegou
VARIAVEIS_CLIMA = ["temperature_2m_max", "temperature_2m_min", "precipitation_sum"]
CAMPOS_FERIADO = ["date", "name", "type", "weekday"]

# O mesmo "dia" das vendas, para todas as cidades
FUSO = "America/Sao_Paulo"

# Espera antes de cada nova tentativa, em segundos. A soma passa de 1 minuto,
# que é a janela do limite de chamadas da Open-Meteo.
ESPERAS = [2, 4, 8, 16, 32]
ESPERA_MAXIMA = 60
TEMPO_LIMITE = 30  # segundos sem resposta até desistir da tentativa

CABECALHOS = {"User-Agent": "colheita-projeto-de-estudo/1.0"}


@dataclass(frozen=True)
class Cidade:
    nome: str
    uf: str
    latitude: float
    longitude: float


# ---------- Chamada HTTP com nova tentativa ----------


def vale_repetir(status: int) -> bool:
    """429 = chamadas demais; 5xx = falha do servidor. Os dois podem passar."""
    return status == 429 or status >= 500


def segundos_de_espera(resposta: requests.Response | None, padrao: int) -> int:
    """Respeita o cabeçalho Retry-After, se a API disser quanto esperar."""
    pedido = resposta.headers.get("Retry-After", "") if resposta is not None else ""
    if pedido.isdigit():
        return min(max(int(pedido), padrao), ESPERA_MAXIMA)
    return padrao


def chamar(metodo: str, url: str, servico: str, **opcoes) -> requests.Response:
    """Faz a chamada, repetindo com espera crescente em 429, 5xx e queda de rede.

    As mensagens citam só o nome do serviço, nunca a URL: a do webhook é segredo,
    e as exceções da biblioteca requests trazem a URL no texto.
    """
    for espera in [*ESPERAS, None]:  # None = última tentativa
        resposta = None
        try:
            resposta = requests.request(
                metodo, url, headers=CABECALHOS, timeout=TEMPO_LIMITE, **opcoes
            )
        except (requests.ConnectionError, requests.Timeout) as erro:
            motivo = type(erro).__name__
        except requests.RequestException as erro:
            # "from None" descarta a exceção original, que traz a URL
            raise ErroCarga(f"{servico}: {type(erro).__name__}") from None
        else:
            if resposta.ok:
                return resposta
            motivo = f"HTTP {resposta.status_code}"
            if not vale_repetir(resposta.status_code):
                raise ErroCarga(f"{servico}: {motivo}{explicacao(resposta)}")

        if espera is None:
            break
        segundos = segundos_de_espera(resposta, espera)
        logger.warning(
            "nova tentativa",
            extra={
                "campos": {
                    "servico": servico,
                    "motivo": motivo,
                    "espera_segundos": segundos,
                }
            },
        )
        time.sleep(segundos)

    tentativas = len(ESPERAS) + 1
    raise ErroCarga(f"{servico}: sem sucesso em {tentativas} tentativas ({motivo})")


def explicacao(resposta: requests.Response) -> str:
    """Texto do erro que a API mandou, se houver."""
    try:
        corpo = resposta.json()
    except ValueError:
        return ""
    if not isinstance(corpo, dict):
        return ""
    texto = corpo.get("reason") or corpo.get("message")
    return f" ({texto})" if texto else ""


def ler_json(resposta: requests.Response, servico: str) -> object:
    try:
        return resposta.json()
    except ValueError:
        raise ErroCarga(f"{servico}: a resposta não é JSON") from None


# ---------- Clima ----------


def buscar_clima(cidades: list[Cidade], data_ref: date) -> list[dict]:
    """Uma chamada só, com todas as cidades. Devolve uma linha por cidade."""
    servico = "Open-Meteo"
    resposta = chamar(
        "GET",
        URL_CLIMA,
        servico,
        params={
            "latitude": ",".join(str(c.latitude) for c in cidades),
            "longitude": ",".join(str(c.longitude) for c in cidades),
            "start_date": data_ref.isoformat(),
            "end_date": data_ref.isoformat(),
            "daily": ",".join(VARIAVEIS_CLIMA),
            "timezone": FUSO,
        },
    )
    corpo = ler_json(resposta, servico)
    # Com várias cidades vem uma lista; com uma só, um objeto solto
    blocos = corpo if isinstance(corpo, list) else [corpo]
    if len(blocos) != len(cidades):
        raise ErroCarga(
            f"{servico}: vieram {len(blocos)} cidades, esperadas {len(cidades)}"
        )
    return [
        linha_do_clima(posicao, cidade, bloco, data_ref)
        for posicao, (cidade, bloco) in enumerate(zip(cidades, blocos, strict=True))
    ]


def linha_do_clima(posicao: int, cidade: Cidade, bloco: dict, data_ref: date) -> dict:
    """Liga a resposta à cidade pela ordem do pedido e confere os valores.

    A coordenada não serve para ligar: a API devolve o ponto da grade dela.
    """
    onde = f"Open-Meteo: {cidade.nome}/{cidade.uf} em {data_ref}"
    # location_id é a posição no pedido; a primeira cidade vem sem ele
    if bloco.get("location_id", 0) != posicao:
        raise ErroCarga(f"{onde}: resposta fora de ordem")

    diario = bloco.get("daily") or {}
    if diario.get("time") != [data_ref.isoformat()]:
        raise ErroCarga(f"{onde}: a API devolveu outra data: {diario.get('time')}")

    linha = {
        "data": data_ref.isoformat(),
        "cidade": cidade.nome,
        "uf": cidade.uf,
        "latitude": cidade.latitude,
        "longitude": cidade.longitude,
    }
    for variavel in VARIAVEIS_CLIMA:
        valores = diario.get(variavel) or [None]
        if valores[0] is None:
            raise ErroCarga(
                f"{onde}: {variavel} ainda sem valor. Nada foi gravado; "
                "rode de novo mais tarde"
            )
        linha[variavel] = valores[0]
    return linha


# ---------- Feriados ----------


def buscar_feriados(ano: int) -> list[dict]:
    """Feriados nacionais do ano, com os campos originais da API."""
    servico = "BrasilAPI"
    corpo = ler_json(chamar("GET", f"{URL_FERIADOS}/{ano}", servico), servico)
    if not isinstance(corpo, list) or not corpo:
        raise ErroCarga(f"{servico}: nenhum feriado para {ano}")

    linhas = [{campo: item.get(campo) for campo in CAMPOS_FERIADO} for item in corpo]
    datas = [linha["date"] for linha in linhas]
    if any(not str(dia).startswith(f"{ano}-") for dia in datas):
        raise ErroCarga(f"{servico}: veio feriado sem data ou fora de {ano}")
    # A chave é a data: "Carnaval" aparece duas vezes (segunda e terça)
    if len(set(datas)) != len(datas):
        logger.warning(
            "feriados com data repetida",
            extra={"campos": {"ano": ano, "linhas": len(datas)}},
        )
    return linhas
