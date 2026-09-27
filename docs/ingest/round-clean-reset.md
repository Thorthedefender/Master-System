# Round-scoped ingest clean reset

The canonical reset procedure for this round is documented in:

- \`docs/ingest/clean-reset.md\`
- \`deploy/unraid/reset-ingest.sh\`
- \`ops/maintenance/reset_ingest_state.py\`

The older \`deploy/unraid/ingest-reset.sh\` name is retained only as a compatibility alias and invokes \`reset-ingest.sh\`.

## Preview

From \`deploy/unraid\`:

\`\`\`bash
./reset-ingest.sh
\`\`\`

Preview mode is read-only. It inventories ingest-owned state plus ingest-derived Learning, provenance Memory, Human Identity mentions, native projection state, and System Registry state that will be rebuilt.

## Apply

The destructive path requires the literal confirmation phrase:

\`\`\`bash
./reset-ingest.sh --apply --confirm RESET-INGEST
\`\`\`

The canonical wrapper runs the full MSC backup first, stops the ingest-dependent core services, quarantines ingest-owned state and native projection/System Registry state, selectively purges only ingest-derived Learning/Memory/Identity rows, recreates the empty runtime roots, restarts the stack, and runs readiness checks. The watched drop source files are not modified.

## Acceptance

After the clean reset and real Learning Thor ingest, run:

\`\`\`bash
./ingest-acceptance.sh "Learning Thor"
\`\`\`

Native completion is authoritative. The acceptance check requires every artifact in the latest clean project job to have:

- stored native Evidence;
- a registered Learning source;
- active provenance Memory;
- no unresolved routing review/quarantine residue in the final accepted run.

Optional external adapters do **not** gate native completion. If an external handoff claims \`DELIVERED\`, it must be receipt-driven. External delivery can be made a strict requirement only for a test that intentionally configures it.

See \`docs/ingest/clean-reset.md\` for the complete reset and fresh-ingest acceptance contract.
