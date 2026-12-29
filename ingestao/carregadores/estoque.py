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
import csv
import io
import json
import logging
import sys
import time
from datetime import UTC, date, datetime

from google.api_core.exceptions import GoogleAPIError, NotFound
from google.auth.exceptions import GoogleAuthError
from google.cloud import bigquery, storage

REGIAO = "southamerica-east1"
PROJETOS = {"dev": "colheita-dev-po14", "prd": "colheita-prd-po14"}
TABELA = "raw_estoque.posicao_diaria"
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
    bigquery.SchemaField(
        "_arquivo_origem", "STRING", "REQUIRED", description="Arquivo de onde veio"
    ),
    bigquery.SchemaField(
        "_carregado_em", "TIMESTAMP", "REQUIRED", description="Hora da carga (UTC)"
    ),
]

logger = logging.getLogger("carregador_estoque")


class ErroCarga(Exception):
    """Problema esperado no arquivo do dia (ausente, incompleto ou inválido)."""


class FormatadorJson(logging.Formatter):
    """Escreve cada log como uma linha JSON (formato que o Cloud Logging entende)."""

    def format(self, record: logging.LogRecord) -> str:
        registro = {
            "timestamp": datetime.now(UTC).isoformat(),
            "severity": record.levelname,
            "message": record.getMessage(),
            "componente": "carregador_estoque",
        }
        registro.update(getattr(record, "campos", {}))
        return json.dumps(registro, ensure_ascii=False, default=str)


def configurar_logs() -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(FormatadorJson())
    logger.handlers = [handler]
    logger.setLevel(logging.INFO)
    logger.propagate = False


# ---------- Leitura e validação ----------


def caminho_do_arquivo(data_ref: date) -> str:
    dia = data_ref.isoformat()
    return f"estoque/{dia}/estoque_{dia}.csv"


def baixar_csv(cliente: storage.Client, bucket: str, caminho: str) -> str:
    """Baixa o arquivo da landing. Se não existir, falha com erro claro."""
    try:
        return cliente.bucket(bucket).blob(caminho).download_as_bytes().decode("utf-8")
    except NotFound as erro:
        raise ErroCarga(
            f"arquivo ou bucket não encontrado: gs://{bucket}/{caminho}"
        ) from erro
    except UnicodeDecodeError as erro:
        raise ErroCarga(f"arquivo não está em UTF-8: gs://{bucket}/{caminho}") from erro


def preparar_linhas(
    texto: str, data_ref: date, arquivo_origem: str, carregado_em: datetime
) -> list[dict]:
    """Valida o CSV e acrescenta as colunas de controle. Não limpa o dado."""
    leitor = csv.reader(io.StringIO(texto), delimiter=";")
    cabecalho = next(leitor, [])
    if cabecalho != COLUNAS_CSV:
        raise ErroCarga(f"cabeçalho inesperado: {cabecalho}; esperado: {COLUNAS_CSV}")

    linhas = []
    for valores in leitor:
        onde = f"linha {leitor.line_num} do arquivo"
        if len(valores) != len(COLUNAS_CSV):
            raise ErroCarga(f"{onde}: {len(valores)} colunas, esperadas 4")
        # Campo vazio no CSV vira nulo no BigQuery
        linha = {
            coluna: valor if valor != "" else None
            for coluna, valor in zip(COLUNAS_CSV, valores, strict=True)
        }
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

    if len(linhas) < MINIMO_LINHAS:
        raise ErroCarga(
            f"arquivo com {len(linhas)} linhas; o mínimo é {MINIMO_LINHAS}. "
            "A tabela não foi alterada"
        )
    return linhas


# ---------- BigQuery ----------


def particionamento() -> bigquery.TimePartitioning:
    return bigquery.TimePartitioning(
        type_=bigquery.TimePartitioningType.DAY, field="data_posicao"
    )


def garantir_tabela(cliente: bigquery.Client, tabela: str, ambiente: str) -> None:
    """Cria a tabela particionada na primeira vez; depois não faz nada."""
    definicao = bigquery.Table(tabela, schema=SCHEMA)
    definicao.time_partitioning = particionamento()
    definicao.description = "Posição diária de estoque por loja e SKU, como chegou"
    definicao.labels = {"time": "dados", "projeto": "colheita", "ambiente": ambiente}
    cliente.create_table(definicao, exists_ok=True)


def gravar_particao(
    cliente: bigquery.Client, tabela: str, data_ref: date, linhas: list[dict]
) -> int:
    """Substitui a partição do dia pelas linhas. Devolve quantas foram gravadas."""
    configuracao = bigquery.LoadJobConfig(
        schema=SCHEMA,
        time_partitioning=particionamento(),
        create_disposition=bigquery.CreateDisposition.CREATE_NEVER,
        write_disposition=bigquery.WriteDisposition.WRITE_TRUNCATE,
        labels={"time": "dados", "projeto": "colheita", "card": "col-011"},
    )
    # O "$AAAAMMDD" limita a carga à partição do dia: é a chave da idempotência
    destino = f"{tabela}${data_ref:%Y%m%d}"
    job = cliente.load_table_from_json(linhas, destino, job_config=configuracao)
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
    projeto = PROJETOS[ambiente]
    # Sem cliente informado, usa o ADC (login do gcloud). Os testes passam mocks.
    cliente_storage = cliente_storage or storage.Client(project=projeto)
    cliente_bq = cliente_bq or bigquery.Client(project=projeto, location=REGIAO)

    bucket = f"{projeto}-landing"
    caminho = caminho_do_arquivo(data_ref)
    arquivo_origem = f"gs://{bucket}/{caminho}"
    tabela = f"{projeto}.{TABELA}"

    texto = baixar_csv(cliente_storage, bucket, caminho)
    linhas = preparar_linhas(texto, data_ref, arquivo_origem, datetime.now(UTC))
    garantir_tabela(cliente_bq, tabela, ambiente)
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


# ---------- Linha de comando ----------


def ler_data(texto: str) -> date:
    try:
        return datetime.strptime(texto, "%Y-%m-%d").date()
    except ValueError as erro:
        raise argparse.ArgumentTypeError(
            f"data inválida: {texto} (use AAAA-MM-DD)"
        ) from erro


def main(argv: list[str] | None = None) -> int:
    configurar_logs()
    parser = argparse.ArgumentParser(description="Carrega o estoque de um dia na raw.")
    parser.add_argument(
        "--data", type=ler_data, required=True, help="data de referência (AAAA-MM-DD)"
    )
    parser.add_argument("--ambiente", choices=sorted(PROJETOS), default="dev")
    args = parser.parse_args(argv)

    try:
        carregar_estoque(args.data, args.ambiente)
    except (ErroCarga, GoogleAPIError, GoogleAuthError) as erro:
        logger.error(
            "carga falhou",
            extra={
                "campos": {
                    "data_ref": args.data.isoformat(),
                    "ambiente": args.ambiente,
                    "tipo_erro": type(erro).__name__,
                    "erro": str(erro),
                }
            },
        )
        return 1  # código diferente de 0 avisa ao terminal e ao Airflow que falhou
    return 0


if __name__ == "__main__":
    sys.exit(main())
