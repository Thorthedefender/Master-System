"""PR37-155: reconstruct scheduler cadence from retained native config and history.

Never nominate, claim, or authorize work here. A row's sealed due time alone is
not an independent cadence anchor. Replay the bounded configuration sequence
and retained nomination times using the same historical transition semantics.
"""
from datetime import timedelta
from services.fabric.msc_plan_approval import expiry
from services.fabric.msc_goal_normalization import digest

def canonical_stamp(raw):
    value=expiry(raw)
    if raw!=value.isoformat(timespec="microseconds"):
        raise ValueError("scheduler_cadence_timestamp_noncanonical")
    return value

class CadenceTimeline:
    def __init__(self,configs,sid):
        self.configs=configs
        self.sid=sid
        self.position=0
        self.definition=None
        self.due=None
        self.changed=None
        self.last_nominated=None

    def advance(self,revision):
        if type(revision) is not int or not self.position<=revision<=len(self.configs):
            raise ValueError("scheduler_cadence_revision_invalid")
        while self.position<revision:
            cfg=self.configs[self.position]
            self.position+=1
            matches=[d for d in cfg["definitions"] if d["schedule_id"]==self.sid]
            if len(matches)>1:
                raise ValueError("scheduler_cadence_definition_ambiguous")
            if not matches and self.definition is None:
                continue
            current=canonical_stamp(cfg["changed_at"])
            if self.last_nominated is not None and current<self.last_nominated:
                raise ValueError("scheduler_cadence_config_clock_invalid")
            definition=matches[0] if matches else {**self.definition,"enabled":False}
            candidate=current+timedelta(seconds=definition["interval_seconds"])
            # Transaction 155's original config receipts predate the preview
            # pin and extended due even on unchanged definitions. Transaction
            # 156+ preserves unchanged due times; the config receipt marks it.
            if self.due is None:
                self.due=candidate
            elif definition!=self.definition or "impact_preview_sha256" not in cfg:
                self.due=max(self.due,candidate)
            self.definition=definition
            self.changed=current

    def consume(self,receipt,*,truncated_start=False):
        rev=receipt["config_revision"]
        if type(rev) is not int or not 1<=rev<=len(self.configs):
            raise ValueError("scheduler_cadence_revision_invalid")
        self.advance(rev)
        nominated=canonical_stamp(receipt["nominated_at"]);due=canonical_stamp(receipt["due_at"])
        if (self.definition is None or self.definition["enabled"] is not True
            or nominated<self.changed or due>nominated
            or (self.last_nominated is not None and nominated<self.last_nominated)):
            raise ValueError("scheduler_cadence_nomination_invalid")
        # A subsequent config may share the clock with a nomination, but it
        # cannot be strictly older. The per-table receipts have no global
        # ordering for equal timestamps.
        if rev<len(self.configs) and canonical_stamp(self.configs[rev]["changed_at"])<nominated:
            raise ValueError("scheduler_cadence_nomination_revision_stale")
        if (due<self.due if truncated_start else due!=self.due):
            raise ValueError("scheduler_cadence_nomination_due_invalid")
        next_due=nominated+timedelta(seconds=self.definition["interval_seconds"])
        pinned={"config_sha256","definition_sha256","expires_at"}
        present=pinned & set(receipt)
        if present and (present!=pinned or receipt["config_sha256"]!=self.configs[rev-1]["config_sha256"]
                        or receipt["definition_sha256"]!=digest(self.definition)
                        or canonical_stamp(receipt["expires_at"])!=next_due):
            raise ValueError("scheduler_cadence_nomination_config_invalid")
        self.due=next_due
        self.last_nominated=nominated

    def finish(self,row):
        self.advance(row["config_revision"])
        if (self.definition!=row["definition"] or self.due is None
            or self.due!=canonical_stamp(row["next_due"]) or self.changed!=canonical_stamp(row["changed_at"])):
            raise ValueError("scheduler_cadence_head_mismatch")
