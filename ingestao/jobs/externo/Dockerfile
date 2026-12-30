# Imagem do Cloud Run job ingestao-externo (COL-013).
# Construir a partir da RAIZ do repositório, porque o job usa o comum.py:
#   docker build -f ingestao/jobs/externo/Dockerfile .
FROM python:3.12-slim

# Logs saem na hora, sem ficar presos na memória
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1

WORKDIR /app

# Dependências primeiro: se só o código mudar, o Docker reaproveita esta camada
COPY ingestao/jobs/externo/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# Só os arquivos que o job usa (sem testes e sem o resto do repositório)
COPY ingestao/carregadores/__init__.py ingestao/carregadores/comum.py ingestao/carregadores/
COPY ingestao/jobs/externo/__init__.py ingestao/jobs/externo/apis.py ingestao/jobs/externo/main.py ingestao/jobs/externo/

# Roda sem ser administrador (root)
RUN useradd --create-home app
USER app

ENTRYPOINT ["python", "-m", "ingestao.jobs.externo.main"]
