"""Testes do carregador de estoque (COL-011).

Usam mocks (dublês) no lugar do Cloud Storage e do BigQuery: não acessam a
nuvem, não custam nada e rodam no CI sem credencial.

Rodar a partir da raiz do repositório:  python -m pytest ingestao
"""

import json
from datetime import date
from unittest.mock import MagicMock

import pytest
from google.api_core.exceptions import BadRequest, NotFound

from ingestao.carregadores import estoque
from ingestao.carregadores.estoque import ErroCarga, carregar_estoque, main

DIA = date(2026, 11, 1)
CABECALHO = "data_posicao;loja_id;sku;quantidade_estoque\n"


def montar_csv(linhas: int = 1_000, extra: str = "") -> str:
    corpo = "".join(f"2026-11-01;L001;SAB{n:05d};{n}\n" for n in range(linhas))
    return CABECALHO + corpo + extra


def storage_com(conteudo: str | bytes) -> MagicMock:
    cliente = MagicMock()
    dados = conteudo.encode("utf-8") if isinstance(conteudo, str) else conteudo
    cliente.bucket.return_value.blob.return_value.download_as_bytes.return_value = dados
    return cliente


@pytest.fixture
def bq() -> MagicMock:
    """BigQuery falso, que responde com a quantidade de linhas que recebeu."""
    cliente = MagicMock()

    def carregar(linhas, destino, job_config):
        return MagicMock(output_rows=len(linhas))

    cliente.load_table_from_json.side_effect = carregar
    return cliente


def linhas_enviadas(bq: MagicMock) -> list[dict]:
    return bq.load_table_from_json.call_args.args[0]


# ---------- Caminho feliz ----------


def test_le_o_arquivo_do_dia_e_devolve_resumo(bq):
    cliente_storage = storage_com(montar_csv())

    resumo = carregar_estoque(DIA, "dev", cliente_storage, bq)

    cliente_storage.bucket.assert_called_once_with("colheita-dev-po14-landing")
    cliente_storage.bucket.return_value.blob.assert_called_once_with(
        "estoque/2026-11-01/estoque_2026-11-01.csv"
    )
    assert resumo["linhas_carregadas"] == 1_000
    assert resumo["data_ref"] == "2026-11-01"
    assert resumo["duracao_segundos"] >= 0


def test_sobrescreve_somente_a_particao_do_dia(bq):
    carregar_estoque(DIA, "dev", storage_com(montar_csv()), bq)

    chamada = bq.load_table_from_json.call_args
    assert chamada.args[1] == ("colheita-dev-po14.raw_estoque.posicao_diaria$20261101")
    assert chamada.kwargs["job_config"].write_disposition == "WRITE_TRUNCATE"


def test_rodar_duas_vezes_repete_destino_e_dados(bq):
    for _ in range(2):
        carregar_estoque(DIA, "dev", storage_com(montar_csv()), bq)

    primeira, segunda = bq.load_table_from_json.call_args_list
    sem_hora = [
        [{k: v for k, v in li.items() if k != "_carregado_em"} for li in c.args[0]]
        for c in (primeira, segunda)
    ]
    assert primeira.args[1] == segunda.args[1]
    assert sem_hora[0] == sem_hora[1]


def test_tabela_particionada_com_schema_explicito(bq):
    carregar_estoque(DIA, "dev", storage_com(montar_csv()), bq)

    tabela = bq.create_table.call_args.args[0]
    assert bq.create_table.call_args.kwargs == {"exists_ok": True}
    assert tabela.time_partitioning.field == "data_posicao"
    assert tabela.labels["ambiente"] == "dev"
    assert [(c.name, c.field_type) for c in tabela.schema] == [
        ("data_posicao", "DATE"),
        ("loja_id", "STRING"),
        ("sku", "STRING"),
        ("quantidade_estoque", "INTEGER"),
        ("_arquivo_origem", "STRING"),
        ("_carregado_em", "TIMESTAMP"),
    ]


def test_preenche_colunas_de_controle(bq):
    carregar_estoque(DIA, "dev", storage_com(montar_csv()), bq)

    linha = linhas_enviadas(bq)[0]
    assert linha["_arquivo_origem"] == (
        "gs://colheita-dev-po14-landing/estoque/2026-11-01/estoque_2026-11-01.csv"
    )
    assert linha["_carregado_em"].endswith("+00:00")  # sempre em UTC


def test_defeitos_entram_na_raw_como_chegaram(bq):
    defeitos = (
        "2026-11-01;L001; sab00042 ;5\n"  # SKU com espaço e minúscula
        "2026-11-01;L001; sab00042 ;5\n"  # linha duplicada
        "2026-11-01;L002;SAB00001;\n"  # quantidade nula
    )
    carregar_estoque(DIA, "dev", storage_com(montar_csv(extra=defeitos)), bq)

    suja, duplicada, nula = linhas_enviadas(bq)[-3:]
    assert suja["sku"] == " sab00042 "
    assert duplicada == suja
    assert nula["quantidade_estoque"] is None


# ---------- Falhas: nenhuma pode tocar na tabela ----------


@pytest.mark.parametrize(
    ("conteudo", "mensagem"),
    [
        (montar_csv(999), "999 linhas; o mínimo é 1000"),
        ("", "cabeçalho inesperado"),
        ("data;loja\n", "cabeçalho inesperado"),
        (montar_csv(extra="2026-11-01;L001;SAB1\n"), "linha 1002 .* 3 colunas"),
        (montar_csv(extra="2026-11-02;L001;SAB1;5\n"), "diferente da data de ref"),
        (montar_csv(extra="2026-11-01;L001;SAB1;cinco\n"), "não é número inteiro"),
        (b"\xff\xfe", "não está em UTF-8"),
    ],
)
def test_arquivo_invalido_falha_sem_alterar_a_tabela(bq, conteudo, mensagem):
    with pytest.raises(ErroCarga, match=mensagem):
        carregar_estoque(DIA, "dev", storage_com(conteudo), bq)

    bq.create_table.assert_not_called()
    bq.load_table_from_json.assert_not_called()


def test_arquivo_ausente_falha_com_o_caminho_na_mensagem(bq):
    cliente = storage_com("")
    blob = cliente.bucket.return_value.blob.return_value
    blob.download_as_bytes.side_effect = NotFound("404")

    with pytest.raises(ErroCarga, match="estoque_2026-11-01.csv"):
        carregar_estoque(DIA, "dev", cliente, bq)

    bq.load_table_from_json.assert_not_called()


# ---------- Linha de comando e logs ----------


def usar_mocks(monkeypatch, cliente_storage, cliente_bq) -> None:
    monkeypatch.setattr(estoque.storage, "Client", lambda **_: cliente_storage)
    monkeypatch.setattr(estoque.bigquery, "Client", lambda **_: cliente_bq)


def test_main_sucesso_escreve_log_json(monkeypatch, capsys, bq):
    usar_mocks(monkeypatch, storage_com(montar_csv()), bq)

    assert main(["--data", "2026-11-01"]) == 0

    log = json.loads(capsys.readouterr().out)
    assert log["severity"] == "INFO"
    assert log["data_ref"] == "2026-11-01"
    assert log["linhas_carregadas"] == 1_000
    assert "duracao_segundos" in log


def test_main_devolve_1_quando_o_arquivo_e_pequeno(monkeypatch, capsys, bq):
    usar_mocks(monkeypatch, storage_com(montar_csv(10)), bq)

    assert main(["--data", "2026-11-01"]) == 1

    log = json.loads(capsys.readouterr().out)
    assert log["severity"] == "ERROR"
    assert "10 linhas" in log["erro"]


def test_main_devolve_1_quando_o_bigquery_recusa(monkeypatch, capsys, bq):
    bq.load_table_from_json.side_effect = None
    bq.load_table_from_json.return_value.result.side_effect = BadRequest("recusado")
    usar_mocks(monkeypatch, storage_com(montar_csv()), bq)

    assert main(["--data", "2026-11-01"]) == 1
    assert json.loads(capsys.readouterr().out)["tipo_erro"] == "BadRequest"


def test_main_recusa_data_invalida():
    with pytest.raises(SystemExit):
        main(["--data", "01/11/2026"])
