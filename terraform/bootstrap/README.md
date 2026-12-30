# Bootstrap: buckets de state do Terraform

## Por que isto é uma exceção manual

Regra do projeto: toda infraestrutura é criada pelo Terraform.
Os buckets de state são a primeira exceção. O Terraform precisa do bucket
para guardar o próprio state antes de criar qualquer recurso
(problema do ovo e da galinha). Por isso eles são criados uma única vez,
fora do Terraform, com os comandos abaixo.

**Nenhum arquivo `.tf` deve declarar estes buckets.**

Outras exceções manuais do projeto:

- Papéis da `sa-cloudbuild` (COL-009): veja `cloudbuild/README.md`.
- Valor do segredo `webhook-alertas` (COL-013): o Terraform cria o segredo vazio e
  a URL do webhook é cadastrada à mão em **Segurança › Secret Manager › Nova versão**.
  Se passasse pelo Terraform, a URL ficaria em texto puro no state.
- Cloud Run job `ingestao-externo` (COL-013): publicado com `gcloud`
  (veja `ingestao/jobs/externo/README.md`).

## O que existe

| Ambiente | Projeto             | Bucket                           | Prefixo do state |
|----------|---------------------|----------------------------------|------------------|
| dev      | `colheita-dev-po14` | `gs://colheita-dev-po14-tfstate` | `envs/dev`       |
| prd      | `colheita-prd-po14` | `gs://colheita-prd-po14-tfstate` | `envs/prd`       |

Configuração dos dois buckets:

- Região `southamerica-east1`, classe `STANDARD`.
- Acesso uniforme (uniform bucket-level access) e prevenção de acesso público `enforced`.
- Versionamento de objetos ativo.
- Ciclo de vida (`lifecycle-tfstate.json`): guarda as 10 versões mais recentes
  e apaga versões antigas 30 dias depois de deixarem de ser a atual.
- Soft delete de 7 dias.
- Labels `time=dados`, `projeto=colheita`, `ambiente=<dev|prd>`.
- Criptografia padrão do Google (sem CMEK).
- **Sem** retention policy: ela impediria o Terraform de sobrescrever o state
  e de apagar o arquivo de trava (`.tflock`).

Histórico:

- dev: criado em 28/11/2026 pelo console.
- prd: criado em 29/11/2026 pelo console.
- Os dois foram conferidos com `describe` e testados com `terraform init` e o teste de trava.

## Como criar ou reaplicar a configuração

Os comandos podem ser repetidos sem erro: se o bucket já existe,
a criação é pulada e as configurações são reaplicadas.

Rode no PowerShell, **a partir da raiz do repositório**.

```powershell
# 1. Escolha o ambiente: dev ou prd
$amb     = "prd"
$projeto = "colheita-$amb-po14"
$bucket  = "gs://colheita-$amb-po14-tfstate"

# 2. Cria o bucket só se ele ainda não existir
gcloud storage buckets describe $bucket 2>$null | Out-Null
if ($LASTEXITCODE -ne 0) {
  gcloud storage buckets create $bucket `
    --project=$projeto `
    --location=southamerica-east1 `
    --default-storage-class=STANDARD `
    --uniform-bucket-level-access `
    --public-access-prevention `
    --soft-delete-duration=7d `
    --labels="time=dados,projeto=colheita,ambiente=$amb"
} else {
  Write-Host "Bucket $bucket ja existe. Reaplicando a configuracao."
}

# 3. Aplica (ou reaplica) versionamento, labels e ciclo de vida
gcloud storage buckets update $bucket `
  --versioning `
  --uniform-bucket-level-access `
  --public-access-prevention `
  --soft-delete-duration=7d `
  --update-labels="time=dados,projeto=colheita,ambiente=$amb" `
  --lifecycle-file=terraform/bootstrap/lifecycle-tfstate.json
```

## Como conferir

```powershell
gcloud storage buckets describe gs://colheita-<amb>-po14-tfstate
```

Esperado: `location: SOUTHAMERICA-EAST1`, `public_access_prevention: enforced`,
`uniform_bucket_level_access: true`, `versioning_enabled: true`,
`retentionDurationSeconds: '604800'`, as 3 labels e as 2 regras de ciclo de vida.

## Acesso

- Nenhum acesso público (`allUsers` / `allAuthenticatedUsers`).
- A `sa-cloudbuild` (de dev) acessa os dois buckets de state pelo papel
  **Administrador do Storage no projeto**, concedido manualmente no COL-009
  (veja `cloudbuild/README.md`).
- O state guarda valores sensíveis em texto puro: nunca copie para o repositório.

## Emergência: voltar uma versão do state

Só faça isso com **ninguém** rodando Terraform.

```powershell
# Lista as versões; o número depois do # é a geração
gcloud storage ls --all-versions gs://colheita-<amb>-po14-tfstate/envs/<amb>/default.tfstate

# Copia a geração escolhida por cima da versão atual
gcloud storage cp "gs://colheita-<amb>-po14-tfstate/envs/<amb>/default.tfstate#GERACAO" `
  gs://colheita-<amb>-po14-tfstate/envs/<amb>/default.tfstate
```

Depois rode `terraform plan` e confira se o resultado faz sentido.
