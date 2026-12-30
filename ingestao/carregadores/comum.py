"""O que os carregadores da raw têm em comum (extraído no card COL-012).

Aqui fica o que NÃO depende do assunto: logs, download da landing, leitura de
CSV, criação de tabela, configuração da carga e tratamento de erro da linha de
comando. O que é específico (colunas, schema, validações) fica em cada
carregador: estoque.py, vendas.py e cadastros.py.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import logging
import sys
from collections.abc import Callable, Iterator
from datetime import UTC, date, datetime

from google.api_core.exceptions import GoogleAPIError, NotFound
from google.auth.exceptions import GoogleAuthError
from google.cloud import bigquery, storage

REGIAO = "southamerica-east1"
PROJETOS = {"dev": "colheita-dev-po14", "prd": "colheita-prd-po14"}

# Colunas que os carregadores acrescentam: de onde veio e quando foi carregado
SCHEMA_CONTROLE = [
    bigquery.SchemaField(
        "_arquivo_origem", "STRING", "REQUIRED", description="Arquivo de onde veio"
    ),
    bigquery.SchemaField(
        "_carregado_em", "TIMESTAMP", "REQUIRED", description="Hora da carga (UTC)"
    ),
]


class ErroCarga(Exception):
    """Problema esperado no arquivo (ausente, incompleto ou inválido)."""


# ---------- Logs ----------


class FormatadorJson(logging.Formatter):
    """Escreve cada log como uma linha JSON (formato que o Cloud Logging entende)."""

    def format(self, record: logging.LogRecord) -> str:
        registro = {
            "timestamp": datetime.now(UTC).isoformat(),
            "severity": record.levelname,
            "message": record.getMessage(),
            "componente": record.name,
        }
        registro.update(getattr(record, "campos", {}))
        return json.dumps(registro, ensure_ascii=False, default=str)


def configurar_logs(logger: logging.Logger) -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(FormatadorJson())
    logger.handlers = [handler]
    logger.setLevel(logging.INFO)
    logger.propagate = False


# ---------- Landing (Cloud Storage) ----------


def nome_do_bucket(ambiente: str) -> str:
    return f"{PROJETOS[ambiente]}-landing"


def criar_clientes(
    ambiente: str,
    cliente_storage: storage.Client | None = None,
    cliente_bq: bigquery.Client | None = None,
) -> tuple[storage.Client, bigquery.Client]:
    """Sem cliente informado, usa o ADC (login do gcloud). Os testes passam mocks."""
    projeto = PROJETOS[ambiente]
    return (
        cliente_storage or storage.Client(project=projeto),
        cliente_bq or bigquery.Client(project=projeto, location=REGIAO),
    )


def baixar_arquivo(cliente: storage.Client, bucket: str, caminho: str) -> bytes:
    """Baixa o arquivo da landing. Se não existir, falha com erro claro."""
    try:
        return cliente.bucket(bucket).blob(caminho).download_as_bytes()
    except NotFound as erro:
        raise ErroCarga(
            f"arquivo ou bucket não encontrado: gs://{bucket}/{caminho}"
        ) from erro


def ler_csv(
    conteudo: bytes, colunas: list[str], arquivo_origem: str
) -> Iterator[tuple[str, dict]]:
    """Lê um CSV separado por ';' e devolve (posição no arquivo, linha)."""
    try:
        texto = conteudo.decode("utf-8")
    except UnicodeDecodeError as erro:
        raise ErroCarga(f"arquivo não está em UTF-8: {arquivo_origem}") from erro

    leitor = csv.reader(io.StringIO(texto), delimiter=";")
    cabecalho = next(leitor, [])
    if cabecalho != colunas:
        raise ErroCarga(f"cabeçalho inesperado: {cabecalho}; esperado: {colunas}")

    for valores in leitor:
        onde = f"linha {leitor.line_num} do arquivo"
        if len(valores) != len(colunas):
            raise ErroCarga(f"{onde}: {len(valores)} colunas, esperadas {len(colunas)}")
        # Campo vazio no CSV vira nulo no BigQuery
        yield (
            onde,
            {
                coluna: valor if valor != "" else None
                for coluna, valor in zip(colunas, valores, strict=True)
            },
        )


def validar_minimo(quantidade: int, minimo: int) -> None:
    if quantidade < minimo:
        raise ErroCarga(
            f"arquivo com {quantidade} linhas; o mínimo é {minimo}. "
            "A tabela não foi alterada"
        )


# ---------- BigQuery ----------


POR_DIA = bigquery.TimePartitioningType.DAY
POR_ANO = bigquery.TimePartitioningType.YEAR


def particionamento(
    coluna: str | None, tipo: str = POR_DIA
) -> bigquery.TimePartitioning | None:
    """Partição na coluna informada; sem coluna, tabela sem partição."""
    if coluna is None:
        return None
    return bigquery.TimePartitioning(type_=tipo, field=coluna)


def garantir_tabela(
    cliente: bigquery.Client,
    tabela: str,
    schema: list[bigquery.SchemaField],
    descricao: str,
    ambiente: str,
    coluna_particao: str | None = None,
    tipo_particao: str = POR_DIA,
) -> None:
    """Cria a tabela na primeira vez; depois não faz nada."""
    definicao = bigquery.Table(tabela, schema=schema)
    if coluna_particao:
        definicao.time_partitioning = particionamento(coluna_particao, tipo_particao)
    definicao.description = descricao
    definicao.labels = {"time": "dados", "projeto": "colheita", "ambiente": ambiente}
    cliente.create_table(definicao, exists_ok=True)


def configurar_carga(
    schema: list[bigquery.SchemaField],
    card: str,
    coluna_particao: str | None = None,
    tipo_particao: str = POR_DIA,
) -> bigquery.LoadJobConfig:
    """Configuração comum: WRITE_TRUNCATE troca o conteúdo do destino, não soma."""
    configuracao = bigquery.LoadJobConfig(
        schema=schema,
        create_disposition=bigquery.CreateDisposition.CREATE_NEVER,
        write_disposition=bigquery.WriteDisposition.WRITE_TRUNCATE,
        labels={"time": "dados", "projeto": "colheita", "card": card},
    )
    if coluna_particao:
        configuracao.time_partitioning = particionamento(coluna_particao, tipo_particao)
    return configuracao


def destino_da_particao(tabela: str, data_ref: date) -> str:
    """O "$AAAAMMDD" limita a carga à partição do dia: é a chave da idempotência."""
    return f"{tabela}${data_ref:%Y%m%d}"


# ---------- Linha de comando ----------


def ler_data(texto: str) -> date:
    try:
        return datetime.strptime(texto, "%Y-%m-%d").date()
    except ValueError as erro:
        raise argparse.ArgumentTypeError(
            f"data inválida: {texto} (use AAAA-MM-DD)"
        ) from erro


def executar(
    logger: logging.Logger, carga: Callable[[], object], contexto: dict
) -> int:
    """Roda a carga e devolve o código de saída: 0 = sucesso, 1 = falha.

    O código diferente de 0 avisa ao terminal e ao Airflow que falhou.
    """
    try:
        carga()
    except (ErroCarga, GoogleAPIError, GoogleAuthError) as erro:
        campos = {**contexto, "tipo_erro": type(erro).__name__, "erro": str(erro)}
        logger.error("carga falhou", extra={"campos": campos})
        return 1
    return 0
