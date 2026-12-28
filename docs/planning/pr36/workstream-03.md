# PR36 workstream 03 — Stopped handoff recovery

50 planned transactions. Each remains open until implementation, executable evidence, and applicable owner/host acceptance are recorded. Historical baseline is not current. See master ledger for gates and dependency rules.

| Transaction | Repair / upgrade | Acceptance evidence |
|---|---|---|
| PR36-101 | Stopped handoff census | counts grouped by lifecycle state and destination |
| PR36-102 | Handoff state machine contract | only declared transitions accepted |
| PR36-103 | Terminal vs recoverable distinction | explicit terminal rejection is never silently reopened |
| PR36-104 | Delivery correlation keys | one logical handoff linked to all attempts |
| PR36-105 | Receipt identity verification | wrong job, artifact or destination receipt rejected |
| PR36-106 | Delivery payload fingerprint | payload mismatch never treated as retry |
| PR36-107 | Destination capability handshake | unsupported owner contract held before sending |
| PR36-108 | Destination authentication check | missing or expired credential yields authorized remediation |
| PR36-109 | Destination authorization scope | receipt cannot grant more permission than request |
| PR36-110 | Handoff queue age metrics | age calculated from first unresolved transition |
| PR36-111 | Persisted outbox lifecycle | enqueue and business transition share atomic commit |
| PR36-112 | Outbox crash recovery | pending event recovered exactly once logically |
| PR36-113 | Worker claim lease | concurrent claims yield single active owner |
| PR36-114 | Lease heartbeat bounds | hung worker expires without endless extension |
| PR36-115 | Fencing token validation | stale worker cannot finalize after lease lost |
| PR36-116 | Delivery timeout classification | ambiguous send retains uncertain state |
| PR36-117 | Remote idempotency support | duplicate idempotency key returns original receipt |
| PR36-118 | Receipt lookup before resend | ambiguous outcome reconciled without blind duplicate send |
| PR36-119 | Delivery retry budget | bounded per handoff across restarts |
| PR36-120 | Per-destination backpressure | capacity limits prevent one endpoint from flooding queue |
| PR36-121 | Queue partition fairness | ready work advances while a destination is paused |
| PR36-122 | Retry scheduling clock tests | due timestamps preserved over clock jumps |
| PR36-123 | Partial batch acknowledgement | only unacknowledged members remain pending |
| PR36-124 | Atomic receipt application | receipt and local state committed together |
| PR36-125 | Receipt signature/transport verification | invalid authenticity evidence fails closed where required |
| PR36-126 | Duplicate receipt suppression | repeated receipt does not mint new delivery |
| PR36-127 | Receipt schema version handling | legacy format decoded or held explicitly |
| PR36-128 | Receipt orphan reconciliation | unknown correlation stays diagnostic, not auto-attached |
| PR36-129 | Out-of-order receipt handling | older receipt cannot regress newer state |
| PR36-130 | Cancellation before delivery | canceled pending item never sent |
| PR36-131 | Cancellation after send | uncertain outcome reconciled rather than falsely canceled |
| PR36-132 | Authorized replay preview | shows logical key, scope and prior attempt state |
| PR36-133 | Replay duplicate protection | prior success prevents another side effect |
| PR36-134 | Handoff reroute authorization | new destination requires explicit valid route |
| PR36-135 | Reroute fencing | old route's late receipt cannot finalize new route |
| PR36-136 | Destination outage isolation | healthy destinations progress under one failing endpoint |
| PR36-137 | Connector credential rotation test | old token rejected and authorized retry succeeds |
| PR36-138 | Dead-letter inspection | reason and recovery eligibility available without raw payload |
| PR36-139 | Operator recovery queue | filters stopped work by reason and current eligibility |
| PR36-140 | Recovery API contract | invalid transitions return conflict and no state change |
| PR36-141 | Handoff UI state clarity | stopped, blocked, pending and delivered visually distinct |
| PR36-142 | Receipt evidence export | redacted identifiers and aggregate outcomes available |
| PR36-143 | Handoff tracing | correlation propagates across authorized service boundaries |
| PR36-144 | Legacy outbox migration | pending and terminal states retained without replay |
| PR36-145 | Reconciliation batch limits | large receipt scan yields resumable cursor |
| PR36-146 | Fault injection around acknowledgement | crash after send and before commit does not duplicate |
| PR36-147 | Restart soak | synthetic interrupted handoffs converge after restart |
| PR36-148 | Handoff latency benchmark | p50/p95 and queue lag measured under load |
| PR36-149 | Completion invariant audit | no delivered state without matching accepted receipt |
| PR36-150 | Stopped handoff acceptance report | stopped count, successful recovery and unresolved policy holds documented |
