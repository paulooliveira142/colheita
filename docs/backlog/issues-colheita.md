<!-- Backlog do Projeto Colheita: 32 cards, alinhados ao guia do projeto (fonte da verdade). -->
<!-- Lido por scripts/criar_issues.ps1 e scripts/atualizar_issues.ps1. pontos: 0 = sem pontos no guia. -->

# COL-001 Ativar a conta e o faturamento
<!-- fase: 1 | pontos: 2 -->
**Fase 1 · Conta, faturamento e projetos** · História · **2 pontos**

## História de usuário
Como time de dados, queremos uma conta GCP com faturamento ativo e protegido, para começar o projeto sem risco de surpresas.

## Critérios de aceite
- [ ] Conta Google com verificação em duas etapas ativa
- [ ] Avaliação gratuita ativa, com créditos e prazo visíveis no faturamento
- [ ] ID da conta de faturamento anotado na Ficha
- [ ] Orçamento com alertas por e-mail configurado

## Passo a passo
Siga o card COL-001 na Fase 1 do guia do Projeto Colheita (prompts, checkpoints e rotina).

---

# COL-002 Criar os projetos de dev e prd
<!-- fase: 1 | pontos: 3 -->
**Fase 1 · Conta, faturamento e projetos** · História · **3 pontos**

## História de usuário
Como time de dados, queremos ambientes separados de desenvolvimento e produção, para testar sem risco de quebrar o que a diretoria usa.

## Critérios de aceite
- [ ] Projetos de dev e prd criados, com faturamento vinculado
- [ ] IDs e números dos projetos anotados na Ficha e nas instruções do Projeto no Claude
- [ ] APIs necessárias ativadas nos dois projetos
- [ ] Labels de time, projeto e ambiente aplicados

## Passo a passo
Siga o card COL-002 na Fase 1 do guia do Projeto Colheita (prompts, checkpoints e rotina).

---

# COL-003 Preparar a máquina de desenvolvimento
<!-- fase: 1 | pontos: 3 -->
**Fase 1 · Conta, faturamento e projetos** · Chore · **3 pontos**

## História de usuário
Como pessoa engenheira de dados, quero minha máquina pronta para trabalhar com a GCP, para não perder tempo com ambiente nas próximas fases.

## Critérios de aceite
- [ ] Google Cloud CLI, Python 3.12, Git, editor, Terraform e Docker instalados
- [ ] gcloud autenticado, com configurações separadas para dev e prd
- [ ] Bibliotecas Python conseguem acessar o projeto de dev sem arquivo de chave

## Passo a passo
Siga o card COL-003 na Fase 1 do guia do Projeto Colheita (prompts, checkpoints e rotina).

---

# COL-004 Montar o board e o backlog inicial
<!-- fase: 2 | pontos: 3 -->
**Fase 2 · Board, repositório e rotina** · Chore · **3 pontos**

## História de usuário
Como time, queremos todo o trabalho visível em um board, para saber o que está sendo feito, o que está travado e o que vem a seguir.

## Critérios de aceite
- [ ] Board com as colunas do fluxo do time e limite de WIP
- [ ] Backlog com os 32 cards do projeto, cada um com critérios de aceite
- [ ] Sprint 0 criada, com meta escrita

## Passo a passo
Siga o card COL-004 na Fase 2 do guia do Projeto Colheita (prompts, checkpoints e rotina).

---

# COL-005 Criar o repositório com proteções
<!-- fase: 2 | pontos: 3 -->
**Fase 2 · Board, repositório e rotina** · Chore · **3 pontos**

## História de usuário
Como time, queremos um repositório em que nada chegue à main sem pull request, para manter histórico, revisão e CI em todo código.

## Critérios de aceite
- [ ] Repositório privado colheita com estrutura de pastas definida
- [ ] Regra na main: exige PR e bloqueia force push e exclusão
- [ ] Arquivos-base: .gitignore, README, template de PR, templates de issue e guia de contribuição
- [ ] Primeiro PR aberto, revisado e integrado

## Passo a passo
Siga o card COL-005 na Fase 2 do guia do Projeto Colheita (prompts, checkpoints e rotina).

---

# COL-006 Combinar a rotina do time
<!-- fase: 2 | pontos: 1 -->
**Fase 2 · Board, repositório e rotina** · Chore · **1 ponto**

## História de usuário
Como time, queremos rituais e acordos claros, para que o trabalho flua sem depender de cobrança.

## Critérios de aceite
- [ ] Diário do projeto com modelo de daily
- [ ] Definition of Ready e Definition of Done escritas no CONTRIBUTING
- [ ] Agenda de review e retrospectiva do fim da sprint

## Passo a passo
Siga o card COL-006 na Fase 2 do guia do Projeto Colheita (prompts, checkpoints e rotina).

---

# COL-007 Bucket de state do Terraform
<!-- fase: 3 | pontos: 1 -->
**Fase 3 · Infraestrutura como código e CI** · Chore · **1 ponto**

## História de usuário
Como time, queremos o state do Terraform guardado em um lugar central e versionado, para que a pipeline e qualquer pessoa do time apliquem mudanças com segurança.

## Critérios de aceite
- [ ] Um bucket de state em cada projeto, com versionamento e sem acesso público
- [ ] Exceção manual registrada no README

## Passo a passo
Siga o card COL-007 na Fase 3 do guia do Projeto Colheita (prompts, checkpoints e rotina).

---

# COL-008 Recursos base com Terraform
<!-- fase: 3 | pontos: 5 -->
**Fase 3 · Infraestrutura como código e CI** · História · **5 pontos**

## História de usuário
Como time, queremos buckets, datasets e service accounts criados por código, para que dev e prd sejam idênticos e qualquer mudança passe por revisão.

## Critérios de aceite
- [ ] Bucket de landing com ciclo de vida de 90 dias e sem acesso público
- [ ] Datasets raw_estoque, raw_vendas, raw_externo, raw_app, trusted e refined em southamerica-east1
- [ ] Service accounts sa-ingestao, sa-dataform, sa-airflow e sa-cloudbuild criadas
- [ ] Labels em tudo que aceita labels
- [ ] Um segundo plan, depois do apply, não mostra mudanças

## Passo a passo
Siga o card COL-008 na Fase 3 do guia do Projeto Colheita (prompts, checkpoints e rotina).

---

# COL-009 CI/CD no Cloud Build
<!-- fase: 3 | pontos: 5 -->
**Fase 3 · Infraestrutura como código e CI** · História · **5 pontos**

## História de usuário
Como time, queremos que toda mudança seja validada automaticamente no PR e aplicada por pipeline, para que ninguém precise de permissão de escrita em prd na própria máquina.

## Critérios de aceite
- [ ] Em todo PR: formatação, validação e plan do Terraform em dev
- [ ] No merge na main: apply automático em dev
- [ ] Em prd: apply disparado manualmente, com aprovação
- [ ] A main exige o check do CI para aceitar merge

## Passo a passo
Siga o card COL-009 na Fase 3 do guia do Projeto Colheita (prompts, checkpoints e rotina).

---

# COL-010 Gerador de dados fictícios
<!-- fase: 4 | pontos: 5 -->
**Fase 4 · Dados fictícios e ingestão batch** · História · **5 pontos**

## História de usuário
Como time de dados, queremos dados sintéticos realistas, com defeitos conhecidos, para desenvolver e testar a plataforma sem usar dados pessoais reais.

## Critérios de aceite
- [ ] Gera 40 lojas (com cidades brasileiras reais e coordenadas), 500 produtos com categoria, vendas diárias em Parquet e posição de estoque diária em CSV separado por ponto e vírgula
- [ ] Recebe data inicial e final, com semente fixa para resultados reproduzíveis
- [ ] Inclui defeitos de propósito: itens duplicados, SKUs com espaço e letra minúscula, valores nulos, cancelamentos que chegam dias depois e, opcionalmente, um dia sem arquivo
- [ ] Envia os arquivos para a landing no padrão estoque/AAAA-MM-DD/ e vendas/AAAA-MM-DD/
- [ ] Lojas com estado (UF) e região do país (várias na região Sul); cadastros lojas.csv e produtos.csv enviados uma vez para cadastros/lojas/ e cadastros/produtos/

## Fora do escopo
- Dados de clientes (chegam na Fase 9).

## Passo a passo
Siga o card COL-010 na Fase 4 do guia do Projeto Colheita (prompts, checkpoints e rotina).

---

# COL-011 Ingestão diária de estoque
<!-- fase: 4 | pontos: 5 -->
**Fase 4 · Dados fictícios e ingestão batch** · História · **5 pontos**

## História de usuário
Como analista de dados, quero a posição de estoque de cada loja no BigQuery todo dia, para calcular a ruptura de produtos.

## Critérios de aceite
- [ ] O CSV do dia é carregado em raw_estoque.posicao_diaria, particionada por data_posicao
- [ ] Rodar a carga duas vezes para o mesmo dia não duplica dados
- [ ] Schema explícito, com colunas de controle _arquivo_origem e _carregado_em
- [ ] Carga com menos de 1.000 linhas falha com erro claro
- [ ] Logs estruturados com data, linhas carregadas e tempo

## Passo a passo
Siga o card COL-011 na Fase 4 do guia do Projeto Colheita (prompts, checkpoints e rotina).

---

# COL-012 Ingestão diária de vendas
<!-- fase: 4 | pontos: 3 -->
**Fase 4 · Dados fictícios e ingestão batch** · História · **3 pontos**

## História de usuário
Como analista, quero os itens vendidos de cada dia no BigQuery, para construir o painel de vendas.

## Critérios de aceite
- [ ] Parquet do dia carregado em raw_vendas.itens_pedido, particionada pela data do arquivo
- [ ] Todas as versões de cada item são mantidas na raw (deduplicação acontece na trusted)
- [ ] Mesmo padrão de idempotência, logs e testes do card de estoque
- [ ] Cadastros de lojas e produtos carregados (tabela inteira, idempotente) em raw_vendas.lojas e raw_vendas.produtos

## Passo a passo
Siga o card COL-012 na Fase 4 do guia do Projeto Colheita (prompts, checkpoints e rotina).

---

# COL-013 Job de clima e feriados
<!-- fase: 5 | pontos: 5 -->
**Fase 5 · API externa e streaming** · História · **5 pontos**

## História de usuário
Como analista, quero o clima diário de cada cidade com loja e os feriados nacionais, para explicar variações de venda.

## Critérios de aceite
- [ ] Cloud Run job ingestao-externo, em Python, rodando com a sa-ingestao
- [ ] Para a data de referência, busca o clima diário (máxima, mínima e chuva) de cada cidade com loja na API Open-Meteo e os feriados nacionais do ano na BrasilAPI
- [ ] Grava JSON Lines na landing (externo/clima/AAAA-MM-DD/ e externo/feriados/AAAA/) e carrega em raw_externo
- [ ] Reexecutar a mesma data não duplica dados
- [ ] Respostas 429 e 5xx são repetidas com espera crescente
- [ ] Repositório colheita do Artifact Registry (southamerica-east1) criado pelo Terraform, com a imagem do job; cidades lidas de raw_vendas.lojas
- [ ] Ao terminar, publica um resumo no canal de alertas, usando um webhook guardado no Secret Manager

## Passo a passo
Siga o card COL-013 na Fase 5 do guia do Projeto Colheita (prompts, checkpoints e rotina).

---

# COL-014 Eventos do app em streaming
<!-- fase: 5 | pontos: 5 -->
**Fase 5 · API externa e streaming** · História · **5 pontos**

## História de usuário
Como time de produto, queremos os eventos do app no BigQuery em segundos, para analisar o funil de compra.

## Critérios de aceite
- [ ] Tópico eventos-app e tópico de dead-letter eventos-app-dlq
- [ ] Assinatura do tipo BigQuery gravando em raw_app.eventos, particionada pelo horário de publicação, com metadados
- [ ] Simulador que publica sessões realistas, com uma pequena parte de mensagens malformadas
- [ ] Tudo criado pelo Terraform, inclusive as permissões do agente de serviço do Pub/Sub

## Passo a passo
Siga o card COL-014 na Fase 5 do guia do Projeto Colheita (prompts, checkpoints e rotina).

---

# COL-015 CDC com Cloud SQL e Datastream
<!-- fase: 5 | pontos: 0 -->
**Fase 5 · API externa e streaming** · Spike · Opcional · Gera custo

## História de usuário
Como time, queremos entender como replicar um banco transacional para o BigQuery, para decidir se vale usar no futuro.

## Critérios de aceite
- [ ] Plano com custo estimado e checklist de limpeza escritos antes de começar
- [ ] Uma tabela replicada, com inserção, atualização e exclusão observadas no BigQuery
- [ ] Tudo apagado no mesmo dia

## Passo a passo
Siga o card COL-015 na Fase 5 do guia do Projeto Colheita (prompts, checkpoints e rotina).

---

# COL-016 Configurar o Dataform
<!-- fase: 6 | pontos: 3 -->
**Fase 6 · Transformação e modelagem com Dataform** · Chore · **3 pontos**

## História de usuário
Como time, queremos as transformações em um repositório Dataform ligado ao GitHub, para versionar, revisar e executar o SQL como qualquer outro código.

## Critérios de aceite
- [ ] Repositório GitHub colheita-dataform conectado a um repositório Dataform em southamerica-east1
- [ ] Token do GitHub guardado no Secret Manager
- [ ] Execuções rodando com a sa-dataform, com permissões mínimas
- [ ] Fontes da raw declaradas e projeto compilando sem erros

## Passo a passo
Siga o card COL-016 na Fase 6 do guia do Projeto Colheita (prompts, checkpoints e rotina).

---

# COL-017 Camada trusted
<!-- fase: 6 | pontos: 8 -->
**Fase 6 · Transformação e modelagem com Dataform** · História · **8 pontos**

## História de usuário
Como analista, quero tabelas limpas e confiáveis, para não ter que tratar defeitos do dado em cada análise.

## Critérios de aceite
- [ ] trusted.vendas: uma linha por item, só a versão mais recente, tipos corretos, SKU padronizado, data de venda no horário de Brasília
- [ ] trusted.estoque_diario, trusted.lojas, trusted.produtos, trusted.clima_diario e trusted.feriados
- [ ] trusted.eventos_app com o JSON interpretado; mensagens inválidas separadas em outra tabela
- [ ] Testes de unicidade e de não nulos em todas as chaves
- [ ] Tabelas grandes particionadas e incrementais

## Passo a passo
Siga o card COL-017 na Fase 6 do guia do Projeto Colheita (prompts, checkpoints e rotina).

---

# COL-018 Modelo estrela na refined
<!-- fase: 6 | pontos: 8 -->
**Fase 6 · Transformação e modelagem com Dataform** · História · **8 pontos**

## História de usuário
Como analista, quero fatos e dimensões com nomes de negócio, para montar qualquer análise de vendas e estoque com consultas simples.

## Critérios de aceite
- [ ] Granularidade da fato_vendas declarada: um item vendido em um pedido
- [ ] fato_vendas incremental com chave única, atualizando cancelamentos que chegam depois
- [ ] dim_loja, dim_produto e dim_calendario (com feriados)
- [ ] fato_estoque_diario com indicador de ruptura

## Passo a passo
Siga o card COL-018 na Fase 6 do guia do Projeto Colheita (prompts, checkpoints e rotina).

---

# COL-019 Tabelas do painel
<!-- fase: 6 | pontos: 3 -->
**Fase 6 · Transformação e modelagem com Dataform** · História · **3 pontos**

## História de usuário
Como analista, quero tabelas agregadas para o painel, para que ele seja rápido e barato.

## Critérios de aceite
- [ ] refined.vendas_diarias_loja: uma linha por data, loja e categoria, sem cancelados
- [ ] refined.ruptura_diaria: uma linha por data e loja
- [ ] As duas tabelas trazem estado e regiao da loja (usadas no filtro do painel e na política de linha)
- [ ] Totais batem com a fato no mesmo período
- [ ] Configuração de release do Dataform pronta para a orquestração

## Passo a passo
Siga o card COL-019 na Fase 6 do guia do Projeto Colheita (prompts, checkpoints e rotina).

---

# COL-020 Airflow local para desenvolvimento
<!-- fase: 7 | pontos: 3 -->
**Fase 7 · Orquestração com Airflow** · Chore · **3 pontos**

## História de usuário
Como pessoa engenheira de dados, quero rodar o Airflow na minha máquina com a mesma versão do ambiente gerenciado, para desenvolver DAGs sem custo.

## Critérios de aceite
- [ ] Versão do Airflow escolhida a partir das disponíveis no serviço gerenciado
- [ ] Airflow local em Docker, com o provider do Google e acesso à GCP pelas credenciais padrão do gcloud
- [ ] Pasta de DAGs do repositório montada no ambiente local

## Passo a passo
Siga o card COL-020 na Fase 7 do guia do Projeto Colheita (prompts, checkpoints e rotina).

---

# COL-021 DAG diária de ponta a ponta
<!-- fase: 7 | pontos: 8 -->
**Fase 7 · Orquestração com Airflow** · História · **8 pontos**

## História de usuário
Como diretoria, queremos os dados de ontem prontos todo dia às 7h, sem ninguém rodar nada à mão.

## Critérios de aceite
- [ ] Roda todo dia às 4h, horário de Brasília, processando o dia anterior
- [ ] Espera os arquivos de estoque e vendas até as 6h; depois disso, falha e avisa
- [ ] Carrega a raw com os carregadores da Fase 4, executa o job ingestao-externo e dispara a release do Dataform, esperando cada etapa terminar
- [ ] Checagem simples de volume ao final (o COL-023 a substitui pelos testes completos)
- [ ] Em falha, avisa no canal de alertas com DAG, task, data e link do log; em sucesso, manda um resumo
- [ ] catchup desligado, retentativas com espera e reprocessamento seguro de qualquer data

## Passo a passo
Siga o card COL-021 na Fase 7 do guia do Projeto Colheita (prompts, checkpoints e rotina).

---

# COL-022 Publicar no Airflow gerenciado
<!-- fase: 7 | pontos: 5 -->
**Fase 7 · Orquestração com Airflow** · História · **5 pontos** · Gera custo

## História de usuário
Como time, queremos a DAG rodando em um ambiente gerenciado, para não depender da máquina de ninguém.

## Critérios de aceite
- [ ] Ambiente pequeno em southamerica-east1, com a mesma versão do Airflow local e a sa-airflow
- [ ] DAGs publicadas pela pipeline a cada merge, não à mão
- [ ] Pelo menos três execuções, uma falha simulada com reprocessamento e um backfill de 7 dias
- [ ] Ambiente e bucket do ambiente apagados no fim

## Passo a passo
Siga o card COL-022 na Fase 7 do guia do Projeto Colheita (prompts, checkpoints e rotina).

---

# COL-023 Testes de qualidade de dados
<!-- fase: 8 | pontos: 5 -->
**Fase 8 · Qualidade, observabilidade, custos e incidentes** · História · **5 pontos**

## História de usuário
Como analista, quero ser avisada quando o dado estiver errado, e não só quando a pipeline quebrar.

## Critérios de aceite
- [ ] Testes de atualidade, volume (comparado à média dos 7 dias anteriores), unicidade, completude e validade nas tabelas principais
- [ ] Os testes rodam todo dia, dentro da DAG
- [ ] Uma falha de qualidade gera alerta, como uma falha técnica
- [ ] Substitui a checagem simples de volume do COL-021, sem duplicá-la

## Passo a passo
Siga o card COL-023 na Fase 8 do guia do Projeto Colheita (prompts, checkpoints e rotina).

---

# COL-024 Alertas a partir de logs
<!-- fase: 8 | pontos: 3 -->
**Fase 8 · Qualidade, observabilidade, custos e incidentes** · História · **3 pontos**

## História de usuário
Como time, queremos ser avisados quando o job de ingestão registrar um erro, mesmo que ninguém esteja olhando o Airflow.

## Critérios de aceite
- [ ] Filtro de logs que encontra só os erros do job ingestao-externo
- [ ] Política de alerta no Cloud Monitoring com canal de e-mail
- [ ] Alerta testado com um erro provocado

## Passo a passo
Siga o card COL-024 na Fase 8 do guia do Projeto Colheita (prompts, checkpoints e rotina).

---

# COL-025 Controles de custo
<!-- fase: 8 | pontos: 3 -->
**Fase 8 · Qualidade, observabilidade, custos e incidentes** · História · **3 pontos**

## História de usuário
Como time, queremos limites que impeçam que uma consulta acidental consuma os créditos do projeto.

## Critérios de aceite
- [ ] Cotas diárias de consulta do BigQuery por projeto e por usuário
- [ ] Limite de bytes faturados nas execuções do Dataform e da DAG
- [ ] Consulta de investigação de custos salva
- [ ] Expiração automática de partições antigas em dev

## Passo a passo
Siga o card COL-025 na Fase 8 do guia do Projeto Colheita (prompts, checkpoints e rotina).

---

# COL-026 Incidente simulado
<!-- fase: 8 | pontos: 3 -->
**Fase 8 · Qualidade, observabilidade, custos e incidentes** · Spike · **3 pontos**

## História de usuário
Como time, queremos treinar a resposta a um incidente antes que um aconteça de verdade.

## Critérios de aceite
- [ ] Um defeito injetado de propósito que quebra o painel
- [ ] Comunicação de incidente escrita no canal
- [ ] Correção, reprocessamento e validação
- [ ] Postmortem sem culpados com ações preventivas

## Passo a passo
Siga o card COL-026 na Fase 8 do guia do Projeto Colheita (prompts, checkpoints e rotina).

---

# COL-027 Revisão de acessos
<!-- fase: 9 | pontos: 3 -->
**Fase 9 · Segurança, acessos e LGPD** · História · **3 pontos**

## História de usuário
Como time, queremos que cada pessoa e cada service account tenha só o acesso de que precisa, para reduzir o estrago de qualquer erro ou vazamento.

## Critérios de aceite
- [ ] Uma segunda conta Google de teste, no papel de analista, dentro de um grupo
- [ ] Acessos concedidos ao grupo, pelo Terraform, nunca a pessoas
- [ ] Nenhuma service account com papéis básicos (Owner, Editor, Viewer)
- [ ] Teste mostrando que a analista lê a refined, mas não a raw

## Passo a passo
Siga o card COL-027 na Fase 9 do guia do Projeto Colheita (prompts, checkpoints e rotina).

---

# COL-028 Clientes com dados pessoais
<!-- fase: 9 | pontos: 5 -->
**Fase 9 · Segurança, acessos e LGPD** · História · **5 pontos**

## História de usuário
Como time de marketing, queremos analisar o comportamento dos clientes, sem que isso exponha dados pessoais além do necessário.

## Critérios de aceite
- [ ] O gerador passa a criar clientes fictícios com nome, CPF de formato válido, telefone, cidade e data de nascimento, e vendas com id de cliente
- [ ] Campos classificados quanto à LGPD antes de qualquer modelagem
- [ ] trusted.clientes com uma chave pseudonimizada; refined.dim_cliente sem identificadores diretos (faixa etária no lugar da data de nascimento)
- [ ] Schema e carregador de raw_vendas.itens_pedido aceitam a coluna nova de id do cliente, e os dias já carregados são reprocessados

## Passo a passo
Siga o card COL-028 na Fase 9 do guia do Projeto Colheita (prompts, checkpoints e rotina).

---

# COL-029 Acesso do marketing
<!-- fase: 9 | pontos: 5 -->
**Fase 9 · Segurança, acessos e LGPD** · História · **5 pontos**

## História de usuário
Como time de marketing, queremos consultar clientes e vendas com segurança, vendo só o que a nossa finalidade permite.

## Critérios de aceite
- [ ] Policy tag de dado pessoal aplicada às colunas de CPF e telefone na trusted
- [ ] Política de linha: o grupo de teste vê apenas a região Sul em uma tabela de vendas
- [ ] Evidência dos testes registrada no card
- [ ] Consultas da conta de teste encontradas nos logs de auditoria

## Passo a passo
Siga o card COL-029 na Fase 9 do guia do Projeto Colheita (prompts, checkpoints e rotina).

---

# COL-030 Painel de vendas no Looker Studio
<!-- fase: 10 | pontos: 5 -->
**Fase 10 · Painel, entrega e encerramento** · História · **5 pontos**

## História de usuário
Como diretoria, queremos um painel diário de vendas e ruptura, para decidir com um único número.

## Critérios de aceite
- [ ] Fontes de dados ligadas às tabelas agregadas da refined, não à fato
- [ ] Indicadores de faturamento, pedidos e ticket médio, evolução diária, ranking de lojas, faturamento por categoria e ruptura por loja
- [ ] Filtro de período e de região
- [ ] Compartilhado com a conta de teste, respeitando as permissões do BigQuery

## Passo a passo
Siga o card COL-030 na Fase 10 do guia do Projeto Colheita (prompts, checkpoints e rotina).

---

# COL-031 Runbook e documentação
<!-- fase: 10 | pontos: 3 -->
**Fase 10 · Painel, entrega e encerramento** · História · **3 pontos**

## História de usuário
Como time, queremos que qualquer pessoa consiga operar a plataforma sem depender de quem a construiu.

## Critérios de aceite
- [ ] README com visão geral e como rodar localmente
- [ ] Diagrama de arquitetura em docs/
- [ ] Dicionário de dados das tabelas trusted e refined
- [ ] Runbook: o que fazer em cada alerta, como reprocessar e onde ficam acessos e segredos
- [ ] Registro das decisões de arquitetura

## Passo a passo
Siga o card COL-031 na Fase 10 do guia do Projeto Colheita (prompts, checkpoints e rotina).

---

# COL-032 Review, retro e encerramento
<!-- fase: 10 | pontos: 3 -->
**Fase 10 · Painel, entrega e encerramento** · Chore · **3 pontos**

## História de usuário
Como time, queremos fechar o projeto com aprendizado registrado e sem recursos esquecidos gerando custo.

## Critérios de aceite
- [ ] Review final gravada, focada no valor para o negócio
- [ ] Retrospectiva do projeto inteiro
- [ ] Versão do projeto pronta para portfólio, sem segredos
- [ ] Todos os recursos destruídos ou encerrados, e faturamento conferido

## Passo a passo
Siga o card COL-032 na Fase 10 do guia do Projeto Colheita (prompts, checkpoints e rotina).
