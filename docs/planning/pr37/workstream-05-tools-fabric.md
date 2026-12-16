# Workstream 5 — Tool execution and cognitive fabric coordination

**PR37-201–PR37-250 · 50 major targets · OPEN**

Original scope trace: Tool/fabric coordination; orchestration; recovery.

Candidate surfaces to inspect: services/fabric/msc_cognitive_fabric.py; msc_attention_fabric.py; msc_skill_fabric.py; msc_technical_event_journal.py; services/connector.

Master AI is the active system-wide intelligence responsible for the entire operational MSC project, not a parallel AI service. Lab AI is the separate sandbox for simulators, experiments and eventual self-building. PR37 includes Master-side Lab discovery, authorized request/response contracts, evidence review and promotion governance only; Lab internal development is out of scope. No unapproved production self-modification, expanded data access, autonomous approval, or weakened PR36 safeguards. Proposed repair targets are not assertions of confirmed defects. Inspect native implementation first; if existing behavior satisfies the criterion, verify and document rather than duplicate it.

| Transaction | Major fix / upgrade | Proposed minimum acceptance criterion | Status |
|---|---|---|---|
| PR37-201 | Canonical tool catalog | Stable tool ID, schema, effect class, owner and revision required. | OPEN |
| PR37-202 | Tool argument schema | Reject unknown keys, invalid type, size or path. | OPEN |
| PR37-203 | Result schema verification | Malformed and oversized output fail; output not instruction. | OPEN |
| PR37-204 | Invocation grant resolver | Exact action, scope, principal and expiry checked. | OPEN |
| PR37-205 | Tool readiness | Configured, available and permitted separately reported. | OPEN |
| PR37-206 | Effect classification | Read/reversible/external/destructive distinct; unknown held. | OPEN |
| PR37-207 | Invocation preview | Exact target and expected effect without side effects. | OPEN |
| PR37-208 | Invocation idempotency | Operation key binds request digest and receipt. | OPEN |
| PR37-209 | Dispatch correlation | Link decision, task, tool, event and destination receipt. | OPEN |
| PR37-210 | Execution timeouts | Bound connect, execute and parse; uncertain send reconciled. | OPEN |
| PR37-211 | Cancellation contract | Report whether operation actually cancellable or already dispatched. | OPEN |
| PR37-212 | Concurrency limits | Per-tool and per-scope caps; bounded queue. | OPEN |
| PR37-213 | Circuit breaker | Open at threshold; bounded permission-checked probe. | OPEN |
| PR37-214 | Tool retry policy | Only transient typed errors; no blind duplicate external action. | OPEN |
| PR37-215 | Credential isolation | Server-side secret refs never returned in prompt or log. | OPEN |
| PR37-216 | Egress allowlist | Reject unapproved target and redirect. | OPEN |
| PR37-217 | External response trust boundary | Output cannot alter authorization or policy. | OPEN |
| PR37-218 | Tool chaining schemas | Validate each output/input conversion and next grant. | OPEN |
| PR37-219 | Chain budget | Bound nested calls and cumulative effects. | OPEN |
| PR37-220 | Dry-run parity | Preview uses same preconditions; stale preview denied. | OPEN |
| PR37-221 | Tool version migration | Test supported compatibility and explicit incompatible rejection. | OPEN |
| PR37-222 | Adapter contract suite | Success, malformed, timeout, partial and typed errors tested. | OPEN |
| PR37-223 | Tool dashboard | Readiness, last success and blocker without secrets. | OPEN |
| PR37-224 | Fabric envelope | Event ID, schema, origin, scope, correlation and digest required. | OPEN |
| PR37-225 | Event type registry | Unknown type/version rejected before consumption. | OPEN |
| PR37-226 | Fabric routing ownership | Only authorized destinations; no protected global broadcast. | OPEN |
| PR37-227 | Causality graph | Reject cycles and unauthorized cross-scope links. | OPEN |
| PR37-228 | Event deduplication | Replay one event/occurrence; altered payload conflicts. | OPEN |
| PR37-229 | Atomic state/outbox | Crash cannot lose committed notification intent. | OPEN |
| PR37-230 | Consumer checkpoints | Ack cursor and effect receipt durable before advance. | OPEN |
| PR37-231 | Fabric backpressure | Bound pending events and admission. | OPEN |
| PR37-232 | Priority lanes | Reserve health/recovery capacity without starving normal work. | OPEN |
| PR37-233 | Dead-letter isolation | Malformed event held; other consumers proceed. | OPEN |
| PR37-234 | Scoped event replay | Exact cursor/effect preview and grant; history retained. | OPEN |
| PR37-235 | Event schema evolution | Old reader adapters tested; history not silently reinterpreted. | OPEN |
| PR37-236 | Retention policy | Eligible payload removal preserves authorized provenance and replay fence. | OPEN |
| PR37-237 | Repetitive event aggregation | Deduplicate noncritical metrics, preserve distinct transitions/failures. | OPEN |
| PR37-238 | Fabric cycle detection | Bound recursive fan-out and report causal loop. | OPEN |
| PR37-239 | Attention scheduling | Relevant permitted current signals prioritized within budget. | OPEN |
| PR37-240 | Conflict arbitration | Competing claims/resources explicit; policy governs resolution. | OPEN |
| PR37-241 | Homeostasis coordination | Resource pressure triggers bounded throttling, not unauthorized cleanup. | OPEN |
| PR37-242 | Skill capability binding | Exact registered capability/version; no arbitrary execution. | OPEN |
| PR37-243 | Curiosity-attention separation | Exploration cannot override required work or access. | OPEN |
| PR37-244 | Cross-fabric context | Same scope, correlation and revision across fabrics. | OPEN |
| PR37-245 | Native adapter inventory | Identify real active path and standalone PR36 harnesses. | OPEN |
| PR37-246 | Event-task reconciliation | Detect missing tasks or orphan lineage; report before repair. | OPEN |
| PR37-247 | End-to-end tool trace | Synthetic decision through invocation/event/effect has complete receipts. | OPEN |
| PR37-248 | Event ordering resilience | Out-of-order and duplicate events cannot reverse committed state. | OPEN |
| PR37-249 | Fabric throughput benchmark | Measure event rate, duplicates, age and tail latency. | OPEN |
| PR37-250 | Tool/fabric acceptance | Contract drift, forbidden chain, duplicate send and outage fault tests. | OPEN |

## Evidence

Record inspected baseline, observed defect or upgrade rationale, changed paths or verified no-change finding, commit, test and measured result, dependencies and limitations per transaction. No live effect without authorization. See [master ledger](README.md).
