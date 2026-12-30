# Job `ingestao-externo`

Cloud Run job que busca o clima das cidades com loja e os feriados nacionais (COL-013).

| Fonte | Landing | Tabela | O que é trocado |
|---|---|---|---|
| [Open-Meteo](https://open-meteo.com/) (histórico) | `externo/clima/AAAA-MM-DD/` | `raw_externo.clima_diario` | partição `data` do dia |
| [BrasilAPI](https://brasilapi.com.br/) | `externo/feriados/AAAA/` | `raw_externo.feriados` | partição `date` do ano |

- As cidades vêm de `raw_vendas.lojas`; carregue os cadastros antes.
- Os campos mantêm o nome original da API. Os nomes em português vêm na trusted.
- Saída 0 = sucesso; 1 = falha na carga; 2 = argumento inválido.
- Se uma cidade vier sem valor, o dia não é gravado. Rode de novo mais tarde.
- Respostas 429 e 5xx são repetidas até 5 vezes, com espera de 2 a 32 segundos.
- Se o aviso no Discord falhar, o job registra um `WARNING` e termina com sucesso.

## Rodar na própria máquina

A partir da raiz, com a venv ativa e o login feito (ADC). Sem a variável
`WEBHOOK_ALERTAS`, o job só não publica o aviso.

```powershell
python -m ingestao.jobs.externo.main --data 2026-11-01
python -m ingestao.jobs.externo.main --data 2026-11-01 --data-final 2026-11-30
```

## Publicar em dev

Exceção manual: a imagem e o job são publicados com `gcloud`, não pelo Terraform.
Faça o commit antes, para a etiqueta da imagem apontar para o código certo.

```powershell
$tag    = git rev-parse --short HEAD
$imagem = "southamerica-east1-docker.pkg.dev/colheita-dev-po14/colheita/ingestao-externo"

# 1. Constrói a imagem no Cloud Build e guarda no Artifact Registry
gcloud builds submit . --config=cloudbuild/imagem_externo.yaml --substitutions="_TAG=$tag" --region=southamerica-east1 --default-buckets-behavior=regional-user-owned-bucket --project=colheita-dev-po14

# 2. Cria o job ou atualiza o que já existe
gcloud run jobs deploy ingestao-externo --image="${imagem}:$tag" --region=southamerica-east1 --project=colheita-dev-po14 --service-account="sa-ingestao@colheita-dev-po14.iam.gserviceaccount.com" --set-secrets="WEBHOOK_ALERTAS=webhook-alertas:latest" --max-retries=0 --task-timeout=20m --memory=512Mi --cpu=1 --labels="time=dados,projeto=colheita,ambiente=dev"

# 3. Executa para uma data
gcloud run jobs execute ingestao-externo --args="--data=2026-11-01" --region=southamerica-east1 --project=colheita-dev-po14 --wait
```

`--max-retries=0`: o job já repete as chamadas às APIs. Repetir o job inteiro
só multiplicaria os avisos de falha no canal.

## Como o job lê o segredo

O código só lê a variável de ambiente `WEBHOOK_ALERTAS`. Ao iniciar o job, o Cloud Run
busca o valor no Secret Manager usando a identidade da `sa-ingestao`, que tem leitura só
nesse segredo. Não há chave nem URL no código, na imagem ou nos logs.

## Fontes e licença

- Clima: [Weather data by Open-Meteo.com](https://open-meteo.com/), licença
  [CC-BY 4.0](https://creativecommons.org/licenses/by/4.0/). Uso não comercial.
- Feriados: BrasilAPI. A lista inclui pontos facultativos, como Carnaval e Corpus Christi.
