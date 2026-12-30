"""Job ingestao-externo: clima das cidades com loja e feriados (card COL-013).

    Open-Meteo -> externo/clima/AAAA-MM-DD/  -> raw_externo.clima_diario
    BrasilAPI  -> externo/feriados/AAAA/     -> raw_externo.feriados

Uso, a partir da raiz do repositório:
    python -m ingestao.jobs.externo.main --data 2026-11-01
    python -m ingestao.jobs.externo.main --data 2026-11-01 --data-final 2026-11-30

POR QUE É IDEMPOTENTE: o arquivo da landing tem nome fixo por data (ou por ano)
e é sobrescrito; no BigQuery, WRITE_TRUNCATE troca só a partição do dia (clima)
ou do ano (feriados). Rodar de novo troca o conteúdo, não soma.

NADA PELA METADE: o dia só é gravado depois que todas as cidades foram
conferidas. Se um dia do período falhar, o job para ali; os dias anteriores
ficam gravados, e basta rodar de novo.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import time
from datetime import UTC, date, datetime, timedelta, timezone

from google.cloud import bigquery, storage

from ingestao.carregadores import comum
from ingestao.carregadores.comum import ErroCarga
from ingestao.jobs.externo import apis

logger = logging.getLogger("ingestao_externo")

CARD = "col-013"
FUSO_BRASILIA = timezone(timedelta(hours=-3))  # sem horário de verão desde 2019

# A Open-Meteo aceita 600 chamadas por minuto, e cada cidade pode contar como
# uma. Com 34 cidades, 4 segundos entre os dias mantém o job abaixo do limite.
PAUSA_ENTRE_DIAS = 4

# O Cloud Run preenche esta variável com o segredo webhook-alertas
VARIAVEL_WEBHOOK = "WEBHOOK_ALERTAS"

TABELA_CLIMA = "raw_externo.clima_diario"
TABELA_FERIADOS = "raw_externo.feriados"

SCHEMA_CLIMA = [
    bigquery.SchemaField("data", "DATE", "REQUIRED", description="Dia do clima"),
    bigquery.SchemaField("cidade", "STRING", "REQUIRED", description="Cidade"),
    bigquery.SchemaField("uf", "STRING", "REQUIRED", description="Sigla do estado"),
    bigquery.SchemaField("latitude", "FLOAT", description="Latitude pedida à API"),
    bigquery.SchemaField("longitude", "FLOAT", description="Longitude pedida à API"),
    bigquery.SchemaField(
        "temperature_2m_max", "FLOAT", description="Temperatura máxima, em °C"
    ),
    bigquery.SchemaField(
        "temperature_2m_min", "FLOAT", description="Temperatura mínima, em °C"
    ),
    bigquery.SchemaField(
        "precipitation_sum", "FLOAT", description="Precipitação total, em mm"
    ),
    *comum.SCHEMA_CONTROLE,
]
SCHEMA_FERIADOS = [
    bigquery.SchemaField("date", "DATE", "REQUIRED", description="Dia do feriado"),
    bigquery.SchemaField("name", "STRING", description="Nome do feriado"),
    bigquery.SchemaField("type", "STRING", description="Tipo, como national"),
    bigquery.SchemaField("weekday", "STRING", description="Dia da semana"),
    *comum.SCHEMA_CONTROLE,
]


# ---------- Cidades ----------


def ler_cidades(cliente: bigquery.Client, projeto: str) -> list[apis.Cidade]:
    """Cidades distintas do cadastro (há cidades com mais de uma loja)."""
    consulta = f"""
        SELECT
          cidade,
          uf,
          ROUND(AVG(latitude), 4) AS latitude,
          ROUND(AVG(longitude), 4) AS longitude
        FROM `{projeto}.raw_vendas.lojas`
        GROUP BY cidade, uf
        ORDER BY uf, cidade
    """
    configuracao = bigquery.QueryJobConfig(
        maximum_bytes_billed=100 * 1024 * 1024,  # trava de custo: 100 MiB
        labels={"time": "dados", "projeto": "colheita", "card": CARD},
    )
    linhas = list(cliente.query(consulta, job_config=configuracao).result())
    if not linhas:
        raise ErroCarga("raw_vendas.lojas está vazia; carregue os cadastros antes")

    cidades = []
    for linha in linhas:
        if None in (linha.cidade, linha.uf, linha.latitude, linha.longitude):
            raise ErroCarga(
                f"cidade incompleta em raw_vendas.lojas: {linha.cidade}/{linha.uf}"
            )
        cidades.append(
            apis.Cidade(linha.cidade, linha.uf, linha.latitude, linha.longitude)
        )
    return cidades


# ---------- Gravação ----------


def gravar_landing(
    cliente: storage.Client, bucket: str, caminho: str, linhas: list[dict]
) -> str:
    """Grava JSON Lines (um JSON por linha) e devolve o endereço do arquivo."""
    texto = "".join(json.dumps(linha, ensure_ascii=False) + "\n" for linha in linhas)
    cliente.bucket(bucket).blob(caminho).upload_from_string(
        texto.encode("utf-8"), content_type="application/x-ndjson"
    )
    return f"gs://{bucket}/{caminho}"


def carregar_raw(
    cliente: bigquery.Client,
    destino: str,
    schema: list[bigquery.SchemaField],
    coluna_particao: str,
    tipo_particao: str,
    linhas: list[dict],
    arquivo_origem: str,
) -> int:
    """Troca a partição de destino pelas linhas. Devolve quantas carregou."""
    carregado_em = datetime.now(UTC).isoformat()
    completas = [
        {**linha, "_arquivo_origem": arquivo_origem, "_carregado_em": carregado_em}
        for linha in linhas
    ]
    configuracao = comum.configurar_carga(schema, CARD, coluna_particao, tipo_particao)
    job = cliente.load_table_from_json(completas, destino, job_config=configuracao)
    job.result()  # espera terminar; se o BigQuery recusar, levanta exceção aqui
    return job.output_rows


def carregar_clima(
    cliente_storage: storage.Client,
    cliente_bq: bigquery.Client,
    ambiente: str,
    cidades: list[apis.Cidade],
    data_ref: date,
) -> int:
    inicio = time.monotonic()
    linhas = apis.buscar_clima(cidades, data_ref)
    arquivo = gravar_landing(
        cliente_storage,
        comum.nome_do_bucket(ambiente),
        f"externo/clima/{data_ref}/clima_{data_ref}.jsonl",
        linhas,
    )
    tabela = f"{comum.PROJETOS[ambiente]}.{TABELA_CLIMA}"
    carregadas = carregar_raw(
        cliente_bq,
        comum.destino_da_particao(tabela, data_ref),
        SCHEMA_CLIMA,
        "data",
        comum.POR_DIA,
        linhas,
        arquivo,
    )
    registrar("clima carregado", inicio, tabela, arquivo, carregadas, data=data_ref)
    return carregadas


def carregar_feriados(
    cliente_storage: storage.Client,
    cliente_bq: bigquery.Client,
    ambiente: str,
    ano: int,
) -> int:
    inicio = time.monotonic()
    linhas = apis.buscar_feriados(ano)
    arquivo = gravar_landing(
        cliente_storage,
        comum.nome_do_bucket(ambiente),
        f"externo/feriados/{ano}/feriados_{ano}.jsonl",
        linhas,
    )
    tabela = f"{comum.PROJETOS[ambiente]}.{TABELA_FERIADOS}"
    carregadas = carregar_raw(
        cliente_bq,
        f"{tabela}${ano}",  # partição por ano
        SCHEMA_FERIADOS,
        "date",
        comum.POR_ANO,
        linhas,
        arquivo,
    )
    registrar("feriados carregados", inicio, tabela, arquivo, carregadas, ano=ano)
    return carregadas


def registrar(
    mensagem: str, inicio: float, tabela: str, arquivo: str, linhas: int, **referencia
) -> None:
    campos = {
        **referencia,
        "tabela": tabela,
        "arquivo_origem": arquivo,
        "linhas_carregadas": linhas,
        "duracao_segundos": round(time.monotonic() - inicio, 2),
    }
    logger.info(mensagem, extra={"campos": campos})


# ---------- Função principal ----------


def validar_periodo(data_inicial: date, data_final: date, hoje: date) -> None:
    if data_final < data_inicial:
        raise ErroCarga(f"data final {data_final} é anterior à inicial {data_inicial}")
    if data_final >= hoje:
        raise ErroCarga(f"o dia {data_final} ainda não terminou; use até ontem")


def ingerir(
    data_inicial: date,
    data_final: date,
    ambiente: str = "dev",
    cliente_storage: storage.Client | None = None,
    cliente_bq: bigquery.Client | None = None,
) -> dict:
    """Carrega feriados e clima do período. Devolve um resumo."""
    inicio = time.monotonic()
    validar_periodo(data_inicial, data_final, datetime.now(FUSO_BRASILIA).date())
    cliente_storage, cliente_bq = comum.criar_clientes(
        ambiente, cliente_storage, cliente_bq
    )
    projeto = comum.PROJETOS[ambiente]
    cidades = ler_cidades(cliente_bq, projeto)
    comum.garantir_tabela(
        cliente_bq,
        f"{projeto}.{TABELA_CLIMA}",
        SCHEMA_CLIMA,
        "Clima diário por cidade com loja (Open-Meteo, CC-BY 4.0), como chegou",
        ambiente,
        "data",
    )
    comum.garantir_tabela(
        cliente_bq,
        f"{projeto}.{TABELA_FERIADOS}",
        SCHEMA_FERIADOS,
        "Feriados nacionais por ano (BrasilAPI), como chegaram",
        ambiente,
        "date",
        comum.POR_ANO,
    )

    feriados = 0
    for ano in range(data_inicial.year, data_final.year + 1):
        feriados += carregar_feriados(cliente_storage, cliente_bq, ambiente, ano)

    clima = 0
    dias = (data_final - data_inicial).days + 1
    for numero in range(dias):
        if numero > 0:
            time.sleep(PAUSA_ENTRE_DIAS)
        dia = data_inicial + timedelta(days=numero)
        clima += carregar_clima(cliente_storage, cliente_bq, ambiente, cidades, dia)

    resumo = {
        "ambiente": ambiente,
        "data_inicial": data_inicial,
        "data_final": data_final,
        "dias": dias,
        "cidades": len(cidades),
        "linhas_clima": clima,
        "linhas_feriados": feriados,
        "duracao_segundos": round(time.monotonic() - inicio, 2),
    }
    logger.info("carga concluída", extra={"campos": resumo})
    return resumo


# ---------- Aviso no Discord ----------


def montar_aviso(
    data_inicial: date, data_final: date, ambiente: str, resumo: dict | None
) -> str:
    periodo = f"{data_inicial:%d/%m/%Y}"
    if data_final != data_inicial:
        periodo += f" a {data_final:%d/%m/%Y}"
    titulo = f"**ingestao-externo** ({ambiente}) · {periodo}"
    if resumo is None:
        return f"❌ {titulo}\nFalhou. Veja o motivo nos logs do job."
    return (
        f"✅ {titulo}\n"
        f"Clima: {resumo['linhas_clima']} linhas "
        f"({resumo['cidades']} cidades × {resumo['dias']} dia(s))\n"
        f"Feriados: {resumo['linhas_feriados']} linhas\n"
        f"Duração: {resumo['duracao_segundos']:.0f} s"
    )


def publicar_aviso(texto: str) -> bool:
    """Publica no canal. Se o aviso falhar, registra e segue: o dado já está salvo."""
    webhook = os.environ.get(VARIAVEL_WEBHOOK, "").strip()
    if not webhook:
        logger.warning("aviso não enviado: webhook não configurado")
        return False
    try:
        apis.chamar(
            "POST",
            webhook,
            "Discord",
            # "parse" vazio: a mensagem nunca marca pessoas do canal
            json={"content": texto, "allowed_mentions": {"parse": []}},
        )
    except ErroCarga as erro:
        logger.warning("aviso não enviado", extra={"campos": {"erro": str(erro)}})
        return False
    logger.info("aviso enviado")
    return True


# ---------- Linha de comando ----------


class LeitorArgumentos(argparse.ArgumentParser):
    """Argumento inválido também vira log de erro em JSON (o COL-024 usa isso)."""

    def error(self, message: str) -> None:
        logger.error("argumentos inválidos", extra={"campos": {"erro": message}})
        sys.exit(2)


def main(argv: list[str] | None = None) -> int:
    comum.configurar_logs(logger)
    parser = LeitorArgumentos(description="Carrega clima e feriados na raw.")
    parser.add_argument(
        "--data", type=comum.ler_data, required=True, help="data de referência"
    )
    parser.add_argument(
        "--data-final",
        type=comum.ler_data,
        help="último dia, para carregar um período (padrão: só o dia de --data)",
    )
    parser.add_argument("--ambiente", choices=sorted(comum.PROJETOS), default="dev")
    args = parser.parse_args(argv)
    data_final = args.data_final or args.data

    resumo: dict = {}
    codigo = comum.executar(
        logger,
        lambda: resumo.update(ingerir(args.data, data_final, args.ambiente)),
        {
            "data_inicial": args.data,
            "data_final": data_final,
            "ambiente": args.ambiente,
        },
    )
    publicar_aviso(montar_aviso(args.data, data_final, args.ambiente, resumo or None))
    return codigo


if __name__ == "__main__":
    sys.exit(main())
