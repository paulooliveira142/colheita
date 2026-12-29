"""Testes do carregador de cadastros (COL-012), com mocks: não acessam a nuvem.

Rodar a partir da raiz do repositório:  python -m pytest ingestao
"""

import json
from unittest.mock import MagicMock

import pytest
from google.api_core.exceptions import BadRequest

from ingestao.carregadores import cadastros
from ingestao.carregadores.cadastros import CADASTROS, carregar_cadastro, main
from ingestao.carregadores.comum import ErroCarga
from ingestao.gerador.gerar_dados import COLUNAS_LOJAS, COLUNAS_PRODUTOS

LOJA = "L{n:03d};Sabiá Curitiba;Curitiba;PR;Sul;-25.4284;-49.2733\n"
PRODUTO = "SAB{n:05d};Arroz 5kg;mercearia;Boa Mesa;27.90\n"


def montar_csv(nome: str, linhas: int, extra: str = "") -> bytes:
    cabecalho = ";".join(c.name for c in CADASTROS[nome].schema) + "\n"
    modelo = LOJA if nome == "lojas" else PRODUTO
    corpo = "".join(modelo.format(n=n) for n in range(1, linhas + 1))
    return (cabecalho + corpo + extra).encode("utf-8")


def storage_com(arquivos: dict[str, bytes]) -> MagicMock:
    """Cloud Storage falso: devolve o conteúdo de acordo com o caminho."""
    cliente = MagicMock()

    def blob(caminho):
        return MagicMock(download_as_bytes=lambda: arquivos[caminho])

    cliente.bucket.return_value.blob.side_effect = blob
    return cliente


def landing(lojas: bytes | None = None, produtos: bytes | None = None) -> MagicMock:
    return storage_com(
        {
            CADASTROS["lojas"].caminho: lojas or montar_csv("lojas", 40),
            CADASTROS["produtos"].caminho: produtos or montar_csv("produtos", 500),
        }
    )


@pytest.fixture
def bq() -> MagicMock:
    cliente = MagicMock()
    cliente.load_table_from_json.side_effect = lambda linhas, destino, job_config: (
        MagicMock(output_rows=len(linhas))
    )
    return cliente


def test_colunas_sao_iguais_as_do_gerador():
    assert [c.name for c in CADASTROS["lojas"].schema] == COLUNAS_LOJAS
    assert [c.name for c in CADASTROS["produtos"].schema] == COLUNAS_PRODUTOS


@pytest.mark.parametrize(("nome", "linhas"), [("lojas", 40), ("produtos", 500)])
def test_troca_a_tabela_inteira(bq, nome, linhas):
    resumo = carregar_cadastro(nome, "dev", landing(), bq)

    chamada = bq.load_table_from_json.call_args
    assert resumo["linhas_carregadas"] == linhas
    # Sem "$AAAAMMDD" no destino: a carga vale para a tabela toda
    assert chamada.args[1] == f"colheita-dev-po14.raw_vendas.{nome}"
    assert chamada.kwargs["job_config"].write_disposition == "WRITE_TRUNCATE"
    assert bq.create_table.call_args.args[0].time_partitioning is None


def test_converte_numeros_e_preenche_controle(bq):
    carregar_cadastro("lojas", "dev", landing(), bq)
    loja = bq.load_table_from_json.call_args.args[0][0]
    carregar_cadastro("produtos", "dev", landing(), bq)
    produto = bq.load_table_from_json.call_args.args[0][0]

    assert loja["latitude"] == -25.4284
    assert loja["_arquivo_origem"].endswith("cadastros/lojas/lojas.csv")
    assert produto["preco"] == "27.90"  # texto: o BigQuery converte sem arredondar


@pytest.mark.parametrize(
    ("nome", "conteudo", "mensagem"),
    [
        ("lojas", montar_csv("lojas", 39), "39 linhas; o mínimo é 40"),
        ("produtos", montar_csv("produtos", 499), "499 linhas; o mínimo é 500"),
        ("lojas", montar_csv("produtos", 500), "cabeçalho inesperado"),
        (
            "produtos",
            montar_csv("produtos", 500, "SAB1;Arroz;mercearia;X;barato\n"),
            "linha 502 .* preco não é número",
        ),
        (
            "lojas",
            montar_csv("lojas", 40, "L99;Loja;Curitiba;PR;Sul;norte;-49.2\n"),
            "latitude não é número",
        ),
        (
            "lojas",
            montar_csv("lojas", 40, "L99;Loja;Curitiba;PR;Sul;nan;-49.2\n"),
            "latitude não é número",
        ),
        (
            "produtos",
            montar_csv("produtos", 500, "SAB1;Arroz;mercearia;X;NaN\n"),
            "preco não é número",
        ),
    ],
)
def test_arquivo_invalido_falha_sem_alterar_a_tabela(bq, nome, conteudo, mensagem):
    with pytest.raises(ErroCarga, match=mensagem):
        carregar_cadastro(nome, "dev", landing(**{nome: conteudo}), bq)

    bq.create_table.assert_not_called()
    bq.load_table_from_json.assert_not_called()


# ---------- Linha de comando ----------


def rodar_main(monkeypatch, cliente_storage, cliente_bq, *argumentos) -> int:
    monkeypatch.setattr(cadastros.storage, "Client", lambda **_: cliente_storage)
    monkeypatch.setattr(cadastros.bigquery, "Client", lambda **_: cliente_bq)
    return main(list(argumentos))


def test_main_carrega_os_dois_por_padrao(monkeypatch, capsys, bq):
    assert rodar_main(monkeypatch, landing(), bq) == 0

    logs = [json.loads(linha) for linha in capsys.readouterr().out.splitlines()]
    assert [log["cadastro"] for log in logs] == ["lojas", "produtos"]
    assert [log["linhas_carregadas"] for log in logs] == [40, 500]


def test_main_carrega_so_o_escolhido(monkeypatch, bq):
    assert rodar_main(monkeypatch, landing(), bq, "--cadastro", "lojas") == 0
    assert bq.load_table_from_json.call_count == 1


def test_main_devolve_1_se_um_falhar_mas_tenta_o_outro(monkeypatch, capsys, bq):
    ruim = landing(lojas=montar_csv("lojas", 3))

    assert rodar_main(monkeypatch, ruim, bq) == 1

    logs = [json.loads(linha) for linha in capsys.readouterr().out.splitlines()]
    assert [log["severity"] for log in logs] == ["ERROR", "INFO"]


def test_main_devolve_1_quando_o_bigquery_recusa(monkeypatch, capsys, bq):
    bq.load_table_from_json.side_effect = None
    bq.load_table_from_json.return_value.result.side_effect = BadRequest("recusado")

    assert rodar_main(monkeypatch, landing(), bq, "--cadastro", "lojas") == 1

    log = json.loads(capsys.readouterr().out)
    assert log["severity"] == "ERROR"
    assert log["tipo_erro"] == "BadRequest"
