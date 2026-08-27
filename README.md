# Market Manager Platform — Master System

## Functional local runtime

The repository has moved beyond the static-only scaffold. A safe local runtime is now included:

```text
python server.py
```

or on Windows:

```text
run-master.cmd
```

Then open:

```text
http://127.0.0.1:8000/master
```

### What is live now

- Local HTTP routing for `/master` and all existing `/master/...` page shells.
- `GET /api/health`
- `GET /api/master/status`
- `GET /api/master/apps`
- `GET /api/master/ai`
- `GET /api/master/dev`
- `GET /api/master/decisions`
- `POST /api/master/decisions` for explicit local approve/reject/defer audit records.
- `GET/POST /api/master/proposals` for local proposal drafts.
- Live dashboard refresh every 10 seconds.
- Route registry generated from the actual route files.
- Existing roadmap/dev-data contracts are read by the runtime instead of being displayed only as hard-coded static evidence.

### Deliberately not live

The runtime does **not** execute shell commands, modify the project through arbitrary UI actions, deploy, push/tag Git, call external models, execute AI-generated code, or self-approve work. Those remain explicit future boundaries.

The intent is now:

```text
inspect real state -> make an explicit decision/proposal -> record the decision -> keep execution gated
```

rather than:

```text
static page -> static claim that something could exist later
```

## Current roadmap position

The repository's documented lock point is `v015-p3-s8`. The functional runtime establishes the next practical foundation: a local `/master` boundary with real read APIs and safe local interaction logging.

See `full-roadmap.md` for the strategic roadmap and safety rules.
