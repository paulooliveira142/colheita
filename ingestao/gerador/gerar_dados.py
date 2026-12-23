"""Gerador de dados fictícios da Rede Sabiá (card COL-010).

Gera, para um intervalo de datas:
- cadastros/lojas/lojas.csv e cadastros/produtos/produtos.csv (uma vez);
- estoque/AAAA-MM-DD/estoque_AAAA-MM-DD.csv (posição diária, separada por ";");
- vendas/AAAA-MM-DD/vendas_AAAA-MM-DD.parquet (itens vendidos no dia).

Opcionalmente, envia tudo para o bucket de landing no Cloud Storage.

Reprodutibilidade: com a mesma semente e as mesmas datas, os arquivos saem
idênticos byte a byte. Cada dia usa um gerador aleatório próprio, criado a
partir de "semente + data", então as vendas novas de um dia não mudam quando
o intervalo muda. (Os cancelamentos que chegam num dia dependem dos dias
anteriores estarem no intervalo.)

DEFEITOS PROPOSITAIS (dados reais chegam sujos; a trusted, na Fase 6, limpa):
1. Itens duplicados: a mesma linha aparece duas vezes no arquivo.
   Por quê: sistemas de origem reenviam registros ("pelo menos uma vez").
   A trusted precisa deduplicar.
2. SKU com espaço e letra minúscula (ex.: " sab00042"): por quê: digitação
   manual e PDVs antigos. A trusted precisa padronizar (trim + maiúsculas),
   senão o mesmo produto vira dois.
3. Valores nulos: preço nulo em vendas e quantidade nula em estoque.
   Por quê: falhas de integração. A trusted decide descartar ou tratar,
   e os testes de qualidade (Fase 8) precisam detectar.
4. Cancelamentos que chegam dias depois: um item pago no dia D reaparece no
   arquivo de D+1 a D+5 com status "cancelado". Por quê: é assim que
   sistemas transacionais funcionam. A raw guarda todas as versões e a
   trusted fica só com a mais recente (atualizado_em).
5. Dia sem arquivo (opcional, --dia-sem-arquivo): nenhum arquivo é gerado
   para a data. Por quê: arquivos atrasam ou somem; a DAG (Fase 7) precisa
   esperar, falhar e avisar. Os cancelamentos previstos para esse dia
   chegam no dia seguinte.

Não é defeito, mas é armadilha: data_hora_venda está em UTC. Vendas depois
das 21h (Brasília) aparecem com data UTC do dia seguinte. A trusted converte
para o horário de Brasília (COL-017).
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import random
import sys
import time
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
from faker import Faker

from ingestao.gerador.catalogo import CATEGORIAS, CIDADES_LOJAS, MARCAS

SEMENTE_PADRAO = 42
TOTAL_PRODUTOS = 500
FUSO_BRASILIA = timezone(timedelta(hours=-3))  # sem horário de verão desde 2019

# Proporções dos defeitos (fração das linhas afetadas)
TAXA_DUPLICADOS_VENDAS = 0.01
TAXA_SKU_SUJO_VENDAS = 0.02
TAXA_PRECO_NULO = 0.005
TAXA_CANCELAMENTO_TARDIO = 0.03
TAXA_DUPLICADOS_ESTOQUE = 0.005
TAXA_SKU_SUJO_ESTOQUE = 0.01
TAXA_QUANTIDADE_NULA = 0.005
TAXA_RUPTURA = 0.03  # estoque zerado: não é defeito, é o sinal que o painel mede

COLUNAS_LOJAS = ["loja_id", "nome", "cidade", "uf", "regiao", "latitude", "longitude"]
COLUNAS_PRODUTOS = ["sku", "nome", "categoria", "marca", "preco"]
COLUNAS_ESTOQUE = ["data_posicao", "loja_id", "sku", "quantidade_estoque"]

# Schema explícito do Parquet de vendas: o carregador do COL-012 confia nele
SCHEMA_VENDAS = pa.schema(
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

logger = logging.getLogger("gerador")


class FormatadorJson(logging.Formatter):
    """Escreve cada log como uma linha JSON (formato que o Cloud Logging entende)."""

    def format(self, record: logging.LogRecord) -> str:
        registro = {
            "timestamp": datetime.now(UTC).isoformat(),
            "severity": record.levelname,
            "message": record.getMessage(),
            "componente": "gerador",
        }
        registro.update(getattr(record, "campos", {}))
        return json.dumps(registro, ensure_ascii=False, default=str)


def configurar_logs() -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(FormatadorJson())
    logger.handlers = [handler]
    logger.setLevel(logging.INFO)
    logger.propagate = False


def dinheiro(valor: float | Decimal) -> Decimal:
    """Arredonda para centavos, como o caixa faz."""
    return Decimal(str(valor)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def sujar_sku(sku: str, rng: random.Random) -> str:
    """Defeito 2: devolve o SKU com espaço e/ou letra minúscula."""
    return rng.choice([sku.lower(), f" {sku}", f"{sku} ", f" {sku.lower()} "])


# ---------- Cadastros ----------


def gerar_lojas(semente: int) -> list[dict]:
    """40 lojas com cidade real, UF, região e coordenadas."""
    fake = Faker("pt_BR")
    fake.seed_instance(semente)  # Faker com semente própria: nomes reproduzíveis
    lojas = []
    for numero, (cidade, uf, regiao, lat, lon) in enumerate(CIDADES_LOJAS, start=1):
        lojas.append(
            {
                "loja_id": f"L{numero:03d}",
                "nome": f"Sabiá {cidade} - {fake.bairro()}",
                "cidade": cidade,
                "uf": uf,
                "regiao": regiao,
                "latitude": f"{lat:.4f}",
                "longitude": f"{lon:.4f}",
            }
        )
    return lojas


def gerar_produtos(semente: int) -> list[dict]:
    """500 produtos com SKU, nome, categoria, marca e preço de tabela."""
    rng = random.Random(f"{semente}-produtos")
    categorias = sorted(CATEGORIAS)  # ordem fixa: reprodutível
    produtos = []
    for numero in range(1, TOTAL_PRODUTOS + 1):
        categoria = categorias[(numero - 1) % len(categorias)]
        info = CATEGORIAS[categoria]
        tipo = rng.choice(info["tipos"])
        marca = rng.choice(MARCAS)
        tamanho = rng.choice(info["tamanhos"])
        preco_min, preco_max = info["preco"]
        produtos.append(
            {
                "sku": f"SAB{numero:05d}",
                "nome": f"{tipo} {marca} {tamanho}",
                "categoria": categoria,
                "marca": marca,
                "preco": dinheiro(rng.uniform(preco_min, preco_max)),
            }
        )
    return produtos


# ---------- Vendas ----------


@dataclass
class ResultadoVendasDia:
    linhas: list[dict]
    cancelamentos_futuros: list[tuple[date, dict]]


def horario_utc(
    dia: date, rng: random.Random, hora_min: int, hora_max: int
) -> datetime:
    """Sorteia um horário local de Brasília no dia e devolve em UTC."""
    local = datetime(
        dia.year,
        dia.month,
        dia.day,
        rng.randint(hora_min, hora_max),
        rng.randint(0, 59),
        rng.randint(0, 59),
        tzinfo=FUSO_BRASILIA,
    )
    return local.astimezone(UTC)


def gerar_vendas_dia(
    dia: date, lojas: list[dict], produtos: list[dict], rng: random.Random
) -> ResultadoVendasDia:
    """Gera os itens vendidos no dia (limpos) e agenda os cancelamentos tardios."""
    fator_fim_de_semana = {5: 1.3, 6: 1.15}.get(dia.weekday(), 1.0)
    linhas: list[dict] = []
    futuros: list[tuple[date, dict]] = []

    for numero_loja, loja in enumerate(lojas, start=1):
        total_pedidos = int(rng.randint(40, 90) * fator_fim_de_semana)
        for seq in range(1, total_pedidos + 1):
            pedido_id = f"P{dia:%Y%m%d}{numero_loja:02d}{seq:04d}"
            vendido_em = horario_utc(dia, rng, 7, 21)
            canal = "app" if rng.random() < 0.25 else "loja"
            for item_seq in range(1, rng.randint(1, 8) + 1):
                produto = rng.choice(produtos)
                quantidade = rng.randint(1, 5)
                linha = {
                    "pedido_id": pedido_id,
                    "item_seq": item_seq,
                    "loja_id": loja["loja_id"],
                    "sku": produto["sku"],
                    "quantidade": quantidade,
                    "valor_unitario": produto["preco"],
                    "valor_total": dinheiro(produto["preco"] * quantidade),
                    "status": "pago",
                    "canal": canal,
                    "data_hora_venda": vendido_em,
                    "atualizado_em": vendido_em,
                }
                linhas.append(linha)

                # Defeito 4: cancelamento que chega de 1 a 5 dias depois
                if rng.random() < TAXA_CANCELAMENTO_TARDIO:
                    dia_cancelamento = dia + timedelta(days=rng.randint(1, 5))
                    cancelado = dict(linha)
                    cancelado["status"] = "cancelado"
                    cancelado["atualizado_em"] = horario_utc(
                        dia_cancelamento, rng, 8, 20
                    )
                    futuros.append((dia_cancelamento, cancelado))

    return ResultadoVendasDia(linhas=linhas, cancelamentos_futuros=futuros)


def aplicar_defeitos_vendas(linhas: list[dict], rng: random.Random) -> list[dict]:
    """Aplica os defeitos 1, 2 e 3 sobre as linhas do arquivo do dia."""
    sujas = []
    for linha in linhas:
        linha = dict(linha)
        if rng.random() < TAXA_SKU_SUJO_VENDAS:  # defeito 2
            linha["sku"] = sujar_sku(linha["sku"], rng)
        if rng.random() < TAXA_PRECO_NULO:  # defeito 3
            linha["valor_unitario"] = None
            linha["valor_total"] = None
        sujas.append(linha)
        if rng.random() < TAXA_DUPLICADOS_VENDAS:  # defeito 1
            sujas.append(dict(linha))
    return sujas


def gravar_vendas(caminho: Path, linhas: list[dict]) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    tabela = pa.Table.from_pylist(linhas, schema=SCHEMA_VENDAS)
    pq.write_table(tabela, caminho, compression="snappy")


# ---------- Estoque ----------


def gerar_estoque_base(semente: int, lojas: list[dict], produtos: list[dict]) -> dict:
    """Nível médio de estoque de cada produto em cada loja (fixo no período)."""
    rng = random.Random(f"{semente}-estoque-base")
    return {
        (loja["loja_id"], produto["sku"]): rng.randint(5, 200)
        for loja in lojas
        for produto in produtos
    }


def gerar_estoque_dia(dia: date, base: dict, rng: random.Random) -> list[dict]:
    """Posição de estoque no fim do dia, com os defeitos 1, 2 e 3."""
    linhas = []
    for (loja_id, sku), nivel in base.items():
        if rng.random() < TAXA_RUPTURA:
            quantidade: int | None = 0
        else:
            quantidade = max(0, int(nivel * rng.uniform(0.6, 1.4)))
        if rng.random() < TAXA_QUANTIDADE_NULA:  # defeito 3
            quantidade = None
        if rng.random() < TAXA_SKU_SUJO_ESTOQUE:  # defeito 2
            sku = sujar_sku(sku, rng)
        linha = {
            "data_posicao": dia.isoformat(),
            "loja_id": loja_id,
            "sku": sku,
            "quantidade_estoque": quantidade,
        }
        linhas.append(linha)
        if rng.random() < TAXA_DUPLICADOS_ESTOQUE:  # defeito 1
            linhas.append(dict(linha))
    return linhas


def gravar_csv(caminho: Path, colunas: list[str], linhas: list[dict]) -> None:
    """CSV UTF-8 separado por ';', com '\\n' no fim da linha (igual no Windows)."""
    caminho.parent.mkdir(parents=True, exist_ok=True)
    with caminho.open("w", encoding="utf-8", newline="") as arquivo:
        escritor = csv.DictWriter(
            arquivo, fieldnames=colunas, delimiter=";", lineterminator="\n"
        )
        escritor.writeheader()
        escritor.writerows(linhas)  # None vira campo vazio: é o nulo do CSV


# ---------- Orquestração ----------


def dias_do_intervalo(inicio: date, fim: date) -> list[date]:
    return [inicio + timedelta(days=n) for n in range((fim - inicio).days + 1)]


def gerar(
    data_inicial: date,
    data_final: date,
    saida: Path,
    semente: int = SEMENTE_PADRAO,
    dia_sem_arquivo: date | None = None,
) -> dict:
    """Gera todos os arquivos do intervalo em `saida`. Devolve um resumo."""
    if data_final < data_inicial:
        raise ValueError("data_final não pode ser anterior a data_inicial")

    lojas = gerar_lojas(semente)
    produtos = gerar_produtos(semente)
    gravar_csv(saida / "cadastros/lojas/lojas.csv", COLUNAS_LOJAS, lojas)
    gravar_csv(saida / "cadastros/produtos/produtos.csv", COLUNAS_PRODUTOS, produtos)

    base_estoque = gerar_estoque_base(semente, lojas, produtos)
    pendentes: dict[date, list[dict]] = {}  # cancelamentos que ainda vão chegar
    resumo = {"dias_gerados": 0, "linhas_vendas": 0, "linhas_estoque": 0}

    for dia in dias_do_intervalo(data_inicial, data_final):
        inicio = time.perf_counter()
        rng = random.Random(f"{semente}-{dia.isoformat()}")  # um rng por dia
        vendas = gerar_vendas_dia(dia, lojas, produtos, rng)
        for dia_alvo, linha in vendas.cancelamentos_futuros:
            pendentes.setdefault(dia_alvo, []).append(linha)
        estoque = gerar_estoque_dia(dia, base_estoque, rng)

        pasta_vendas = saida / "vendas" / dia.isoformat()
        pasta_estoque = saida / "estoque" / dia.isoformat()

        if dia == dia_sem_arquivo:  # defeito 5
            # Remove arquivos de execuções anteriores, para o dia ficar vazio de fato
            for pasta in (pasta_vendas, pasta_estoque):
                for arquivo in pasta.glob("*"):
                    arquivo.unlink()
            # Os cancelamentos previstos para hoje passam para amanhã
            atrasados = pendentes.pop(dia, [])
            pendentes.setdefault(dia + timedelta(days=1), []).extend(atrasados)
            logger.warning(
                "dia sem arquivo (defeito proposital)",
                extra={"campos": {"data_referencia": dia.isoformat()}},
            )
            continue

        linhas_vendas = aplicar_defeitos_vendas(
            vendas.linhas + pendentes.pop(dia, []), rng
        )
        gravar_vendas(pasta_vendas / f"vendas_{dia.isoformat()}.parquet", linhas_vendas)
        gravar_csv(
            pasta_estoque / f"estoque_{dia.isoformat()}.csv", COLUNAS_ESTOQUE, estoque
        )

        resumo["dias_gerados"] += 1
        resumo["linhas_vendas"] += len(linhas_vendas)
        resumo["linhas_estoque"] += len(estoque)
        logger.info(
            "dia gerado",
            extra={
                "campos": {
                    "data_referencia": dia.isoformat(),
                    "linhas_vendas": len(linhas_vendas),
                    "linhas_estoque": len(estoque),
                    "duracao_s": round(time.perf_counter() - inicio, 2),
                }
            },
        )
    return resumo


def enviar_para_landing(
    saida: Path, bucket: str, projeto: str, dia_sem_arquivo: date | None = None
) -> int:
    """Envia os arquivos para gs://<bucket>/ mantendo as pastas.

    Usa as credenciais padrão do gcloud (ADC); nenhuma chave JSON.
    Reenviar sobrescreve o mesmo objeto, então rodar de novo não duplica nada.
    """
    from google.cloud import storage  # importado só aqui: gerar não exige a lib

    cliente = storage.Client(project=projeto)
    destino = cliente.bucket(bucket)

    if dia_sem_arquivo:
        for pasta in ("vendas", "estoque"):
            prefixo = f"{pasta}/{dia_sem_arquivo.isoformat()}/"
            if any(cliente.list_blobs(bucket, prefix=prefixo, max_results=1)):
                logger.warning(
                    "o bucket já tem arquivos do dia sem arquivo; apague à mão "
                    "se quiser simular a falta",
                    extra={"campos": {"prefixo": f"gs://{bucket}/{prefixo}"}},
                )

    enviados = 0
    for arquivo in sorted(p for p in saida.rglob("*") if p.is_file()):
        nome_objeto = arquivo.relative_to(saida).as_posix()
        destino.blob(nome_objeto).upload_from_filename(str(arquivo))
        enviados += 1
    logger.info(
        "upload concluído",
        extra={"campos": {"bucket": bucket, "arquivos_enviados": enviados}},
    )
    return enviados


def ler_data(texto: str) -> date:
    try:
        return date.fromisoformat(texto)
    except ValueError as erro:
        raise argparse.ArgumentTypeError(
            f"data inválida: {texto} (use AAAA-MM-DD)"
        ) from erro


def criar_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Gera dados fictícios da Rede Sabiá.")
    parser.add_argument("--data-inicial", type=ler_data, required=True)
    parser.add_argument("--data-final", type=ler_data, required=True)
    parser.add_argument("--saida", type=Path, default=Path("dados_gerados"))
    parser.add_argument("--semente", type=int, default=SEMENTE_PADRAO)
    parser.add_argument("--dia-sem-arquivo", type=ler_data, default=None)
    parser.add_argument(
        "--enviar", action="store_true", help="envia os arquivos para a landing"
    )
    parser.add_argument("--bucket", default="colheita-dev-po14-landing")
    parser.add_argument("--projeto", default="colheita-dev-po14")
    return parser


def main(argv: list[str] | None = None) -> int:
    configurar_logs()
    args = criar_parser().parse_args(argv)
    logger.info(
        "início da geração",
        extra={
            "campos": {
                "data_inicial": args.data_inicial.isoformat(),
                "data_final": args.data_final.isoformat(),
                "semente": args.semente,
                "saida": str(args.saida),
            }
        },
    )
    resumo = gerar(
        args.data_inicial,
        args.data_final,
        args.saida,
        args.semente,
        args.dia_sem_arquivo,
    )
    logger.info("fim da geração", extra={"campos": resumo})
    if args.enviar:
        enviar_para_landing(args.saida, args.bucket, args.projeto, args.dia_sem_arquivo)
    return 0


if __name__ == "__main__":
    sys.exit(main())
