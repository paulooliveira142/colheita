"""Inspeciona os dados gerados e mostra um exemplo de cada defeito (COL-010).

Uso (na raiz do repositório):
    python -m ingestao.gerador.inspecionar --saida dados_gerados
"""

from __future__ import annotations

import argparse
import csv
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

import pyarrow.parquet as pq


def titulo(texto: str) -> None:
    print(f"\n=== {texto} ===")


def sku_sujo(sku: str) -> bool:
    return sku != sku.strip().upper()


def ler_vendas(saida: Path) -> list[dict]:
    linhas = []
    for arquivo in sorted(saida.glob("vendas/*/*.parquet")):
        for linha in pq.read_table(arquivo).to_pylist():
            linha["_arquivo"] = arquivo.name
            linhas.append(linha)
    return linhas


def ler_estoque(arquivo: Path) -> list[dict]:
    with arquivo.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f, delimiter=";"))


def inspecionar_pastas(saida: Path) -> None:
    titulo("Pastas por dia")
    dias_estoque = sorted(p.name for p in (saida / "estoque").iterdir() if p.is_dir())
    dias_vendas = sorted(p.name for p in (saida / "vendas").iterdir() if p.is_dir())
    print(f"estoque: {len(dias_estoque)} pastas | vendas: {len(dias_vendas)} pastas")
    # Dia sem arquivo: datas que faltam entre a primeira e a última pasta
    inicio, fim = (
        date.fromisoformat(dias_vendas[0]),
        date.fromisoformat(dias_vendas[-1]),
    )
    todos = {
        (inicio + timedelta(days=n)).isoformat() for n in range((fim - inicio).days + 1)
    }
    faltando = sorted(todos - set(dias_vendas))
    print(
        f"dias sem arquivo: {faltando or 'nenhum (use --dia-sem-arquivo para simular)'}"
    )


def inspecionar_vendas(saida: Path) -> None:
    linhas = ler_vendas(saida)
    colunas = [c for c in linhas[0] if c != "_arquivo"]

    titulo("Vendas: item duplicado (linha idêntica duas vezes no mesmo arquivo)")
    contagem = Counter((li["_arquivo"], *(li[c] for c in colunas)) for li in linhas)
    duplicadas = [chave for chave, n in contagem.items() if n > 1]
    print(f"total: {len(duplicadas)}")
    arquivo, pedido, item = duplicadas[0][:3]
    print(f"exemplo: {arquivo} -> pedido {pedido}, item {item}")

    titulo("Vendas: SKU com espaço ou minúscula")
    sujos = [li for li in linhas if sku_sujo(li["sku"])]
    print(f"total: {len(sujos)}")
    print(f"exemplo: {sujos[0]['_arquivo']} -> sku {sujos[0]['sku']!r}")

    titulo("Vendas: preço nulo")
    nulos = [li for li in linhas if li["valor_unitario"] is None]
    print(f"total: {len(nulos)}")
    print(f"exemplo: {nulos[0]['_arquivo']} -> pedido {nulos[0]['pedido_id']}")

    titulo("Vendas: cancelamento que chega dias depois")
    pagos = {
        (li["pedido_id"], li["item_seq"]): li["_arquivo"]
        for li in linhas
        if li["status"] == "pago"
    }
    for li in linhas:
        chave = (li["pedido_id"], li["item_seq"])
        if (
            li["status"] == "cancelado"
            and pagos.get(chave, li["_arquivo"]) < li["_arquivo"]
        ):
            print(f"pedido {chave[0]}, item {chave[1]}")
            print(f"  pago em      {pagos[chave]}")
            print(
                f"  cancelado em {li['_arquivo']} (atualizado_em {li['atualizado_em']})"
            )
            break


def inspecionar_estoque(saida: Path) -> None:
    arquivo = min(saida.glob("estoque/*/*.csv"))
    linhas = ler_estoque(arquivo)

    titulo(f"Estoque ({arquivo.name}): linha duplicada")
    contagem = Counter(tuple(li.values()) for li in linhas)
    duplicada = next(chave for chave, n in contagem.items() if n > 1)
    print(f"exemplo: {';'.join(duplicada)}")

    titulo("Estoque: SKU com espaço ou minúscula")
    sujo = next(li for li in linhas if sku_sujo(li["sku"]))
    print(f"exemplo: loja {sujo['loja_id']} -> sku {sujo['sku']!r}")

    titulo("Estoque: quantidade nula (campo vazio no CSV)")
    nulo = next(li for li in linhas if li["quantidade_estoque"] == "")
    print(f"exemplo: {';'.join(nulo.values())}")

    titulo("Estoque: ruptura (quantidade 0) - não é defeito, é o que o painel mede")
    print(f"total: {sum(li['quantidade_estoque'] == '0' for li in linhas)} linhas")


def main() -> None:
    parser = argparse.ArgumentParser(description="Mostra exemplos dos defeitos.")
    parser.add_argument("--saida", type=Path, default=Path("dados_gerados"))
    saida = parser.parse_args().saida
    inspecionar_pastas(saida)
    inspecionar_vendas(saida)
    inspecionar_estoque(saida)


if __name__ == "__main__":
    main()
