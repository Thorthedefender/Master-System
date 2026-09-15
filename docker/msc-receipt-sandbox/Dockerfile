FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /opt/msc/services/sandbox
COPY services/sandbox/msc_receipt_sandbox.py ./msc_receipt_sandbox.py

RUN useradd -r -u 10002 -m -d /nonexistent msc-sandbox \
    && mkdir -p /data \
    && chown -R 10002:10002 /data /opt/msc/services/sandbox

USER 10002:10002
EXPOSE 8090

HEALTHCHECK --interval=15s --timeout=3s --start-period=5s --retries=3 \
  CMD python -c "import json,urllib.request; d=json.load(urllib.request.urlopen('http://127.0.0.1:8090/health', timeout=2)); raise SystemExit(0 if d.get('ok') else 1)"

CMD ["python", "/opt/msc/services/sandbox/msc_receipt_sandbox.py"]
