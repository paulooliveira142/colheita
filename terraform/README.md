# terraform/ — Infraestrutura do Projeto Colheita

Versões fixadas: **Terraform 1.17.2** e **provider hashicorp/google 8.12.0**.

```
terraform/
├── bootstrap/                  # COL-007: bucket de state (criado com gcloud)
├── modules/
│   └── plataforma_base/        # módulo reutilizável: landing, datasets, service accounts, segredo, imagens e permissões
└── envs/
    ├── dev/                    # colheita-dev-po14 (state em envs/dev)
    └── prd/                    # colheita-prd-po14 (state em envs/prd)
```

- Bootstrap do bucket de state: veja `terraform/bootstrap/README.md`.
- `backend.tf` de cada ambiente foi criado no COL-007 e não muda.

## Rodar em dev

```powershell
cd C:\dev\colheita\terraform\envs\dev
terraform init
terraform providers lock -platform=windows_amd64 -platform=linux_amd64
terraform fmt -check -recursive ..\..
terraform validate
terraform plan "-out=dev.tfplan"   # aspas: sem elas o PowerShell corta o argumento no ponto
terraform apply dev.tfplan
terraform plan                     # deve mostrar "No changes."
```

**prd não é aplicado manualmente.** Fica para o CI/CD (COL-009), com aprovação.
