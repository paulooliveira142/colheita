"""Carregador diário de vendas (card COL-012).

Lê o Parquet de UM dia na landing e grava em raw_vendas.itens_pedido:

    gs://<projeto>-landing/vendas/AAAA-MM-DD/vendas_AAAA-MM-DD.parquet
        -> <projeto>.raw_vendas.itens_pedido (partição AAAA-MM-DD)

Uso, a partir da raiz do repositório:
    python -m ingestao.carregadores.vendas --data 2026-11-01 --ambiente dev

PARTIÇÃO = DATA DO ARQUIVO, não data da venda. O arquivo de 05/11 traz as
vendas de 05/11 e também cancelamentos de vendas de dias anteriores. Tudo vai
para a partição 05/11 (coluna data_arquivo). Se a partição fosse a data da
venda, recarregar um dia mexeria em várias partições e a carga deixaria de
ser idempotente.

TODAS AS VERSÕES FICAM: um item "pago" em um dia e "cancelado" em outro são
duas linhas na raw. Escolher a mais recente é trabalho da trusted (COL-017).

IDEMPOTÊNCIA E ORDEM: iguais às do estoque. A carga troca só a partição do
dia (WRITE_TRUNCATE), e todas as validações acontecem antes dela.
"""

from __future__ import annotations

import argparse
import io
import logging
import sys
import time
from datetime import UTC, date, datetime, timedelta, timezone

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq
from google.cloud import bigquery, storage

from ingestao.carregadores import comum
from ingestao.carregadores.comum import ErroCarga

TABELA = "raw_vendas.itens_pedido"
COLUNA_PARTICAO = "data_arquivo"
MINIMO_LINHAS = 1_000
FUSO_BRASILIA = timezone(timedelta(hours=-3))  # sem horário de verão desde 2019

# Contrato do arquivo: colunas e tipos que o Parquet precisa ter
SCHEMA_ARQUIVO = pa.schema(
    [
        ("pedido_id", pa.string()),
        ("item_seq", pa.int32()),
        ("loja_id", pa.string()),
        ("sku", pa.string()),
        ("quantidade", pa.int32()),
        ("valor_unitario", pa.decimal128(10, 2)),
        ("valor_total", pa.decimal128(12, 2)),
        ("status", pa.string()),
        ("canal", pa.string()),
        ("data_hora_venda", pa.timestamp("us", tz="UTC")),
        ("atualizado_em", pa.timestamp("us", tz="UTC")),
    ]
)

# Schema da tabela no BigQuery. NUMERIC guarda centavos exatos (FLOAT arredonda)
SCHEMA = [
    bigquery.SchemaField(
        "data_arquivo", "DATE", "REQUIRED", description="Dia do arquivo de origem"
    ),
    bigquery.SchemaField("pedido_id", "STRING", description="Código do pedido"),
    bigquery.SchemaField("item_seq", "INTEGER", description="Número do item no pedido"),
    bigquery.SchemaField("loja_id", "STRING", description="Código da loja"),
    bigquery.SchemaField("sku", "STRING", description="Código do produto, sem limpeza"),
    bigquery.SchemaField("quantidade", "INTEGER", description="Unidades vendidas"),
    bigquery.SchemaField(
        "valor_unitario", "NUMERIC", description="Preço em reais; pode ser nulo"
    ),
    bigquery.SchemaField(
        "valor_total", "NUMERIC", description="Total do item em reais; pode ser nulo"
    ),
    bigquery.SchemaField("status", "STRING", description="pago ou cancelado"),
    bigquery.SchemaField("canal", "STRING", description="loja ou app"),
    bigquery.SchemaField(
        "data_hora_venda", "TIMESTAMP", description="Hora da venda (UTC)"
    ),
    bigquery.SchemaField(
        "atualizado_em", "TIMESTAMP", description="Hora desta versão do item (UTC)"
    ),
    *comum.SCHEMA_CONTROLE,
]

logger = logging.getLogger("carregador_vendas")


def caminho_do_arquivo(data_ref: date) -> str:
    dia = data_ref.isoformat()
    return f"vendas/{dia}/vendas_{dia}.parquet"


def ler_parquet(conteudo: bytes, arquivo_origem: str) -> pa.Table:
    """Lê o Parquet e confere se as colunas e os tipos são os combinados."""
    try:
        tabela = pq.read_table(io.BytesIO(conteudo))
    except pa.ArrowException as erro:
        raise ErroCarga(f"arquivo não é um Parquet válido: {arquivo_origem}") from erro

    recebidas = {campo.name: str(campo.type) for campo in tabela.schema}
    esperadas = {campo.name: str(campo.type) for campo in SCHEMA_ARQUIVO}
    if recebidas != esperadas:
        diferentes = sorted(
            nome
            for nome in recebidas.keys() | esperadas.keys()
            if recebidas.get(nome) != esperadas.get(nome)
        )
        detalhes = "; ".join(
            f"{nome}: esperado {esperadas.get(nome, 'não existir')}, "
            f"recebido {recebidas.get(nome, 'nada')}"
            for nome in diferentes
        )
        raise ErroCarga(f"schema inesperado no Parquet: {detalhes}")
    return tabela.select(SCHEMA_ARQUIVO.names)


def validar_dia(tabela: pa.Table, data_ref: date) -> None:
    """A versão mais recente do arquivo precisa ser do dia de referência.

    Pega arquivo trocado de pasta. Não dá para exigir a mesma data em todas as
    linhas, porque os cancelamentos trazem vendas de dias anteriores.
    """
    # Em microssegundos desde 1970: não depende da base de fusos do Windows
    micros = pc.max(tabela["atualizado_em"].cast(pa.int64())).as_py()
    dia = None
    if micros is not None:
        # Converte para Brasília: 21h30 de lá já é o dia seguinte em UTC
        dia = datetime.fromtimestamp(micros / 1_000_000, FUSO_BRASILIA).date()
    if dia != data_ref:
        raise ErroCarga(
            f"a atualização mais recente do arquivo é de {dia}, diferente da "
            f"data de referência {data_ref.isoformat()}"
        )


def acrescentar_controle(
    tabela: pa.Table, data_ref: date, arquivo_origem: str, carregado_em: datetime
) -> pa.Table:
    """Acrescenta a data do arquivo e as colunas de controle. Não limpa o dado."""
    controle = {
        "data_arquivo": (data_ref, pa.date32()),
        "_arquivo_origem": (arquivo_origem, pa.string()),
        "_carregado_em": (carregado_em, pa.timestamp("us", tz="UTC")),
    }
    for nome, (valor, tipo) in controle.items():
        # nullable=False corresponde ao REQUIRED da tabela no BigQuery
        campo = pa.field(nome, tipo, nullable=False)
        coluna = pa.repeat(pa.scalar(valor, type=tipo), tabela.num_rows)
        tabela = tabela.append_column(campo, coluna)
    return tabela.select([campo.name for campo in SCHEMA])


def gravar_particao(
    cliente: bigquery.Client, tabela: str, data_ref: date, dados: pa.Table
) -> int:
    """Substitui a partição do dia pelos dados. Devolve quantas linhas gravou."""
    configuracao = comum.configurar_carga(SCHEMA, "col-012", COLUNA_PARTICAO)
    configuracao.source_format = bigquery.SourceFormat.PARQUET

    # Parquet montado na memória: nenhum arquivo temporário no disco
    arquivo = io.BytesIO()
    pq.write_table(dados, arquivo, compression="snappy")
    job = cliente.load_table_from_file(
        arquivo,
        comum.destino_da_particao(tabela, data_ref),
        rewind=True,  # volta ao início do arquivo antes de enviar
        job_config=configuracao,
    )
    job.result()  # espera terminar; se o BigQuery recusar, levanta exceção aqui
    return job.output_rows


# ---------- Função principal (reutilizável: a DAG da Fase 7 vai chamá-la) ----------


def carregar_vendas(
    data_ref: date,
    ambiente: str = "dev",
    cliente_storage: storage.Client | None = None,
    cliente_bq: bigquery.Client | None = None,
) -> dict:
    """Carrega as vendas de um dia na raw. Devolve um resumo da carga."""
    inicio = time.monotonic()
    cliente_storage, cliente_bq = comum.criar_clientes(
        ambiente, cliente_storage, cliente_bq
    )
    bucket = comum.nome_do_bucket(ambiente)
    caminho = caminho_do_arquivo(data_ref)
    arquivo_origem = f"gs://{bucket}/{caminho}"
    tabela = f"{comum.PROJETOS[ambiente]}.{TABELA}"

    conteudo = comum.baixar_arquivo(cliente_storage, bucket, caminho)
    dados = ler_parquet(conteudo, arquivo_origem)
    comum.validar_minimo(dados.num_rows, MINIMO_LINHAS)
    validar_dia(dados, data_ref)
    dados = acrescentar_controle(dados, data_ref, arquivo_origem, datetime.now(UTC))
    comum.garantir_tabela(
        cliente_bq,
        tabela,
        SCHEMA,
        "Itens de pedido, com todas as versões de cada item, como chegaram",
        ambiente,
        COLUNA_PARTICAO,
    )
    linhas_carregadas = gravar_particao(cliente_bq, tabela, data_ref, dados)

    resumo = {
        "data_ref": data_ref.isoformat(),
        "ambiente": ambiente,
        "tabela": tabela,
        "arquivo_origem": arquivo_origem,
        "linhas_carregadas": linhas_carregadas,
        "duracao_segundos": round(time.monotonic() - inicio, 2),
    }
    logger.info("carga concluída", extra={"campos": resumo})
    return resumo


def main(argv: list[str] | None = None) -> int:
    comum.configurar_logs(logger)
    parser = argparse.ArgumentParser(description="Carrega as vendas de um dia na raw.")
    parser.add_argument(
        "--data",
        type=comum.ler_data,
        required=True,
        help="data de referência (AAAA-MM-DD)",
    )
    parser.add_argument("--ambiente", choices=sorted(comum.PROJETOS), default="dev")
    args = parser.parse_args(argv)

    return comum.executar(
        logger,
        lambda: carregar_vendas(args.data, args.ambiente),
        {"data_ref": args.data.isoformat(), "ambiente": args.ambiente},
    )


if __name__ == "__main__":
    sys.exit(main())
