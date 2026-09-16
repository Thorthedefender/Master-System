FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 MASTER_HOST=0.0.0.0 MASTER_PORT=8000 MASTER_DATA_DIR=/data MASTER_INGEST_URL=http://msc-ingest-node:8085
WORKDIR /app
COPY . /app
RUN mkdir -p /data
EXPOSE 8000
VOLUME ["/data"]
HEALTHCHECK --interval=30s --timeout=5s --start-period=5s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health',timeout=3).read()"
CMD ["python","server_attention_integrated.py"]
