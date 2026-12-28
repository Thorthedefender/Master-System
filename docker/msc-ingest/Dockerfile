FROM python:3.12-slim@sha256:c0f2c86bffc717a7b42cb53ff6022ff5f51f25f355ef496fca4b06b316e78fcd

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/opt/msc

WORKDIR /opt/msc/services/ingest

COPY services/ingest/requirements.txt ./requirements.txt
# Reviewed Linux/amd64 wheel hashes; unsupported artifact variants fail closed.
RUN pip install --no-cache-dir --require-hashes --only-binary=:all: -r requirements.txt

COPY services/ingest/msc_ingest_node.py ./msc_ingest_node.py
COPY services/ingest/msc_ingest_auto.py ./msc_ingest_auto.py
COPY services/ingest/msc_ingest_store.py ./msc_ingest_store.py
COPY services/ingest/msc_ingest_queue_metrics.py ./msc_ingest_queue_metrics.py
COPY services/ingest/msc_ingest_backlog_detail.py ./msc_ingest_backlog_detail.py
COPY services/ingest/msc_ingest_backlog_profile.py ./msc_ingest_backlog_profile.py
COPY services/ingest/msc_ingest_classifier.py ./msc_ingest_classifier.py
COPY services/ingest/msc_ingest_threshold_policy.py ./msc_ingest_threshold_policy.py
COPY services/ingest/msc_ingest_route_contract.py ./msc_ingest_route_contract.py
COPY services/ingest/msc_ingest_extraction_coverage.py ./msc_ingest_extraction_coverage.py
COPY services/ingest/msc_ingest_structural_safety.py ./msc_ingest_structural_safety.py
COPY services/ingest/msc_ingest_duplicate_review.py ./msc_ingest_duplicate_review.py
COPY services/ingest/msc_ingest_review_control.py ./msc_ingest_review_control.py
COPY services/ingest/msc_ingest_review_evidence.py ./msc_ingest_review_evidence.py
COPY services/ingest/msc_ingest_block_recovery.py ./msc_ingest_block_recovery.py
COPY services/ingest/msc_ingest_integrity.py ./msc_ingest_integrity.py
COPY services/ingest/msc_ingest_staging.py ./msc_ingest_staging.py
COPY services/ingest/msc_ingest_projection_retry.py ./msc_ingest_projection_retry.py
COPY services/ingest/msc_ingest_delivery_recovery.py ./msc_ingest_delivery_recovery.py
COPY services/ingest/msc_ingest_recovery_control.py ./msc_ingest_recovery_control.py
COPY services/ingest/msc_ingest_handoff_contract.py ./msc_ingest_handoff_contract.py
COPY services/ingest/msc_ingest_source_safety.py ./msc_ingest_source_safety.py
COPY services/ingest/msc_ingest_content_analysis.py ./msc_ingest_content_analysis.py
COPY services/ingest/msc_ingest_package.py ./msc_ingest_package.py
COPY services/ingest/msc_ingest_package_repair.py ./msc_ingest_package_repair.py
COPY services/ingest/msc_ingest_projection_store.py ./msc_ingest_projection_store.py
COPY services/ingest/msc_ingest_review.py ./msc_ingest_review.py
COPY services/ingest/msc_ingest_delivery.py ./msc_ingest_delivery.py
COPY services/ingest/msc_ingest_upload.py ./msc_ingest_upload.py
COPY services/ingest/msc_ingest_people.py ./msc_ingest_people.py
COPY services/ingest/msc_ingest_secrets.py ./msc_ingest_secrets.py
COPY services/ingest/msc_multimodal_metadata.py ./msc_multimodal_metadata.py
COPY services/ingest/msc_source_tier.py ./msc_source_tier.py
COPY services/ingest/msc_dashboard_evidence_guard.py ./msc_dashboard_evidence_guard.py
COPY services/ingest/msc_ingest_api.py ./msc_ingest_api.py
COPY services/migrations/msc_learning_thor_wall.py /opt/msc/services/migrations/msc_learning_thor_wall.py
COPY services/migrations/msc_learning_thor_context.py /opt/msc/services/migrations/msc_learning_thor_context.py

RUN useradd -r -u 10001 -m -d /nonexistent msc \
    && mkdir -p /data /drop \
    && chown -R 10001:10001 /data /drop /opt/msc/services/ingest

USER 10001:10001

EXPOSE 8085

HEALTHCHECK --interval=15s --timeout=3s --start-period=5s --retries=3 \
  CMD python -c "import json,urllib.request; d=json.load(urllib.request.urlopen('http://127.0.0.1:8085/health', timeout=2)); raise SystemExit(0 if d.get('ok') else 1)"

CMD ["python", "/opt/msc/services/ingest/msc_ingest_api.py"]
