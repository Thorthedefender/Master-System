# Deferred Item Template

Use this template when adding new deferred work.

```json
{
  "id": "defer-unique-id",
  "area": "Area Name",
  "description": "What is deferred.",
  "earliest_planned_version": "vX.Y.Z",
  "status": "deferred",
  "reason": "Why it is not being built now.",
  "blocked_until": "What approval or dependency is required.",
  "risk_if_built_early": "What could go wrong if built early.",
  "owner_approval_required": true
}
```

## Required Rule

Every deferred item must have:

- earliest planned version
- current status
- blocked-until reason
- risk-if-built-early note
- owner approval requirement
