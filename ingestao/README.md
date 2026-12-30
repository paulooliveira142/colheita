# Ingestão

Código Python que gera os dados fictícios e carrega a camada raw no BigQuery.

## Carregadores da raw

Rode sempre a partir da raiz do repositório, com a venv ativa e o login feito
(`gcloud auth application-default login`).

| Comando | Origem na landing | Destino | O que é trocado |
|---|---|---|---|
| `python -m ingestao.carregadores.estoque --data AAAA-MM-DD` | `estoque/AAAA-MM-DD/*.csv` | `raw_estoque.posicao_diaria` | partição `data_posicao` do dia |
| `python -m ingestao.carregadores.vendas --data AAAA-MM-DD` | `vendas/AAAA-MM-DD/*.parquet` | `raw_vendas.itens_pedido` | partição `data_arquivo` do dia |
| `python -m ingestao.carregadores.cadastros` | `cadastros/{lojas,produtos}/*.csv` | `raw_vendas.lojas` e `raw_vendas.produtos` | tabela inteira |

- `--ambiente` aceita `dev` (padrão) ou `prd`.
- Todos são idempotentes: para reprocessar, rode o mesmo comando de novo.
- Saída 0 = sucesso; 1 = falha. Se o arquivo for recusado, a tabela não muda.
- `itens_pedido` guarda todas as versões de cada item (pago e, depois,
  cancelado). A versão mais recente é escolhida na trusted (COL-017).

O que é comum aos três e aos jobs fica em `carregadores/comum.py`.

## Jobs do Cloud Run

| Job | O que faz | Documentação |
|---|---|---|
| `ingestao-externo` | Clima e feriados em `raw_externo` | [`jobs/externo/README.md`](jobs/externo/README.md) |

## Testes

```bash
python -m pytest ingestao
```
