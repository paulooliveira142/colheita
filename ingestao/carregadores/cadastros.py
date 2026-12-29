"""Carregador dos cadastros de lojas e produtos (card COL-012).

    gs://<projeto>-landing/cadastros/lojas/lojas.csv       -> raw_vendas.lojas
    gs://<projeto>-landing/cadastros/produtos/produtos.csv -> raw_vendas.produtos

Uso, a partir da raiz do repositório:
    python -m ingestao.carregadores.cadastros --ambiente dev
    python -m ingestao.carregadores.cadastros --cadastro lojas --ambiente dev

SEM DATA DE REFERÊNCIA: o cadastro é um arquivo só, com a lista inteira, e não
um arquivo por dia. Por isso a tabela não tem partição e é trocada por inteiro.

POR QUE É IDEMPOTENTE: WRITE_TRUNCATE troca a tabela toda pelo arquivo. O
BigQuery só faz a troca se a carga der certo; se falhar, fica o dado anterior.
"""

from __future__ import annotations

import argparse
import logging
import math
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation

from google.cloud import bigquery, storage

from ingestao.carregadores import comum
from ingestao.carregadores.comum import ErroCarga

logger = logging.getLogger("carregador_cadastros")


def numero_float(valor: str) -> float:
    """Converte para float. Recusa "nan" e "inf", que o Python aceita."""
    numero = float(valor)
    if not math.isfinite(numero):
        raise ValueError(valor)
    return numero


def texto_decimal(valor: str) -> str:
    """Confere se é decimal e mantém como texto, para não perder centavos."""
    if not Decimal(valor).is_finite():
        raise ValueError(valor)
    return valor


@dataclass(frozen=True)
class Cadastro:
    """O que muda de um cadastro para outro."""

    tabela: str
    caminho: str
    descricao: str
    minimo_linhas: int  # evita trocar a tabela por um arquivo cortado
    schema: list[bigquery.SchemaField]
    conversores: dict[str, Callable[[str], object]] = field(default_factory=dict)


CADASTROS = {
    "lojas": Cadastro(
        tabela="raw_vendas.lojas",
        caminho="cadastros/lojas/lojas.csv",
        descricao="Cadastro de lojas da Rede Sabiá, como chegou",
        minimo_linhas=40,
        schema=[
            bigquery.SchemaField("loja_id", "STRING", description="Código da loja"),
            bigquery.SchemaField("nome", "STRING", description="Nome da loja"),
            bigquery.SchemaField("cidade", "STRING", description="Cidade da loja"),
            bigquery.SchemaField("uf", "STRING", description="Sigla do estado"),
            bigquery.SchemaField("regiao", "STRING", description="Região do país"),
            bigquery.SchemaField("latitude", "FLOAT", description="Graus decimais"),
            bigquery.SchemaField("longitude", "FLOAT", description="Graus decimais"),
        ],
        conversores={"latitude": numero_float, "longitude": numero_float},
    ),
    "produtos": Cadastro(
        tabela="raw_vendas.produtos",
        caminho="cadastros/produtos/produtos.csv",
        descricao="Cadastro de produtos da Rede Sabiá, como chegou",
        minimo_linhas=500,
        schema=[
            bigquery.SchemaField("sku", "STRING", description="Código do produto"),
            bigquery.SchemaField("nome", "STRING", description="Nome do produto"),
            bigquery.SchemaField("categoria", "STRING", description="Categoria"),
            bigquery.SchemaField("marca", "STRING", description="Marca"),
            bigquery.SchemaField(
                "preco", "NUMERIC", description="Preço de tabela em reais"
            ),
        ],
        conversores={"preco": texto_decimal},
    ),
}


def preparar_linhas(
    conteudo: bytes, cadastro: Cadastro, arquivo_origem: str, carregado_em: datetime
) -> list[dict]:
    """Valida o CSV, converte os números e acrescenta as colunas de controle."""
    colunas = [campo.name for campo in cadastro.schema]
    linhas = []
    for onde, linha in comum.ler_csv(conteudo, colunas, arquivo_origem):
        for coluna, converter in cadastro.conversores.items():
            if linha[coluna] is None:
                continue
            try:
                linha[coluna] = converter(linha[coluna])
            except (ValueError, InvalidOperation) as erro:
                raise ErroCarga(
                    f"{onde}: {coluna} não é número: {linha[coluna]!r}"
                ) from erro
        linha["_arquivo_origem"] = arquivo_origem
        linha["_carregado_em"] = carregado_em.isoformat()
        linhas.append(linha)

    comum.validar_minimo(len(linhas), cadastro.minimo_linhas)
    return linhas


# ---------- Função principal (reutilizável: a DAG da Fase 7 vai chamá-la) ----------


def carregar_cadastro(
    nome: str,
    ambiente: str = "dev",
    cliente_storage: storage.Client | None = None,
    cliente_bq: bigquery.Client | None = None,
) -> dict:
    """Troca a tabela do cadastro pelo arquivo. Devolve um resumo da carga."""
    inicio = time.monotonic()
    cadastro = CADASTROS[nome]
    cliente_storage, cliente_bq = comum.criar_clientes(
        ambiente, cliente_storage, cliente_bq
    )
    bucket = comum.nome_do_bucket(ambiente)
    arquivo_origem = f"gs://{bucket}/{cadastro.caminho}"
    tabela = f"{comum.PROJETOS[ambiente]}.{cadastro.tabela}"
    schema = [*cadastro.schema, *comum.SCHEMA_CONTROLE]

    conteudo = comum.baixar_arquivo(cliente_storage, bucket, cadastro.caminho)
    linhas = preparar_linhas(conteudo, cadastro, arquivo_origem, datetime.now(UTC))
    comum.garantir_tabela(cliente_bq, tabela, schema, cadastro.descricao, ambiente)
    # Destino sem "$": a tabela inteira é trocada
    job = cliente_bq.load_table_from_json(
        linhas, tabela, job_config=comum.configurar_carga(schema, "col-012")
    )
    job.result()  # espera terminar; se o BigQuery recusar, levanta exceção aqui

    resumo = {
        "cadastro": nome,
        "ambiente": ambiente,
        "tabela": tabela,
        "arquivo_origem": arquivo_origem,
        "linhas_carregadas": job.output_rows,
        "duracao_segundos": round(time.monotonic() - inicio, 2),
    }
    logger.info("carga concluída", extra={"campos": resumo})
    return resumo


def main(argv: list[str] | None = None) -> int:
    comum.configurar_logs(logger)
    parser = argparse.ArgumentParser(description="Carrega os cadastros na raw.")
    parser.add_argument(
        "--cadastro",
        choices=["todos", *CADASTROS],
        default="todos",
        help="qual cadastro carregar (padrão: todos)",
    )
    parser.add_argument("--ambiente", choices=sorted(comum.PROJETOS), default="dev")
    args = parser.parse_args(argv)

    nomes = list(CADASTROS) if args.cadastro == "todos" else [args.cadastro]
    # Tenta todos, mesmo que um falhe; devolve 1 se algum falhou
    codigos = [
        comum.executar(
            logger,
            lambda nome=nome: carregar_cadastro(nome, args.ambiente),
            {"cadastro": nome, "ambiente": args.ambiente},
        )
        for nome in nomes
    ]
    return max(codigos)


if __name__ == "__main__":
    sys.exit(main())
