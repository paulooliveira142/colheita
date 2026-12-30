"""Testes do job ingestao-externo (COL-013).

Usam dublês no lugar das APIs, do Cloud Storage, do BigQuery e do Discord.
Nenhum teste acessa a internet nem espera de verdade.

Rodar a partir da raiz do repositório:  python -m pytest ingestao
"""

import json
from datetime import date
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
import requests

from ingestao.carregadores.comum import ErroCarga
from ingestao.jobs.externo import apis, main
from ingestao.jobs.externo.apis import Cidade

DIA = date(2026, 11, 1)
SP = Cidade("São Paulo", "SP", -23.5505, -46.6333)
POA = Cidade("Porto Alegre", "RS", -30.0346, -51.2177)
WEBHOOK = "https://discord.example/api/webhooks/123/valor-secreto"


# ---------- Dublês ----------


def resposta(status: int = 200, corpo=None, cabecalhos: dict | None = None):
    r = requests.Response()
    r.status_code = status
    r.headers.update(cabecalhos or {})
    r._content = b"" if corpo is None else json.dumps(corpo).encode()
    return r


def bloco(posicao: int = 0, dia: date = DIA, **valores) -> dict:
    """Uma cidade no formato da Open-Meteo (a primeira vem sem location_id)."""
    diario = {
        "time": [dia.isoformat()],
        "temperature_2m_max": [27.8],
        "temperature_2m_min": [16.5],
        "precipitation_sum": [17.8],
        **{chave: [valor] for chave, valor in valores.items()},
    }
    # A API devolve o ponto da grade dela, não a coordenada pedida
    corpo = {"latitude": -23.514938, "longitude": -46.610504, "daily": diario}
    return corpo if posicao == 0 else {**corpo, "location_id": posicao}


def feriados(ano: int = 2026) -> list[dict]:
    return [
        {"date": f"{ano}-{d}", "name": n, "type": "national", "weekday": s}
        for d, n, s in [
            ("02-16", "Carnaval", "segunda-feira"),
            ("02-17", "Carnaval", "terça-feira"),
            ("11-20", "Dia da consciência negra", "sexta-feira"),
        ]
    ]


@pytest.fixture
def esperas(monkeypatch) -> list[int]:
    """Troca o sleep por uma lista com as esperas pedidas."""
    pedidas: list[int] = []
    monkeypatch.setattr("time.sleep", pedidas.append)
    return pedidas


@pytest.fixture
def http(monkeypatch, esperas) -> MagicMock:
    duble = MagicMock()
    monkeypatch.setattr(requests, "request", duble)
    return duble


@pytest.fixture
def internet(http) -> MagicMock:
    """APIs e Discord funcionando, para testar o job inteiro."""

    def responder(metodo, url, **opcoes):
        if url == apis.URL_CLIMA:
            dia = date.fromisoformat(opcoes["params"]["start_date"])
            quantas = len(opcoes["params"]["latitude"].split(","))
            return resposta(corpo=[bloco(n, dia) for n in range(quantas)])
        if url.startswith(apis.URL_FERIADOS):
            return resposta(corpo=feriados(int(url[-4:])))
        return resposta(204)

    http.side_effect = responder
    return http


@pytest.fixture
def nuvem(monkeypatch) -> SimpleNamespace:
    """Cloud Storage e BigQuery falsos, que guardam o que recebem."""
    arquivos: dict[str, str] = {}
    particoes: dict[str, list[dict]] = {}
    storage, bq = MagicMock(), MagicMock()

    def blob(caminho):
        b = MagicMock()
        b.upload_from_string.side_effect = lambda dados, content_type: (
            arquivos.__setitem__(caminho, dados.decode())
        )
        return b

    def carregar(linhas, destino, job_config):
        assert job_config.write_disposition == "WRITE_TRUNCATE"
        particoes[destino] = linhas  # trocar, e não somar
        return MagicMock(output_rows=len(linhas))

    storage.bucket.return_value.blob.side_effect = blob
    bq.load_table_from_json.side_effect = carregar
    bq.query.return_value.result.return_value = [
        SimpleNamespace(
            cidade=c.nome, uf=c.uf, latitude=c.latitude, longitude=c.longitude
        )
        for c in (SP, POA)
    ]
    monkeypatch.setattr(main.comum, "criar_clientes", lambda *_: (storage, bq))
    return SimpleNamespace(arquivos=arquivos, particoes=particoes, bq=bq)


def logs(capsys) -> list[dict]:
    return [json.loads(linha) for linha in capsys.readouterr().out.splitlines()]


# ---------- Nova tentativa ----------


@pytest.mark.parametrize("status", [429, 500, 503])
def test_429_e_5xx_repetem_com_espera_crescente(http, esperas, status):
    http.side_effect = [resposta(status), resposta(status), resposta(corpo=[])]
    apis.chamar("GET", "https://api", "API")
    assert http.call_count == 3
    assert esperas == [2, 4]


def test_queda_de_rede_tambem_repete(http, esperas):
    http.side_effect = [requests.ConnectionError(), requests.Timeout(), resposta()]
    apis.chamar("GET", "https://api", "API")
    assert esperas == [2, 4]


def test_desiste_depois_da_ultima_tentativa(http, esperas):
    http.return_value = resposta(429)
    with pytest.raises(ErroCarga, match=r"6 tentativas \(HTTP 429\)"):
        apis.chamar("GET", "https://api", "API")
    assert esperas == [2, 4, 8, 16, 32]
    assert sum(esperas) > 60  # passa da janela de 1 minuto do limite


def test_erro_400_falha_na_hora_com_o_motivo_da_api(http, esperas):
    http.return_value = resposta(400, {"error": True, "reason": "Latitude must be"})
    with pytest.raises(ErroCarga, match="HTTP 400 .*Latitude must be"):
        apis.chamar("GET", "https://api", "API")
    assert http.call_count == 1
    assert esperas == []


@pytest.mark.parametrize(
    ("retry_after", "espera"), [("10", 10), ("1", 2), ("9999", 60), ("amanhã", 2)]
)
def test_respeita_retry_after_com_limite(http, esperas, retry_after, espera):
    http.side_effect = [resposta(429, None, {"Retry-After": retry_after}), resposta()]
    apis.chamar("GET", "https://api", "API")
    assert esperas == [espera]


# ---------- Clima ----------


def test_clima_liga_cidade_pela_ordem_e_guarda_a_coordenada_da_loja(http):
    http.return_value = resposta(
        corpo=[bloco(0), bloco(1, temperature_2m_max=28.1, precipitation_sum=0.0)]
    )
    sp, poa = apis.buscar_clima([SP, POA], DIA)

    assert sp == {
        "data": "2026-11-01",
        "cidade": "São Paulo",
        "uf": "SP",
        "latitude": -23.5505,
        "longitude": -46.6333,
        "temperature_2m_max": 27.8,
        "temperature_2m_min": 16.5,
        "precipitation_sum": 17.8,
    }
    assert (poa["cidade"], poa["temperature_2m_max"]) == ("Porto Alegre", 28.1)
    assert poa["precipitation_sum"] == 0.0  # zero é valor, não é falta de dado

    parametros = http.call_args.kwargs["params"]
    assert parametros["latitude"] == "-23.5505,-30.0346"
    assert parametros["start_date"] == parametros["end_date"] == "2026-11-01"
    assert parametros["timezone"] == "America/Sao_Paulo"


def test_clima_de_uma_cidade_vem_como_objeto_solto(http):
    http.return_value = resposta(corpo=bloco())
    assert len(apis.buscar_clima([SP], DIA)) == 1


@pytest.mark.parametrize(
    ("corpo", "mensagem"),
    [
        ([bloco(0)], "vieram 1 cidades, esperadas 2"),
        ([bloco(0), bloco(2)], "fora de ordem"),
        ([bloco(0), bloco(1, date(2026, 11, 2))], "outra data"),
        ([bloco(0), bloco(1, temperature_2m_min=None)], "ainda sem valor"),
    ],
)
def test_clima_com_problema_e_recusado(http, corpo, mensagem):
    http.return_value = resposta(corpo=corpo)
    with pytest.raises(ErroCarga, match=mensagem):
        apis.buscar_clima([SP, POA], DIA)


def test_resposta_que_nao_e_json(http):
    http.return_value = resposta()  # corpo vazio
    with pytest.raises(ErroCarga, match="não é JSON"):
        apis.buscar_clima([SP], DIA)


# ---------- Feriados ----------


def test_feriados_mantem_os_dois_carnavais(http):
    http.return_value = resposta(corpo=feriados())
    linhas = apis.buscar_feriados(2026)
    assert [linha["name"] for linha in linhas].count("Carnaval") == 2
    assert http.call_args.args == ("GET", f"{apis.URL_FERIADOS}/2026")


@pytest.mark.parametrize("corpo", [[], {"erro": 1}, feriados(2025), [{"name": "x"}]])
def test_feriados_invalidos_sao_recusados(http, corpo):
    http.return_value = resposta(corpo=corpo)
    with pytest.raises(ErroCarga):
        apis.buscar_feriados(2026)


# ---------- Job inteiro ----------


def test_grava_landing_e_raw(internet, nuvem):
    resumo = main.ingerir(DIA, DIA)

    clima = nuvem.arquivos["externo/clima/2026-11-01/clima_2026-11-01.jsonl"]
    linhas = [json.loads(linha) for linha in clima.splitlines()]
    assert [linha["cidade"] for linha in linhas] == ["São Paulo", "Porto Alegre"]
    assert "externo/feriados/2026/feriados_2026.jsonl" in nuvem.arquivos

    assert set(nuvem.particoes) == {
        "colheita-dev-po14.raw_externo.clima_diario$20261101",
        "colheita-dev-po14.raw_externo.feriados$2026",
    }
    for destino, carregadas in nuvem.particoes.items():
        schema = main.SCHEMA_CLIMA if "clima" in destino else main.SCHEMA_FERIADOS
        for linha in carregadas:
            assert set(linha) == {campo.name for campo in schema}
            assert linha["_arquivo_origem"].startswith("gs://colheita-dev-po14-landing")
    assert (resumo["linhas_clima"], resumo["linhas_feriados"]) == (2, 3)


def test_rodar_duas_vezes_nao_duplica(internet, nuvem):
    main.ingerir(DIA, DIA)
    arquivos = dict(nuvem.arquivos)
    contagem = {destino: len(x) for destino, x in nuvem.particoes.items()}
    main.ingerir(DIA, DIA)
    assert nuvem.arquivos == arquivos
    assert {destino: len(x) for destino, x in nuvem.particoes.items()} == contagem


def test_tabelas_particionadas_por_dia_e_por_ano(internet, nuvem):
    main.ingerir(DIA, DIA)
    criadas = [chamada.args[0] for chamada in nuvem.bq.create_table.call_args_list]
    assert {t.table_id: t.time_partitioning.type_ for t in criadas} == {
        "clima_diario": "DAY",
        "feriados": "YEAR",
    }


def test_periodo_busca_feriados_uma_vez_por_ano(internet, nuvem, esperas):
    resumo = main.ingerir(date(2025, 12, 30), date(2026, 1, 2))
    urls = [chamada.args[1] for chamada in internet.call_args_list]
    assert urls.count(apis.URL_CLIMA) == resumo["dias"] == 4
    assert [u[-4:] for u in urls if u != apis.URL_CLIMA] == ["2025", "2026"]
    assert esperas == [main.PAUSA_ENTRE_DIAS] * 3


def test_dia_incompleto_nao_grava_clima(http, nuvem):
    http.side_effect = [
        resposta(corpo=feriados()),
        resposta(corpo=[bloco(0), bloco(1, precipitation_sum=None)]),
    ]
    with pytest.raises(ErroCarga):
        main.ingerir(DIA, DIA)
    assert not [caminho for caminho in nuvem.arquivos if "clima" in caminho]
    assert not [destino for destino in nuvem.particoes if "clima" in destino]


def test_cadastro_vazio_falha(internet, nuvem):
    nuvem.bq.query.return_value.result.return_value = []
    with pytest.raises(ErroCarga, match="vazia"):
        main.ingerir(DIA, DIA)


def test_periodo_invalido():
    hoje = date(2026, 11, 10)
    main.validar_periodo(DIA, date(2026, 11, 9), hoje)  # ontem pode
    with pytest.raises(ErroCarga, match="ainda não terminou"):
        main.validar_periodo(DIA, hoje, hoje)
    with pytest.raises(ErroCarga, match="anterior"):
        main.validar_periodo(date(2026, 11, 2), DIA, hoje)


# ---------- Aviso e linha de comando ----------


def test_sucesso_publica_resumo(internet, nuvem, monkeypatch, capsys):
    monkeypatch.setenv(main.VARIAVEL_WEBHOOK, WEBHOOK + "\n")
    assert main.main(["--data", "2026-11-01"]) == 0

    metodo, url = internet.call_args.args
    assert (metodo, url) == ("POST", WEBHOOK)  # sem a quebra de linha
    texto = internet.call_args.kwargs["json"]["content"]
    assert texto.startswith("✅")
    assert "01/11/2026" in texto
    assert "2 linhas (2 cidades × 1 dia(s))" in texto
    assert "valor-secreto" not in capsys.readouterr().out


def test_falha_avisa_e_devolve_1(http, nuvem, monkeypatch, capsys):
    monkeypatch.setenv(main.VARIAVEL_WEBHOOK, WEBHOOK)
    http.side_effect = [resposta(400), resposta(204)]
    assert main.main(["--data", "2026-11-01"]) == 1
    assert http.call_args.kwargs["json"]["content"].startswith("❌")
    assert "ERROR" in [linha["severity"] for linha in logs(capsys)]


@pytest.mark.parametrize(
    "problema",
    [
        requests.ConnectionError(f"falha em {WEBHOOK}"),
        requests.exceptions.InvalidURL(f"falha em {WEBHOOK}"),
        resposta(404, {"message": "Unknown Webhook"}),
    ],
)
def test_aviso_com_problema_nao_derruba_nem_vaza(http, monkeypatch, capsys, problema):
    main.comum.configurar_logs(main.logger)
    monkeypatch.setenv(main.VARIAVEL_WEBHOOK, WEBHOOK)
    http.side_effect = lambda *_, **__: (
        problema if isinstance(problema, requests.Response) else levantar(problema)
    )
    assert main.publicar_aviso("oi") is False
    saida = capsys.readouterr().out
    assert "aviso não enviado" in saida
    assert "valor-secreto" not in saida


def levantar(erro: Exception):
    raise erro


def test_sem_webhook_so_registra(http, monkeypatch):
    monkeypatch.delenv(main.VARIAVEL_WEBHOOK, raising=False)
    assert main.publicar_aviso("oi") is False
    http.assert_not_called()


@pytest.mark.parametrize("argumentos", [[], ["--data", "2026-13-99"]])
def test_argumento_invalido_vira_log_de_erro(capsys, argumentos):
    with pytest.raises(SystemExit) as saida:
        main.main(argumentos)
    assert saida.value.code == 2
    assert logs(capsys)[0]["severity"] == "ERROR"
