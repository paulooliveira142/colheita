# Labels padrão aplicadas em todo recurso que aceita labels.
locals {
  labels = {
    time     = "dados"
    projeto  = "colheita"
    ambiente = var.ambiente
  }
}
