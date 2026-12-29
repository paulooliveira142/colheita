"""Carregador diário de estoque (card COL-011).

Lê o CSV de UM dia na landing e grava em raw_estoque.posicao_diaria:

    gs://<projeto>-landing/estoque/AAAA-MM-DD/estoque_AAAA-MM-DD.csv
        -> <projeto>.raw_estoque.posicao_diaria (partição AAAA-MM-DD)

Uso, a partir da raiz do repositório:
    python -m ingestao.carregadores.estoque --data 2026-11-01 --ambiente dev

POR QUE É IDEMPOTENTE: o destino da carga é só a partição do dia
(posicao_diaria$20261101), com WRITE_TRUNCATE. O BigQuery troca o conteúdo
dessa partição inteira pelo arquivo; não acrescenta. Rodar 1 ou 10 vezes
deixa a mesma quantidade de linhas, e os outros dias não são tocados.

ORDEM IMPORTA: todas as validações acontecem ANTES da carga. Se o arquivo
faltar ou vier errado, o dado que já estava na tabela continua lá.

DADO COMO CHEGOU: duplicados, SKUs sujos e nulos entram na raw sem correção.
A limpeza é da camada trusted (COL-017).
"""

from __future__ import annotations

import argparse
import logging
import sys
import time
from datetime import UTC, date, datetime

from google.cloud import bigquery, storage

from ingestao.carregadores import comum
from ingestao.carregadores.comum import ErroCarga

TABELA = "raw_estoque.posicao_diaria"
COLUNA_PARTICAO = "data_posicao"
MINIMO_LINHAS = 1_000

COLUNAS_CSV = ["data_posicao", "loja_id", "sku", "quantidade_estoque"]

# Schema explícito: o BigQuery não adivinha tipos (autodetect pode errar)
SCHEMA = [
    bigquery.SchemaField(
        "data_posicao", "DATE", "REQUIRED", description="Dia da posição (fim do dia)"
    ),
    bigquery.SchemaField("loja_id", "STRING", description="Código da loja"),
    bigquery.SchemaField("sku", "STRING", description="Código do produto, sem limpeza"),
    bigquery.SchemaField(
        "quantidade_estoque",
        "INTEGER",
        description="Unidades em estoque; pode ser nulo",
    ),
    *comum.SCHEMA_CONTROLE,
]

logger = logging.getLogger("carregador_estoque")


def caminho_do_arquivo(data_ref: date) -> str:
    dia = data_ref.isoformat()
    return f"estoque/{dia}/estoque_{dia}.csv"


def preparar_linhas(
    conteudo: bytes, data_ref: date, arquivo_origem: str, carregado_em: datetime
) -> list[dict]:
    """Valida o CSV e acrescenta as colunas de controle. Não limpa o dado."""
    linhas = []
    for onde, linha in comum.ler_csv(conteudo, COLUNAS_CSV, arquivo_origem):
        if linha["data_posicao"] != data_ref.isoformat():
            raise ErroCarga(
                f"{onde}: data_posicao {linha['data_posicao']} diferente da "
                f"data de referência {data_ref.isoformat()}"
            )
        if linha["quantidade_estoque"] is not None:
            try:
                linha["quantidade_estoque"] = int(linha["quantidade_estoque"])
            except ValueError as erro:
                raise ErroCarga(
                    f"{onde}: quantidade_estoque não é número inteiro: "
                    f"{linha['quantidade_estoque']!r}"
                ) from erro
        linha["_arquivo_origem"] = arquivo_origem
        linha["_carregado_em"] = carregado_em.isoformat()
        linhas.append(linha)

    comum.validar_minimo(len(linhas), MINIMO_LINHAS)
    return linhas


def gravar_particao(
    cliente: bigquery.Client, tabela: str, data_ref: date, linhas: list[dict]
) -> int:
    """Substitui a partição do dia pelas linhas. Devolve quantas foram gravadas."""
    job = cliente.load_table_from_json(
        linhas,
        comum.destino_da_particao(tabela, data_ref),
        job_config=comum.configurar_carga(SCHEMA, "col-011", COLUNA_PARTICAO),
    )
    job.result()  # espera terminar; se o BigQuery recusar, levanta exceção aqui
    return job.output_rows


# ---------- Função principal (reutilizável: a DAG da Fase 7 vai chamá-la) ----------


def carregar_estoque(
    data_ref: date,
    ambiente: str = "dev",
    cliente_storage: storage.Client | None = None,
    cliente_bq: bigquery.Client | None = None,
) -> dict:
    """Carrega o estoque de um dia na raw. Devolve um resumo da carga."""
    inicio = time.monotonic()
    cliente_storage, cliente_bq = comum.criar_clientes(
        ambiente, cliente_storage, cliente_bq
    )
    bucket = comum.nome_do_bucket(ambiente)
    caminho = caminho_do_arquivo(data_ref)
    arquivo_origem = f"gs://{bucket}/{caminho}"
    tabela = f"{comum.PROJETOS[ambiente]}.{TABELA}"

    conteudo = comum.baixar_arquivo(cliente_storage, bucket, caminho)
    linhas = preparar_linhas(conteudo, data_ref, arquivo_origem, datetime.now(UTC))
    comum.garantir_tabela(
        cliente_bq,
        tabela,
        SCHEMA,
        "Posição diária de estoque por loja e SKU, como chegou",
        ambiente,
        COLUNA_PARTICAO,
    )
    linhas_carregadas = gravar_particao(cliente_bq, tabela, data_ref, linhas)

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
    parser = argparse.ArgumentParser(description="Carrega o estoque de um dia na raw.")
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
        lambda: carregar_estoque(args.data, args.ambiente),
        {"data_ref": args.data.isoformat(), "ambiente": args.ambiente},
    )


if __name__ == "__main__":
    sys.exit(main())
