# Backend Python de l'assistant (FastAPI, servi par uvicorn)
FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
# Base SQLite (devoirs, liste a regarder, briefs) dans un volume, en LECTURE-ECRITURE :
#   docker run -v /var/lib/assistant-foyer:/data ...
ENV DATABASE_URL=sqlite:////data/assistant.db
RUN mkdir -p /data && useradd --system --uid 10001 assistant && chown assistant /data
USER assistant
EXPOSE 8088
CMD ["uvicorn", "app.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8088"]
