"""Testes do gerador de dados fictícios (COL-010).

Rodar a partir da raiz do repositório:  python -m pytest ingestao
"""

import csv
import hashlib
from datetime import UTC, date, datetime
from pathlib import Path

import pyarrow.parquet as pq
import pytest

from ingestao.gerador.gerar_dados import gerar, main

INICIO = date(2026, 11, 1)
FIM = date(2026, 11, 7)  # 7 dias bastam para ver todos os defeitos


def hashes(pasta: Path) -> dict[str, str]:
    """Mapa caminho relativo -> SHA-256 de todos os arquivos da pasta."""
    return {
        p.relative_to(pasta).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(pasta.rglob("*"))
        if p.is_file()
    }


def ler_csv(caminho: Path) -> list[dict]:
    with caminho.open(encoding="utf-8", newline="") as arquivo:
        return list(csv.DictReader(arquivo, delimiter=";"))


def ler_vendas(pasta: Path) -> list[dict]:
    linhas = []
    for arquivo in sorted(pasta.glob("vendas/*/*.parquet")):
        dia = arquivo.parent.name
        for linha in pq.read_table(arquivo).to_pylist():
            linha["_dia_arquivo"] = dia
            linhas.append(linha)
    return linhas


@pytest.fixture(scope="module")
def saida(tmp_path_factory) -> Path:
    """Gera uma vez e reaproveita nos testes que só leem os arquivos."""
    pasta = tmp_path_factory.mktemp("dados")
    gerar(INICIO, FIM, pasta, semente=42)
    return pasta


def test_mesma_semente_gera_arquivos_identicos(saida, tmp_path):
    gerar(INICIO, FIM, tmp_path, semente=42)
    assert hashes(saida) == hashes(tmp_path)


def test_semente_diferente_gera_arquivos_diferentes(saida, tmp_path):
    gerar(INICIO, FIM, tmp_path, semente=7)
    assert hashes(saida) != hashes(tmp_path)


def test_rodar_duas_vezes_na_mesma_pasta_da_o_mesmo_resultado(tmp_path):
    gerar(INICIO, FIM, tmp_path, semente=42)
    primeira = hashes(tmp_path)
    gerar(INICIO, FIM, tmp_path, semente=42)
    assert hashes(tmp_path) == primeira


def test_estrutura_de_pastas(saida):
    for n in range(1, 8):
        dia = f"2026-11-{n:02d}"
        assert (saida / f"estoque/{dia}/estoque_{dia}.csv").is_file()
        assert (saida / f"vendas/{dia}/vendas_{dia}.parquet").is_file()
    assert (saida / "cadastros/lojas/lojas.csv").is_file()
    assert (saida / "cadastros/produtos/produtos.csv").is_file()


def test_cadastro_de_lojas(saida):
    lojas = ler_csv(saida / "cadastros/lojas/lojas.csv")
    assert len(lojas) == 40
    assert len({loja["loja_id"] for loja in lojas}) == 40
    regioes = {loja["regiao"] for loja in lojas}
    assert regioes == {"Norte", "Nordeste", "Centro-Oeste", "Sudeste", "Sul"}
    assert sum(loja["regiao"] == "Sul" for loja in lojas) >= 10
    for loja in lojas:
        assert len(loja["uf"]) == 2
        assert -34 < float(loja["latitude"]) < 6  # dentro do Brasil
        assert -74 < float(loja["longitude"]) < -34


def test_cadastro_de_produtos(saida):
    produtos = ler_csv(saida / "cadastros/produtos/produtos.csv")
    assert len(produtos) == 500
    assert len({p["sku"] for p in produtos}) == 500
    assert all(p["categoria"] for p in produtos)


def test_estoque_separado_por_ponto_e_virgula(saida):
    primeira_linha = (
        (saida / "estoque/2026-11-01/estoque_2026-11-01.csv")
        .read_text(encoding="utf-8")
        .splitlines()[0]
    )
    assert primeira_linha == "data_posicao;loja_id;sku;quantidade_estoque"


def test_defeitos_no_estoque(saida):
    linhas = ler_csv(saida / "estoque/2026-11-01/estoque_2026-11-01.csv")
    assert len(linhas) > 40 * 500  # tem duplicadas além das 20.000 linhas
    chaves = [(li["loja_id"], li["sku"]) for li in linhas]
    assert len(chaves) != len(set(chaves)), "faltou linha duplicada"
    assert any(li["quantidade_estoque"] == "" for li in linhas), "faltou nulo"
    assert any(li["sku"] != li["sku"].strip().upper() for li in linhas), (
        "faltou SKU sujo"
    )
    assert any(li["quantidade_estoque"] == "0" for li in linhas), "faltou ruptura"


def test_defeitos_nas_vendas(saida):
    linhas = ler_vendas(saida)
    chaves = [
        (li["pedido_id"], li["item_seq"], li["status"], li["_dia_arquivo"])
        for li in linhas
    ]
    assert len(chaves) != len(set(chaves)), "faltou item duplicado"
    assert any(li["sku"] != li["sku"].strip().upper() for li in linhas), (
        "faltou SKU sujo"
    )
    assert any(li["valor_unitario"] is None for li in linhas), "faltou preço nulo"


def test_cancelamentos_chegam_dias_depois(saida):
    linhas = ler_vendas(saida)
    pagos = {
        (li["pedido_id"], li["item_seq"]): li["_dia_arquivo"]
        for li in linhas
        if li["status"] == "pago"
    }
    tardios = [
        li
        for li in linhas
        if li["status"] == "cancelado"
        and (li["pedido_id"], li["item_seq"]) in pagos
        and li["_dia_arquivo"] > pagos[(li["pedido_id"], li["item_seq"])]
    ]
    assert tardios, "nenhum cancelamento chegou depois do pagamento"
    for li in tardios:
        assert li["atualizado_em"] > li["data_hora_venda"]


def test_horarios_em_utc(saida):
    linha = ler_vendas(saida)[0]
    assert linha["data_hora_venda"].tzinfo is not None
    assert linha["data_hora_venda"].utcoffset() == datetime.now(UTC).utcoffset()


def test_dia_sem_arquivo(tmp_path):
    gerar(INICIO, FIM, tmp_path, semente=42, dia_sem_arquivo=date(2026, 11, 4))
    assert not list((tmp_path / "vendas").glob("2026-11-04/*"))
    assert not list((tmp_path / "estoque").glob("2026-11-04/*"))
    assert (tmp_path / "vendas/2026-11-05/vendas_2026-11-05.parquet").is_file()


def test_data_final_antes_da_inicial_da_erro(tmp_path):
    with pytest.raises(ValueError):
        gerar(FIM, INICIO, tmp_path)


def test_linha_de_comando(tmp_path, capsys):
    codigo = main(
        [
            "--data-inicial",
            "2026-11-01",
            "--data-final",
            "2026-11-01",
            "--saida",
            str(tmp_path),
        ]
    )
    assert codigo == 0
    assert (tmp_path / "vendas/2026-11-01/vendas_2026-11-01.parquet").is_file()
    assert '"severity": "INFO"' in capsys.readouterr().out  # logs em JSON
