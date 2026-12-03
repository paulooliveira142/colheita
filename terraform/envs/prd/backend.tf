# Onde o Terraform guarda o state do ambiente prd.
# O bloco backend não aceita variáveis, por isso cada ambiente tem o seu arquivo.
terraform {
  backend "gcs" {
    bucket = "colheita-prd-po14-tfstate"
    prefix = "envs/prd" # "pasta" dentro do bucket
  }
}
