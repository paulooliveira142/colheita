"""Testes do carregador de vendas (COL-012).

Usam mocks (dublês) no lugar do Cloud Storage e do BigQuery. O Parquet é de
verdade: montado na memória e lido de volta, para conferir tipos e nulos.

Rodar a partir da raiz do repositório:  python -m pytest ingestao
"""

import io
import json
from datetime import UTC, date, datetime
from decimal import Decimal
from unittest.mock import MagicMock

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from google.api_core.exceptions import BadRequest, NotFound

from ingestao.carregadores import vendas
from ingestao.carregadores.comum import ErroCarga
from ingestao.carregadores.vendas import SCHEMA_ARQUIVO, carregar_vendas, main
from ingestao.gerador.gerar_dados import SCHEMA_VENDAS

DIA = date(2026, 11, 5)


def item(numero: int = 1, **mudancas) -> dict:
    linha = {
        "pedido_id": f"P20261105{numero:06d}",
        "item_seq": 1,
        "loja_id": "L001",
        "sku": "SAB00001",
        "quantidade": 2,
        "valor_unitario": Decimal("10.99"),
        "valor_total": Decimal("21.98"),
        "status": "pago",
        "canal": "loja",
        "data_hora_venda": datetime(2026, 11, 5, 15, 0, tzinfo=UTC),
        "atualizado_em": datetime(2026, 11, 5, 15, 0, tzinfo=UTC),
    }
    return {**linha, **mudancas}


def montar_parquet(
    linhas: int = 1_000, extras: tuple = (), schema: pa.Schema = SCHEMA_ARQUIVO
) -> bytes:
    itens = [item(n) for n in range(linhas)] + list(extras)
    memoria = io.BytesIO()
    pq.write_table(pa.Table.from_pylist(itens, schema=schema), memoria)
    return memoria.getvalue()


def storage_com(conteudo: bytes) -> MagicMock:
    cliente = MagicMock()
    cliente.bucket.return_value.blob.return_value.download_as_bytes.return_value = (
        conteudo
    )
    return cliente


@pytest.fixture
def bq() -> MagicMock:
    """BigQuery falso: lê o Parquet recebido e guarda em `recebidos`."""
    cliente = MagicMock()
    cliente.recebidos = []

    def carregar(arquivo, destino, rewind, job_config):
        assert rewind  # sem isso, o envio começaria do fim do arquivo
        arquivo.seek(0)
        tabela = pq.read_table(arquivo)
        cliente.recebidos.append(tabela)
        return MagicMock(output_rows=tabela.num_rows)

    cliente.load_table_from_file.side_effect = carregar
    return cliente


def test_contrato_do_arquivo_e_igual_ao_do_gerador():
    assert SCHEMA_ARQUIVO.equals(SCHEMA_VENDAS)


# ---------- Caminho feliz ----------


def test_le_o_arquivo_do_dia_e_devolve_resumo(bq):
    cliente_storage = storage_com(montar_parquet())

    resumo = carregar_vendas(DIA, "dev", cliente_storage, bq)

    cliente_storage.bucket.assert_called_once_with("colheita-dev-po14-landing")
    cliente_storage.bucket.return_value.blob.assert_called_once_with(
        "vendas/2026-11-05/vendas_2026-11-05.parquet"
    )
    assert resumo["linhas_carregadas"] == 1_000
    assert resumo["data_ref"] == "2026-11-05"


def test_sobrescreve_somente_a_particao_do_dia(bq):
    carregar_vendas(DIA, "dev", storage_com(montar_parquet()), bq)

    chamada = bq.load_table_from_file.call_args
    configuracao = chamada.kwargs["job_config"]
    assert chamada.args[1] == "colheita-dev-po14.raw_vendas.itens_pedido$20261105"
    assert configuracao.write_disposition == "WRITE_TRUNCATE"
    assert configuracao.source_format == "PARQUET"


def test_rodar_duas_vezes_repete_destino_e_dados(bq):
    for _ in range(2):
        carregar_vendas(DIA, "dev", storage_com(montar_parquet()), bq)

    primeira, segunda = bq.load_table_from_file.call_args_list
    assert primeira.args[1] == segunda.args[1]
    dados = [t.drop_columns(["_carregado_em"]) for t in bq.recebidos]
    assert dados[0].equals(dados[1])


def test_tabela_particionada_pela_data_do_arquivo(bq):
    carregar_vendas(DIA, "dev", storage_com(montar_parquet()), bq)

    tabela = bq.create_table.call_args.args[0]
    assert bq.create_table.call_args.kwargs == {"exists_ok": True}
    assert tabela.time_partitioning.field == "data_arquivo"
    assert tabela.labels["ambiente"] == "dev"
    assert {c.name: c.field_type for c in tabela.schema}["valor_total"] == "NUMERIC"


def test_colunas_enviadas_batem_com_o_schema_da_tabela(bq):
    carregar_vendas(DIA, "dev", storage_com(montar_parquet()), bq)

    enviado = bq.recebidos[0]
    assert enviado.column_names == [campo.name for campo in vendas.SCHEMA]
    # REQUIRED no BigQuery exige coluna que não aceita nulo no Parquet
    for campo in vendas.SCHEMA:
        obrigatorio = campo.mode == "REQUIRED"
        assert enviado.schema.field(campo.name).nullable is not obrigatorio


def test_preenche_colunas_de_controle(bq):
    carregar_vendas(DIA, "dev", storage_com(montar_parquet()), bq)

    linha = bq.recebidos[0].slice(0, 1).to_pylist()[0]
    assert linha["data_arquivo"] == DIA
    assert linha["_arquivo_origem"].endswith(
        "vendas/2026-11-05/vendas_2026-11-05.parquet"
    )
    assert linha["_carregado_em"].tzinfo is not None


def test_mantem_todas_as_versoes_e_os_defeitos(bq):
    venda_antiga = datetime(2026, 11, 2, 14, 0, tzinfo=UTC)
    extras = (
        item(1, status="cancelado"),  # segunda versão do item 1
        item(2),  # duplicado exato do item 2
        item(5000, status="cancelado", data_hora_venda=venda_antiga),
        item(5001, sku=" sab00042 ", valor_unitario=None, valor_total=None),
    )
    carregar_vendas(DIA, "dev", storage_com(montar_parquet(extras=extras)), bq)

    linhas = bq.recebidos[0].to_pylist()
    assert len(linhas) == 1_004  # nada foi removido
    versoes = [li["status"] for li in linhas if li["pedido_id"] == item(1)["pedido_id"]]
    assert versoes == ["pago", "cancelado"]
    # Venda do dia 2 que chegou no arquivo do dia 5 fica na partição do dia 5
    assert linhas[-2]["data_hora_venda"] == venda_antiga
    assert linhas[-2]["data_arquivo"] == DIA
    assert linhas[-1]["sku"] == " sab00042 "
    assert linhas[-1]["valor_total"] is None


def test_venda_apos_21h_de_brasilia_conta_no_dia_certo(bq):
    # 21h30 de 05/11 em Brasília = 00h30 de 06/11 em UTC
    tarde = datetime(2026, 11, 6, 0, 30, tzinfo=UTC)
    extras = (item(5000, data_hora_venda=tarde, atualizado_em=tarde),)

    resumo = carregar_vendas(DIA, "dev", storage_com(montar_parquet(extras=extras)), bq)

    assert resumo["linhas_carregadas"] == 1_001


# ---------- Falhas: nenhuma pode tocar na tabela ----------

SEM_CANAL = SCHEMA_ARQUIVO.remove(SCHEMA_ARQUIVO.get_field_index("canal"))
COLUNA_A_MAIS = SCHEMA_ARQUIVO.append(pa.field("cliente_id", pa.string()))
QUANTIDADE_INT64 = pa.schema(
    [
        pa.field("quantidade", pa.int64()) if campo.name == "quantidade" else campo
        for campo in SCHEMA_ARQUIVO
    ]
)
DIA_SEGUINTE = datetime(2026, 11, 6, 15, 0, tzinfo=UTC)


@pytest.mark.parametrize(
    ("conteudo", "mensagem"),
    [
        (montar_parquet(999), "999 linhas; o mínimo é 1000"),
        (b"isto nao e parquet", "não é um Parquet válido"),
        (montar_parquet(schema=SEM_CANAL), "canal: esperado string, recebido nada"),
        (montar_parquet(schema=COLUNA_A_MAIS), "cliente_id: esperado não existir"),
        (montar_parquet(schema=QUANTIDADE_INT64), "quantidade: esperado int32"),
        (
            montar_parquet(extras=(item(5000, atualizado_em=DIA_SEGUINTE),)),
            "2026-11-06, diferente da data de referência 2026-11-05",
        ),
    ],
)
def test_arquivo_invalido_falha_sem_alterar_a_tabela(bq, conteudo, mensagem):
    with pytest.raises(ErroCarga, match=mensagem):
        carregar_vendas(DIA, "dev", storage_com(conteudo), bq)

    bq.create_table.assert_not_called()
    bq.load_table_from_file.assert_not_called()


def test_arquivo_ausente_falha_com_o_caminho_na_mensagem(bq):
    cliente = storage_com(b"")
    blob = cliente.bucket.return_value.blob.return_value
    blob.download_as_bytes.side_effect = NotFound("404")

    with pytest.raises(ErroCarga, match="vendas_2026-11-05.parquet"):
        carregar_vendas(DIA, "dev", cliente, bq)

    bq.load_table_from_file.assert_not_called()


# ---------- Linha de comando e logs ----------


def usar_mocks(monkeypatch, cliente_storage, cliente_bq) -> None:
    monkeypatch.setattr(vendas.storage, "Client", lambda **_: cliente_storage)
    monkeypatch.setattr(vendas.bigquery, "Client", lambda **_: cliente_bq)


def test_main_sucesso_escreve_log_json(monkeypatch, capsys, bq):
    usar_mocks(monkeypatch, storage_com(montar_parquet()), bq)

    assert main(["--data", "2026-11-05"]) == 0

    log = json.loads(capsys.readouterr().out)
    assert log["severity"] == "INFO"
    assert log["componente"] == "carregador_vendas"
    assert log["data_ref"] == "2026-11-05"
    assert log["linhas_carregadas"] == 1_000
    assert "duracao_segundos" in log


def test_main_devolve_1_quando_o_bigquery_recusa(monkeypatch, capsys, bq):
    bq.load_table_from_file.side_effect = None
    bq.load_table_from_file.return_value.result.side_effect = BadRequest("recusado")
    usar_mocks(monkeypatch, storage_com(montar_parquet()), bq)

    assert main(["--data", "2026-11-05"]) == 1

    log = json.loads(capsys.readouterr().out)
    assert log["severity"] == "ERROR"
    assert log["tipo_erro"] == "BadRequest"
