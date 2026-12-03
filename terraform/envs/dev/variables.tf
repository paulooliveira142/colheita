variable "id_projeto" {
  description = "ID do projeto GCP deste ambiente."
  type        = string
}

variable "regiao" {
  description = "Região padrão dos recursos."
  type        = string
  default     = "southamerica-east1"
}

variable "ambiente" {
  description = "Nome do ambiente (dev ou prd)."
  type        = string
}

variable "dias_retencao_landing" {
  description = "Dias até apagar objetos do bucket de landing."
  type        = number
  default     = 90
}
