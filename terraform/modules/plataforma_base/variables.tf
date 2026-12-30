variable "id_projeto" {
  description = "ID do projeto GCP (ex.: colheita-dev-po14)."
  type        = string
}

variable "regiao" {
  description = "Região de todos os recursos."
  type        = string
  default     = "southamerica-east1"
}

variable "ambiente" {
  description = "Nome do ambiente; vira a label 'ambiente'."
  type        = string

  validation {
    condition     = contains(["dev", "prd"], var.ambiente)
    error_message = "O ambiente deve ser 'dev' ou 'prd'."
  }
}

variable "dias_retencao_landing" {
  description = "Depois de quantos dias os objetos do bucket de landing são apagados."
  type        = number
  default     = 90

  validation {
    condition     = var.dias_retencao_landing >= 1
    error_message = "A retenção deve ser de pelo menos 1 dia."
  }
}

variable "datasets" {
  description = "Datasets do BigQuery: nome => descrição."
  type        = map(string)
  default = {
    raw_estoque = "Camada raw: arquivos de estoque das lojas, exatamente como chegaram."
    raw_vendas  = "Camada raw: arquivos de vendas das lojas, exatamente como chegaram."
    raw_externo = "Camada raw: dados de fontes externas, exatamente como chegaram."
    raw_app     = "Camada raw: eventos do app de delivery, exatamente como chegaram."
    trusted     = "Camada trusted: dados limpos, tipados e sem duplicidade."
    refined     = "Camada refined: fatos, dimensões e agregados prontos para consumo (teste da pipeline)."
  }
}

variable "service_accounts" {
  description = "Service accounts: account_id => descrição. Os papéis ficam nos arquivos iam_*.tf."
  type        = map(string)
  default = {
    sa-ingestao   = "Executa os jobs de ingestão (Cloud Run)."
    sa-dataform   = "Executa as transformações do Dataform."
    sa-airflow    = "Executa as DAGs do Airflow gerenciado."
    sa-cloudbuild = "Executa o CI/CD no Cloud Build."
  }
}
