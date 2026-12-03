# Chama o módulo reutilizável com os valores deste ambiente.
module "plataforma_base" {
  source = "../../modules/plataforma_base"

  id_projeto            = var.id_projeto
  regiao                = var.regiao
  ambiente              = var.ambiente
  dias_retencao_landing = var.dias_retencao_landing
}
