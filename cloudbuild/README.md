# cloudbuild/

Pipelines de CI/CD do repositório `colheita` (card COL-009).

| Arquivo | Gatilho | Quando roda | O que faz |
|---|---|---|---|
| `pr_validacao.yaml` | `pr-validacao` | PR aberto ou atualizado contra a `main` | fmt, validate (dev e prd), plan em dev, ruff e pytest |
| `dev_aplicar.yaml` | `dev-aplicar` | Push na `main` (merge) | plan e apply em dev |
| `prd_aplicar.yaml` | `prd-aplicar` | Manual, com aprovação obrigatória | plan e apply em prd |

`imagem_externo.yaml` não tem gatilho: constrói a imagem do job `ingestao-externo` quando
você roda `gcloud builds submit` (comando em `ingestao/jobs/externo/README.md`).

Todos os gatilhos ficam no projeto `colheita-dev-po14`, região `southamerica-east1`,
e usam a service account `sa-cloudbuild@colheita-dev-po14.iam.gserviceaccount.com`.
Nenhuma chave JSON é usada: o Terraform se autentica pela identidade do próprio build.

## Papéis da sa-cloudbuild

Concedidos à mão (exceção manual: a pipeline não consegue dar permissão a si mesma).
**Regra:** todo card que trouxer um tipo de recurso novo ao Terraform acrescenta aqui
o papel correspondente e o concede nos dois projetos **antes do merge** (sem isso, erro 403).

| Papel | ID | Projetos | Por quê |
|---|---|---|---|
| Administrador do Storage | `roles/storage.admin` | dev e prd | Bucket de landing e state do Terraform |
| Proprietário de dados do BigQuery | `roles/bigquery.dataOwner` | dev e prd | Datasets |
| Administrador de conta de serviço | `roles/iam.serviceAccountAdmin` | dev e prd | Service accounts |
| Administrador do Service Usage | `roles/serviceusage.serviceUsageAdmin` | dev e prd | Ativar APIs |
| Administrador do Secret Manager | `roles/secretmanager.admin` | dev e prd | Segredo `webhook-alertas` e quem pode lê-lo (COL-013) |
| Administrador do Artifact Registry | `roles/artifactregistry.admin` | dev e prd | Repositório de imagens `colheita` (COL-013) |
| Administrador de IAM do projeto, **com condição** | `roles/resourcemanager.projectIamAdmin` | dev e prd | Conceder papéis no nível do projeto (COL-013) |
| Gravador de registros | `roles/logging.logWriter` | só dev | Logs dos builds (rodam em dev) |

### Condição do Administrador de IAM do projeto

Sem limite, este papel permitiria à pipeline dar qualquer papel a qualquer conta,
inclusive Proprietário. A condição `so-papeis-permitidos` só deixa conceder ou
remover, no nível do projeto, os papéis desta lista:

```text
api.getAttribute('iam.googleapis.com/modifiedGrantsByRole', []).hasOnly(['roles/bigquery.jobUser'])
```

Quando um card precisar de outro papel no nível do projeto, acrescente-o à lista
(no máximo 10), aqui e no console, nos dois projetos, antes do merge.
Nunca inclua papéis que permitem dar acesso a outros.

## Quem aprova prd

Papel **Aprovador do Cloud Build** (`roles/cloudbuild.builds.approver`) no projeto de dev.
