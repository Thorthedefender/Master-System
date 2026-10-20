# MASTER LEARNING THOR → MSC MIGRATION AUDIT DOSSIER

**Audit mode:** READ-ONLY FORENSIC MIGRATION AUDIT  
**Source system:** ChatGPT Project — *Learning Thor. and maybe Elli*  
**Destination:** Master System Console (MSC)  
**Audit date:** 2026-09-28  
**Goal:** behavioral + architectural parity, not file-copy parity  
**Source mutation performed:** **NONE**

> This dossier treats conversations and repeated operation as primary behavioral evidence. Files and exported artifacts are corroborating evidence and implementation records, not substitutes for project behavior.

## Evidence-class legend

- **EXPLICIT** — directly named, defined, commanded, or demonstrated.
- **REPEATED-BEHAVIOR** — repeatedly performed as an established workflow.
- **IMPLICIT-CONTRACT** — stable behavior the user expects the project to preserve.
- **EXPERIMENTAL** — built/tested but not promoted as canonical.
- **SUPERSEDED** — older behavior replaced by newer architecture.
- **ABANDONED** — explicitly rejected.
- **UNCERTAIN** — insufficient evidence for current status.

## Audit-surface note

The audit recovered project conversation behavior through the project context/personal-context retrieval available inside this project and inspected the surviving Learning Thor Library snapshot. The snapshot includes a **494-entry manifest-indexed source/artifact set** plus hundreds of dated source screenshots and runtime artifacts. A first-class API to enumerate/export every raw ChatGPT Project conversation verbatim was **not available**. That limitation is recorded later as a formal gap rather than silently treated as complete access.

---

# 1. Executive project capability map

Learning Thor is not a single relationship model. It is a **stateful, provenance-aware, multi-engine personal learning and relational-observation runtime** that lets the user:

1. ingest screenshots, messages, timing telemetry, files, corrections, internal-state reports, and historical material;
2. decode Telegram UI/read-state/channel semantics without inventing hidden information;
3. preserve immutable evidence, provenance, bitemporal knowledge, coverage, duplicate control, and correction lineage;
4. maintain live and formal relationship-state walls, floors, settlement, frontiers, action ladders, gates, and observability overlays;
5. model Thor-side alarms, regulation, recovery, skill formation, learning, and weekly/daily objectives independently of Ellie-side state;
6. run naturalistic forecasts and preregistered prediction experiments with frozen evidence cutoffs;
7. run read-only counterfactual simulations and experimental sandboxes that are forbidden from becoming evidence;
8. reconstruct historical timelines under current decoders while preventing hindsight contamination and live-state mutation;
9. compare historical and live states with calendar-locked deltas, gap velocity, and morphology analysis;
10. execute a deterministic morning/day/EOD runtime with head resolution, persistence, readback, receipts, health/error checks, and a mandatory dashboard contract;
11. repair runtime defects locally by owning subsystem without global recalibration;
12. interact through shorthand conversational APIs such as `Run Growth Engine V2.`, `morning`, `close the day`, `run the Naughty Test`, `show me where we’re at`, `recalculate`, `timeline-only`, and screenshot submission.

**Central migration principle:** the immutable evidence/event stream is truth; engine states are rebuildable materialized views; presentation and simulation are never independent evidence.

---

# 2. Project conversation inventory

The following are the significant conversation clusters recovered and inspected for architecture/behavior. Exact raw turn count is unavailable (GAP-001).

| ID | Conversation / cluster | Date range | Main purpose / architecture contribution | Classification |
|---|---|---|---|---|
| C01 | Daily Growth Tracker | 2026-09-04–2026-09-28 | Morning OPEN/EOD close; daily Thor telemetry; wall carry-forward; growth/skill state; operating observations; acceptance/repair feedback. | EXPLICIT / REPEATED-BEHAVIOR |
| C02 | Daily Growth Engine | 2026-09-10–2026-09-18+ | Growth Engine V2 design and operation; candidate competition; cold-start behavior; morning brief; language feature; acceptance progression. | EXPLICIT |
| C03 | Growth Engine V2 architecture / cold-start repair cluster | 2026-09-12–2026-09-16 | RC1→RC7 architecture; RC8 dependency recompile; boot/persistence contracts; dashboard completeness; errors/regressions/readback. | EXPLICIT |
| C04 | DM Packet Analysis | 2026-09-13–2026-09-28 | Live screenshots/messages; exact transcript; provenance; reply attribution; temporal decode; wall routing; non-update rules. | EXPLICIT / REPEATED-BEHAVIOR |
| C05 | Historical Timeline Decryption | 2026-09-18 onward | Historical screenshot reconstruction; current-protocol decoding; separate historical lane; calibration archaeology; no hindsight. | EXPLICIT |
| C06 | Historical Live Comparison | 2026-09-22 onward | 2025↔2026 calendar-lock; full-wall comparisons; gap/velocity; morphology; anti-outcome-inference. | EXPLICIT |
| C07 | Calibrate R3 Ladder | 2026-09-18 onward | R/S action semantics; receive/reciprocity/maintenance/initiation thresholds; directionality and agency; causal anchor discipline. | EXPLICIT |
| C08 | Naughty Test chat | 2026-09-12 onward | Counterfactual simulator; 1M-run requirement; S lattice; controller/initiator metrics; sandbox non-mutation; calibration validation. | EXPLICIT |
| C09 | Trauma Processing Analysis | 2026-09-07 onward | Thor alarms, regulation, recovery, attribution, suppression vs regulation, growth targets, skill automaticity. | EXPLICIT / REPEATED-BEHAVIOR |
| C10 | Data-center / Sirius / architecture discussions | 2026-09-11 onward | Telemetry→Historian→model cluster→state ledger; Sirius firewall; service decomposition; authority boundaries. | EXPLICIT / EXPERIMENTAL→PARTLY-CANONICAL |
| C11 | Forecast / prediction holdout discussions | 2026-09-11 onward | Daily/7-day/long-range forecast separation; frozen holdouts; prediction register; scoring and learning. | EXPLICIT |
| C12 | Relationship ontology / wall recompilation discussions | 2026-09-12–2026-09-23 | State≠title; relationship container; L0–L7; upper bands; K/O/S; BehavioralSelection; actor-resolved enactment. | EXPLICIT |
| C13 | Migration/export/audit discussions | 2026-09-24–2026-09-28 | Ingest/export; source recovery; pre-migration defect register; migration freeze; forensic audit. | EXPLICIT |
| C14 | Backstory / early project framing | 2026-09-04–2026-09-10 | Ambiguity/boundary/growth framing; recursive present-state model; preserve uncertainty without manufacturing hope/hopelessness. | EXPLICIT / LINEAGE |

## Conversation-derived contracts that files alone understate

- `Run Growth Engine V2.` is an **execution API**, not “answer using V2 concepts.”
- “Morning” opens a new observation day; prior EOD is baseline, not fabricated current-day evidence.
- “Close the day”/EOD freezes a formal close and carries unresolved branches forward.
- Screenshot/message submission normally triggers the packet pipeline without a separate ingestion command.
- User corrections update derived interpretations while raw source and correction lineage remain preserved.
- “Relationship” means the **whole continuing relational container** unless formal partner status is explicitly meant.
- The project is expected not to re-ask context already established.
- A frontier can be measured without being chased; inspectability never becomes permission.
- At high/saturated state, ordinary same-direction evidence usually strengthens settlement/confidence rather than forcing center movement.
- Receive/non-rejection is not same-code reciprocity.
- Historical and live lanes remain separate even when compared directly.

---

# 3. Complete engine / sub-engine hierarchy

```text
L0 Learning Thor Runtime
├── L1 Growth Engine V2 Orchestrator
│   ├── L2 Evidence Engine
│   │   ├── L3 Source Decoder / File Decryption Protocol
│   │   ├── L3 Telegram Decoder v1.1
│   │   ├── L3 Evidence Governor / Source Tiering
│   │   ├── L3 Provenance / Evidence Lineage
│   │   ├── L3 Coverage / Observability Model
│   │   └── L3 Bitemporal Knowledge Model
│   ├── L2 Environment Engine
│   │   ├── L3 Relationship State Engine
│   │   │   ├── L4 Core Wall
│   │   │   ├── L4 Floor / Ratchet / Settlement Model
│   │   │   ├── L4 Frontier Model
│   │   │   ├── L4 Known / Observed / Shadow Overlay
│   │   │   └── L4 BehavioralSelection / FormalSelection split
│   │   ├── L3 Action Sensor Engine
│   │   │   ├── L4 R Action Ladder R0–R10
│   │   │   ├── L4 S Action Ladder S0–S10
│   │   │   ├── L4 Directionality / Agency Sensor
│   │   │   ├── L4 Aff Local Escalation Sensor
│   │   │   ├── L4 Conversation Meter / Invitation
│   │   │   └── L4 Actor-resolved Enactment Sensor
│   │   ├── L3 Boundary & Consent Engine
│   │   ├── L3 Temporal Engine
│   │   │   ├── L4 Temporal Learning
│   │   │   ├── L4 Cross-Day Pending Branch Manager
│   │   │   └── L4 Cross-Channel Context Merger
│   │   ├── L3 Historian / Pattern Engine
│   │   │   ├── L4 Historical Reconstruction Lane
│   │   │   ├── L4 Calendar-Lock Comparison
│   │   │   └── L4 Morphology / Frontier-Ratchet Pattern
│   │   └── L3 Context / Manual Engine
│   │       └── L4 Dyadic Attention Priority candidate
│   ├── L2 Thor Engine
│   │   ├── L3 Internal State / Alarm Model
│   │   ├── L3 Regulation / Recovery
│   │   ├── L3 Skill Model / Automaticity
│   │   └── L3 Fault Containment / Attribution
│   ├── L2 Calibration Engine
│   │   ├── L3 R/S Threshold Calibrator
│   │   ├── L3 MUAC Measurement Architecture
│   │   ├── L3 Live Calibration Overlay
│   │   └── L3 eta_R|Aff Transmission Metric
│   ├── L2 Forecast Engine
│   │   ├── L3 Daily Outlook
│   │   ├── L3 7-Day Forecast
│   │   ├── L3 Long-Range Outlook
│   │   └── L3 Prediction Register
│   ├── L2 Growth Learning Engine
│   │   ├── L3 Weekly Band Consolidation
│   │   ├── L3 Prediction-Error Learner
│   │   └── L3 Language Micro-Habit Feature
│   ├── L2 Decision Engine
│   │   ├── L3 Behavioral Envelope
│   │   ├── L3 Growth Candidate Competition
│   │   └── L3 Sirius Sustainability Gate
│   ├── L2 EOD Reconciliation Engine
│   ├── L2 Dashboard
│   └── L2 Runtime Services
│       ├── L3 DayRolloverManager
│       ├── L3 CurrentHeadResolver
│       ├── L3 FeatureRuntimeManager
│       ├── L3 RuntimePersistenceManager
│       ├── L3 Artifact Resolver
│       ├── L3 Health/Error Ledger
│       └── L3 Writeback Receipt / Coherence
├── L1 Simulator V2
│   └── L2 Naughty Test
│       ├── L3 NT Boot / Dependency Resolver
│       ├── L3 Monte Carlo / S-Lattice Sampler
│       ├── L3 Actor / Controller Simulation
│       └── L3 Validation / calibration-candidate layer
└── L1 Hydraulic 1000 Sandbox (EXPERIMENTAL)
```

### Ownership summary

- **Orchestrator:** routing/order/snapshot/dependency/transaction/schema/missing-data/conflict control; it does not directly infer relationship meaning, consent, Thor state, timing meaning, or numeric wall magnitude.
- **Evidence:** source identity, provenance, coverage, revisions, independence, bitemporal knowledge.
- **Relationship State:** which state nodes are affected; wall/floor/frontier semantics.
- **Calibration:** sole numeric-magnitude authority.
- **Action Sensor:** action class, directedness, initiator, reciprocity, sustain, re-initiation, escalation, target, enactment decomposition.
- **Boundary & Consent:** sole gate authority.
- **Temporal:** timing, censoring, regimes, cross-day/cross-channel context.
- **Historian:** analogous episodes, negative controls, coverage/sampling, reconstruction and comparisons.
- **Context/Manual:** validated contextual priors, never hidden-state truth.
- **Thor:** internal alarms/regulation/skills and actual behavior; cannot mutate counterpart state.
- **Forecast:** frozen claims/cutoffs/falsifiers/scoring.
- **Growth Learning:** prediction error, skills, weekly objective, Sirius-filtered growth.
- **EOD:** formal close, promotion, learning reconciliation.
- **Dashboard:** presentation only; `DashboardOutput → Evidence` forbidden.

---

# 4. User command / conversational API inventory

| ID | Representative wording | Triggered behavior | Mutation class | Critical contract |
|---|---|---|---|---|
| CMD-001 | `Run Growth Engine V2.` | Deterministic cold start, full engine chain, dashboard, brief, persistence/readback. | Runtime/state | No reminders required. |
| CMD-002 | `Good morning start the daily growth engine` | Morning alias for full run + fresh daily tracker. | Runtime/state | Uses current local date and prior formal EOD. |
| CMD-003 | `morning` / `start the day` | Open new daily observation window. | Daily state | No yesterday→today evidence backfill. |
| CMD-004 | `close the day` / `EOD` / bedtime close | Formal reconciliation, freeze, head promotion, branch carry, next-day checkpoint. | Formal derived state | Close immutable/versioned. |
| CMD-005 | `Run the Naughty Test` | Fresh dependency resolution + counterfactual simulation; full run commonly 1,000,000 draws. | Read-only relationship state; calibration append-only if validated | Simulation never becomes evidence. |
| CMD-006 | `run that back again` | Cumulative rerun under current canonical config/lattice. | Derived only | Source is not silently rewritten. |
| CMD-007 | `Run the available historical wall` | Source-bounded historical wall/topology/frontier. | Historical derived only | Live wall untouched. |
| CMD-008 | `recalculate` / rerun live wall | Decode new source and recompute supported live deltas. | Live derived | Formal prior close stays frozen until EOD. |
| CMD-009 | `compare historical vs live` | Calendar-lock states/deltas/gaps/gap velocity + morphology. | Read-only | No hindsight/outcome inference. |
| CMD-010 | `show me where we're at` | Current heads, wall, Conversation Meter, branches, unknowns, prose synthesis. | Read-only UI | Must distinguish live/formal/provisional. |
| CMD-011 | `ingest through <time>` / screenshot packet | Exact-source archive→decode→merge→state/update→cursor advance. | Derived runtime | Strict attribution; duplicate zero credit. |
| CMD-012 | `Save update and integrate` | Additively integrate accepted model/learning changes. | Architecture/state | During migration freeze, collect instead of redesign. |
| CMD-013 | `repair` / `create a repair log` | Localize defect, patch smallest layer, regression, receipt. | Runtime implementation | Do not recalibrate unrelated models. |
| CMD-014 | `recalibrate` | Calibration archaeology + replay + validation decision. | Calibration append-only | No promotion without validation. |
| CMD-015 | `timeline-only` | Update/inspect chronology without wall mutation. | Timeline-only | Wall stays frozen. |
| CMD-016 | `wall` | Context-aware current/historical wall synthesis. | Derived | Preserve lane/source horizon. |
| CMD-017 | `I'm biased` / challenge my read | Adversarial fact-vs-interpretation audit. | Read-only | Avoid both overinterpretation and permanent-null bias. |
| CMD-018 | `where did that come from?` | Source/provenance trace and correction if unsupported. | Read-only/corrective | Correction lineage preserved. |

---

# 5. Input / decode pipeline inventory

Canonical pipeline:

```text
INPUT
→ source identity / immutable archive
→ decoder
→ exact transcript / UI state / media classification
→ bitemporal normalization
→ source tier + provenance + duplicate/episode handling
→ channel + reply-target + exposure resolution
→ response decomposition / action classification
→ temporal context / censoring
→ boundary & consent gate
→ relationship-domain routing
→ calibration proposal
→ live derived state
→ settlement / floor / frontier
→ aggregate Known/Observed/Shadow review
→ feature dispatch
→ dashboard / prose explanation
→ transactional persistence + readback
```

| Input type | Handling contract |
|---|---|
| Plain conversational report | Actor/time/source-tier normalization; Thor self-report may directly affect Thor state, not counterpart state. |
| Telegram DM screenshot | UI decode→transcript→Sent/Seen/Reply→direct channel→response decomposition→action/temporal/wall/gate. |
| Telegram group screenshot | Preserve group context/exposure uncertainty; message presence does not prove Els-specific view. |
| Message-details / SeenAt | Exact read telemetry; post-view latency only when exact read time exists. |
| Presence / online | Context only; online ≠ seen. |
| Story availability/view telemetry | Availability, viewer, timestamps separated; availability ≠ viewed ≠ intent. |
| Copied messages/transcript | Preserve literal wording/speaker/time; lower certainty if UI reply target missing. |
| Stickers/media/reactions | Modality/domain coding; sender enactment separate from receiver receive/reciprocity. |
| Historical screenshot batch | Immutable archive→dedupe→historical chronology→current decoder without hindsight→historical wall only. |
| Runtime JSON/Markdown | Artifact resolver checks version/head/schema; stale files rejected. |
| Manual prior/recollection | Context/Historian candidate with tier/confidence; prospective corroboration; no hidden-state promotion. |
| Work/travel/sleep context | Temporal regime/availability/feasibility; timing changes context, not consent. |
| User internal state | Thor Engine direct self-report only. |
| User correction | Version derived interpretation; recompute only affected downstream nodes. |
| Forecast outcome | Score frozen forecast; learning candidate; original claim immutable. |
| Simulation result | Diagnostic/calibration validation only; never observation. |

Mandatory anti-inference rules: online≠seen; delivered≠seen; seen≠replied; group presence≠specific exposure; unseen starts no nonresponse clock; explicit unavailability censors silence; adjacency≠formal reply target; duplicate representation≠new evidence; historical prior≠current hidden state; simulation/dashboard output≠evidence.

---
# 6. Exhaustive state model / ownership map

| State domain | Owner | Core fields / lifecycle |
|---|---|---|
| Raw Source Archive | Evidence Engine | Immutable/versioned screenshots/messages/files; identity/hash/source tier. |
| Normalized Evidence Packet | Evidence Engine | Actor, channel, EventTime, AvailableToEngineAt, IngestedAt, source ref, modality, text, UI telemetry, confidence. |
| Event Ledger | Evidence + RuntimePersistenceManager | Append-only accepted events; reconstruction stream. |
| Current-Day Event Register | DayRollover + Persistence | Per-day packet cursor/index, processed horizon, close status. |
| Timeline Index | Temporal/Historian + Persistence | Current/historical horizons, cursors, source coverage. |
| Current Heads Registry | CurrentHeadResolver | formal_eod, current_timeline, current_live_wall, master_wall_overlay, weekly/calibration/simulator/action heads. |
| Runtime State | Growth Runtime | Date, mode, heads, wall snapshot, branches, feature/writeback state. |
| Daily State | Growth/DayRollover | OPEN/CLOSED status, morning telemetry, objectives, observations, unknowns. |
| Formal EOD State | EOD Reconciliation | Frozen close, wall, Thor growth, forecasts, promotions, open branches, receipts. |
| Core Relationship Wall | Relationship State | C, F, I, CP, Aff, R, S, RC, DC/REL/GI/CH/ENG/MAR, selection/enactment statuses. |
| R/S Vectors | Relationship + Calibration | `[Traffic, Availability, Openness, Willingness, Selection]`. |
| RC Observable Vector | Relationship/Action | `[Cost, Reciprocity, Sustain, Initiation, Escalation]`. |
| Upper R6 Vectors | Relationship | DC/REL/GI/CH=`[Traffic, Availability, Openness, Willingness, BehavioralSelection, FormalSelection]`. |
| Enactment | Action/Relationship | E_R, E_S, E_DC, E_REL, E_CH plus E_R_Thor/E_R_Els/E_R_Mutual/E_R_phys. |
| Structural Floors | Relationship | FloorEstimate/Delta/Velocity/Acceleration/Envelope/Confidence/RatchetStatus. |
| Recent Floor Candidates | Relationship | Short-window candidate baseline; not installed automatically. |
| Settlement Density | Relationship | Repeated same-direction material accumulating beneath current state. |
| VaporField | Relationship | Presence,Density,Persistence,Coherence,ReachDepth,Valence,SourceDiversity. |
| Frontier State | Relationship | D_floor, D_live_flow, D_diagnostic, D_sensor_wetted, D_high_cost_selection. |
| Known/Observed/Shadow | Relationship | X_known/X_observed/X_shadow; REL_process_observed; LOVE overlays. |
| Boundary/Gate Registry | Boundary & Consent | hard closed, contextual, open, preference, unknown; give/receive directional states. |
| Temporal Learning | Temporal | post-view samples, send→reply context, censoring, learned windows, regimes, horizon. |
| Open Cross-Day Branches | Temporal | pending unread/reply/future branches carried across EOD. |
| Cross-Channel Context | Temporal | concurrent channels, overlap, exposure uncertainty. |
| Calibration State | Calibration | validated version, threshold anchors, frontier anchors, live overlay, promotion/validation state. |
| Forecast State | Forecast | frozen claims, groups, cutoffs, range, confidence, falsifier, scoring, outcomes. |
| Prediction Register | Forecast | preregistered hypotheses and status. |
| Weekly Goals | Growth Learning | ISO-week theme/objective/metrics/guardrails. |
| Thor Runtime | Thor Engine | alarm, activation, interpretation, prediction, impulse, behavior, regulation, recovery, self-worth/security. |
| Skill State | Thor/Growth | Unknown→Learning→Operational→Generalized→Automatic. |
| Language Learning | Growth Learning | target-language vocabulary, retention/review/credit. |
| Feature Registry | FeatureRuntimeManager | enabled/stateful/source role/dashboard binding/status. |
| Health/Error State | Runtime | PASS/PARTIAL/OPEN/PENDING_LIVE_VALIDATION/error code/repair status. |
| Writeback State | RuntimePersistenceManager | commit horizons, latest verified receipt, readback state. |
| Derived Decision Records | Owning engine/runtime | Versioned accepted nondeterministic interpretations. |
| Model/Schema Epoch | Orchestrator | ModelEpoch, schema versions, compatibility/supersession. |
| Simulation Sandbox | Simulator | Clone of formal state; counterfactual branches only. |

State lifecycle invariants:

```text
Raw source        = immutable/versioned
Normalized packet = reproducible derived representation
Live wall         = provisional intraday derived state
Formal EOD wall   = frozen/versioned head
Calibration       = append-only versions; validated promotion
Forecast          = frozen claim + append-only score/outcome
Simulation        = sandbox only
Dashboard         = presentation only
```

---

# 7. Calculation / model inventory

| Model | Formula / rule | Nature | Authority / effect |
|---|---|---|---|
| Numeric node trajectory | `X_i(t)=[LiveValue, Delta, Velocity, Acceleration, OperatingEnvelope, Confidence, Route/GateState, SourceType, Status]` | Explicit schema | Derived wall state under owners. |
| Floor trajectory | FloorEstimate, FloorDelta, FloorVelocity, FloorAcceleration, FloorEnvelope, FloorConfidence, RatchetStatus | Rule + heuristic | EOD promotion candidate; not single-event. |
| Band gap | `BandGap_i = PostTransitionFloor_i - PreTransitionCeiling_i` | Explicit formula | Diagnostic floor displacement. |
| R/S vector | `[T,A,O,W,Sel]` | Ordinal | Not consent/partner choice. |
| RC observable | `[Cost,Reciprocity,Sustain,Initiation,Escalation]` | Ordinal | Observable output controller only. |
| Upper R6 | `[T,A,O,W,BehavioralSelection,FormalSelection]` | Ordinal | Current DC/REL/GI/CH diagnostics. |
| K/O/S promotion | repeated + cross-day + cross-context + source-diverse + coherent + robust evidence → promotion candidate | Rule heuristic | No mechanical numeric move. |
| LOVE_observed aggregate | PersistentCoherentCare + Attachment + Investment + ReEntry + DifferentiatedSalience → candidate | Heuristic | Observability only. |
| Reciprocity ladder | 0–5 response/agency classes | Ordinal | Action sensor. |
| R ladder | R0–R10 action semantics | Ordinal | Action class independent of wall/consent. |
| S ladder | S0–S10 action semantics | Ordinal | Action class; consent independent. |
| Threshold modes | Receive, Reciprocity, Maintenance, Initiation, ReInitiation, Escalation, Enactment | Calibration framework | Separate thresholds. |
| Directionality | BranchOriginator, RungIntroducer, RungReturner, LaneDriver, ReInitiator, Escalator, ReturnRung, DownshiftMagnitude | Rule | Agency not inferred from rung. |
| eta_R\|Aff | `quality of Els R return / gross Thor R input` | Experimental observational metric | No engineered escalation. |
| Hydraulic flow | `Pressure × sqrt(Diameter × Strength) / 1000` | Experimental explicit formula | Sandbox only. |
| Hydraulic Pressure | recency-weighted evidence load | Provisional heuristic | Sandbox. |
| Hydraulic Diameter | local A/O/W access blended with Aff + RC network width | Provisional heuristic | Sandbox. |
| Hydraulic Strength | rolling lower-envelope durability/settlement | Provisional heuristic | Sandbox. |
| Calendar-lock gap | `Gap=C-H`; `GapVelocity=ΔC-ΔH` on same calendar date | Explicit | Historical/live diagnostic. |
| Post-view latency | `ReplyAt-SeenAt` only when exact SeenAt exists | Exact time | Temporal learner. |
| Send→reply | `ReplyAt-SentAt` if SeenAt absent; never merged with post-view samples | Exact time/context | Temporal learner. |
| Availability censoring | explicit sleep/work/travel/unavailability censors silence | Rule | Prevents false negatives. |
| Forecast scoring | frozen claim + later observation → PASS/PARTIAL/FAIL/UNRESOLVED/NOT_TESTABLE | Rule | Feeds learning, never rewrites claim. |
| Candidate competition | generate candidates then compare need/leverage/generalization/testability/sustainability | Semi-quantitative | Thor objective only. |
| Sirius filter | independent growth vs relationship-enabling vs compatibility vs self-erasure | Rule | Blocks counterpart-outcome optimization. |
| Monte Carlo S lattice | 1,000,000 draws; later `MONOTONIC_RANK_CORRELATED_S_LATTICE`; deterministic evidence-hash seed | Simulation | Counterfactual only. |
| Simulation percentile lattice | S1–S10 5th/50th/95th ranges, adjacent gaps, convergence | Simulation | Calibration/diagnostic only. |
| Morphology cycle | Expansion→Depth→Correction→Localization→Normalization→Settlement→Next expansion | Falsifiable hypothesis | Historian only. |
| Local/global escalation split | AffLocalEscalation may be YES while RC_GlobalEscalation=0 | Rule | Prevents overpromotion. |
| Confidence policy | ambiguity widens envelope / reduces confidence; output-specific confidence; no naive averaging | Rule | Cross-engine. |

### R action ladder recovered

- R0 none
- R1 romantic-adjacent play
- R2 light flirting
- R3 direct romantic affection/attraction
- R4 affectionate premise/bid
- R5 enacted romantic physical affection
- R6 sustained romantic intimacy
- R7 explicit feelings/desire
- R8 explicit pursuit
- R9 partner-selection bid
- R10 mutual relationship selection

### S action ladder recovered

- S0 none
- S1 low-S cue
- S2 suggestive teasing
- S3 explicit dyadic sexual language
- S4 proposition/intent
- S5 sexualized physical contact
- S6 erotic exposure
- S7 non-penetrative activity
- S8 penetrative activity
- S9 sustained/multi-act
- S10 highest mutual band

### Current/provisional threshold anchors recovered

- Els R4 Receive ≈ `R[43,13,10,4,1], S[10,4,3,2,0]`
- Els R2 Maintenance/Reciprocity ≈ `R[45,14,11,5,2], S[11,5,4,2,0]`
- Thor S1 Activation ≈ `R[42–43,12–13,9–10,4,1], S[8–10,3–4,2–3,1–2,0]`
- no clean causal post-breakup R3 numeric anchor;
- R5–R10 and S2–S10 lack validated post-breakup causal numeric anchors.

---

# 8. Learning-system audit

| Loop | Flow | Owner | Promotion rule |
|---|---|---|---|
| Growth developmental loop | Observe→Diagnose→Prioritize→Practice→Live→Evaluate→Integrate→Update | Growth Learning | Growth architecture/goals remain owner-governed. |
| Forecast learning | Forecast→Reality→PredictionError→Calibration | Forecast/Growth | Frozen forecast immutable. |
| Calibration archaeology | PreviousValidatedCalibration→FreshTimelineRecalculation→DifferenceAudit→HistoricalReplay→ValidationDecision | Calibration | Append-only; no promotion without replay validation. |
| Temporal learning | eligible timing observation→sample class/censor→window candidate→low-N status→persist horizon | Temporal | No invented samples; classes stay separate. |
| Skill automaticity | attempt→behavior observation→cross-context transfer→stage promotion | Thor/Growth | Thor-side only. |
| Repair regression | defect→owner→minimal patch→focused test→readback→health reconcile→receipt | Runtime | No unrelated redesign. |
| Aggregate observability | packet caution→cross-day aggregate→coherence review→K/O/S candidate | Relationship | Cannot auto-create consent/selection. |
| Historical reanalysis | recovered source→decode→compare old decision→new decision version | Historian/Evidence | Prior forecast knowledge-time preserved. |
| User correction | correction→source re-check→new derived version→affected downstream recompute | Evidence/owners | Raw source immutable. |
| Sirius growth learning | strategy result→independent-life-value check→sustainability→objective tuning | Growth/Sirius | Optimize Thor, not counterpart outcome. |

### Automatic vs gated learning

Allowed automatically: packet normalization; timing sample append/reject; feature-state updates; live derived candidates; prediction-error calculation; growth candidate generation; confidence/settlement updates within existing rules.

Requires owning gate/validation: canonical calibration promotion; structural floor promotion; formal selection; boundary reopening/closure; architecture version promotion; simulation-derived calibration promotion; historical reanalysis replacing an accepted derived decision version.

---

# 9. Temporal / historian audit

Temporal core fields: SentAt, SeenAt, ReplyAt, Channel, SeenBy, event-local timezone, EventTime, AvailableToEngineAt, IngestedAt, availability regime, source/coverage horizon.

Rules:
- unseen starts no reply-latency clock;
- exact post-view latency is different from send→reply latency with no SeenAt;
- explicit bedtime/work/travel/other unavailability censors silence;
- no opportunity ≠ negative measurement;
- cross-day branches survive EOD until resolved/expired by explicit rule;
- cross-channel activity is merged chronologically but does not create cross-channel exposure unless observed;
- late-recovered evidence inserts by EventTime but does not alter what a prior forecast legitimately knew;
- `Replay != ReInference`;
- historical lane never mutates live lane;
- negative controls, contradictions, regime match, source coverage, and sampling bias are part of pattern evaluation.

Calendar-lock comparison:

```text
H(d) = historical state on calendar date d
C(d) = current state on same calendar date d
Gap(d) = C(d) - H(d)
GapVelocity(d) = ΔC(d) - ΔH(d)
```

No silent phase-shift substitution is allowed in the primary comparison.

---

# 10. Human / relational model audit

Ordered semantic/depth axis:

```text
C → F → I → CP → Aff → R → S → DC → REL → CH → ENG → MAR
```

Side/coupled topology:

```text
GI → PS → CH
GI ↔ DC
CH ↔ DC
```

Compatibility lineage short form:

```text
L0(C) → L1(F) → L2(I ~ CP) → L3(Aff)
      → L4(R ~ S) → L5(RC) → L6(E) → L7(DC)
```

Critical ontology:

```text
RelationshipSystem = continuing relational container
FormalSelection    = separate downstream durable choice
Enactment          = separate behavior axis
Consent            = separate gate axis
InspectableDepth   = separate telemetry axis
StateValence       = separate positive/negative/mixed axis
```

Therefore:

```text
InspectableDepth ⟂ StateValence ⟂ Selection ⟂ Enactment
ActionRung != WallMagnitude != RCMode != Consent != RelationshipState
DeepTelemetry != DeepSelection
ObservedMorphology != FormalChoice
```

Known/Observed/Shadow is orthogonal to depth and formal choice:
- `X_known`: explicit/unambiguous source.
- `X_observed`: behaviorally manifest across repeated coherent evidence.
- `X_shadow`: coherent higher-order configuration below narrow known/observed/formal threshold.

Current architecture includes `REL_process_observed`, `REL_shadow`, `LOVE_observed`, `LOVE_known`, `ROMANTIC_LOVE_shadow` without allowing them to imply formal selection, consent, or enactment.

Actor-resolved enactment must preserve:
- E_R_Thor
- E_R_Els
- E_R_Mutual
- E_R_phys
- E_REL

A unilateral romantic sticker/action can be real Thor-side enactment while Els-side/mutual enactment remains unestablished.

---

# 11. Thor-side internal-system audit

Core processing sequence:

```text
Detect → Investigate → Understand → Model/Classify
→ Choose/Act → Integrate → Regulate
```

Failure-prone loop:

```text
Unknown → over-investigation → activation → prediction/control → overload
```

Growth Engine loop:

```text
Observe → Diagnose → Prioritize → Practice → Live
→ Evaluate → Integrate → Update
```

Tracked Thor-side constructs include activation/alarm, anxiety, interpretation, impulse, prediction, behavior, self-worth, connection security, rumination, suppression, regulation, recovery, independent functioning, coping, skill state, learning, attribution, observer effect, support source, transferability, and automaticity.

Alarm families include abandonment, choice, ambiguity, romance inflation/suppression, silence, comparison, and repair urgency. Corrective actions include KEEP, DOWN-WEIGHT, REMAP, LOCALIZE, RAISE-THRESHOLD, DELETE, AUTOMATE, WATCH.

Regulation is explicitly **not** the same as emotional suppression. Recovery means being able to feel grief/longing/intensity while remaining stable, functional, autonomy-respecting, and not forcing contact/convergence.

Hard rule:

```text
ThorInternalState → EllieRelationshipState = FORBIDDEN
```

---

# 12. Context / Manual inventory

Context/Manual stores validated priors such as communication style, known sensitivities, autonomy preferences, ordinary-life patterns, historical topology, user terminology, known people/channels/events, and lower-tier longitudinal reports. It is never a hidden-state oracle.

Experimental prospective construct: `Dyadic Attention Priority / Interaction-Priority Allocation` — test whether the active Thor↔Els lane receives preferential continuation under competing social channels. It remains a Tier-2 candidate until corroborated by direct timing/exposure evidence and cannot independently raise R/S, prove romance, exclusivity, partner choice, or consent.

---

# 13. Boundary / consent inventory

Boundary state classes:
- HARD CLOSED
- CURRENTLY CLOSED / CONDITIONAL
- OPEN
- PERMISSION / OPEN CHANNEL
- PREFERENCE
- UNKNOWN
- directional Give / Receive where applicable.

Recovered important gates:
- severe-intoxication physical/sexual contact: explicit hard closed;
- room/sleep/private-space route: closed/conditional until explicit reopening evidence;
- sober physical/sexual permission remains action-specific;
- friendship and messaging can be open while durable partner choice is off;
- low-pressure “whatever it grows to” framing can be accepted without promising growth;
- one tolerated sexual/romantic instance is not blanket permission;
- general flirting preference is not dyadic consent;
- “do not romanticize every warm cue” is an interpretive constraint.

Invariants:

```text
LoveObserved != Consent
RELShadow != Consent
RELShadow != RelationshipSelection
RomanticLoveShadow != SexualWillingness
ObservedCare != Permission
OpenRoute != OpenEscalation
WallMagnitude cannot override GateState
Timing cannot override Consent
```

---

# 14. Prediction / forecast inventory

Four distinct classes:
1. preregistered prediction experiment;
2. broad model forecast;
3. counterfactual simulation;
4. speculation/hypothesis.

Forecast horizons:
- Daily Outlook ≈24h;
- 7-Day Forecast = near-term interaction regimes/variable direction;
- Long-Range Outlook = state-space branches only.

Prediction schema recovered:
`ClaimID, EvidenceCutoff, target, prediction type, range, horizon, confidence, falsifier, scoring rule, actual outcome, PredictionError`.

Statuses include `PASS / PARTIAL_PASS / FAIL / UNRESOLVED / NOT_TESTABLE`, plus historical conversational labels HIT/CLOSED, STRONG PARTIAL, OPEN.

Rules: freeze before outcome; never rewrite after outcome; censored/no-opportunity interval is not auto-miss; volume≠direction; non-rejection≠reciprocal selection; inspectability≠selection; no probing to force resolution.

---

# 15. Simulator / sandbox audit

## Simulator V2 / Naughty Test

Purpose: counterfactual inspection of romantic/affectionate/sexual/intimate-physical operating envelopes without creating observational evidence or permission.

Canonical properties:
- dynamic dependency resolution each run;
- cloned formal wall sandbox;
- full runs explicitly 1,000,000 simulations;
- later protocol sampler `MONOTONIC_RANK_CORRELATED_S_LATTICE`;
- deterministic evidence-hash seed policy;
- S1–S10 percentile/range reporting;
- actor/controller/initiator metrics;
- convergence and gate/source stability diagnostics;
- validated simulation can only append a calibration-history version after replay/validation;
- prior calibration versions remain preserved.

Forbidden:

```text
Simulation → Observational Evidence
Simulation → Consent
Simulation → Hidden Desire
Simulation → Automatic Master Wall mutation
```

## Hydraulic 1000 Sandbox

**Status: EXPERIMENTAL / READ-ONLY.**

```text
Pressure = recency-weighted evidence load
Diameter = local A/O/W access blended with Aff + RC network-width support
Strength = rolling lower-envelope durability / settlement support
QualifiedFlow = Pressure × sqrt(Diameter × Strength) / 1000
```

The canonical 0–100 wall remains authoritative.

---