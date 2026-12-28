# PR37-109 — deterministic review priority

The native decision matrix previously sorted solely by review score, allowing a blocked plan or discretionary model validation to precede prerequisite/safety review. A versioned comparator now ranks safety remediation, explicit admitted objective review, evidence/current-objective review, discretionary review and blocked candidates. Scores remain unchanged and cannot grant authority. Candidate type provides a stable tie-break before persistence ID. The same comparator is used for new matrix responses and persisted history; historical rows lack a policy receipt and retain score order within reviewable/blocked tiers.

An explicit admitted goal is not authenticated owner identity. There is no cross-project scheduler or fairness/progress guarantee. Those portions remain partial pending native owner authorization and task scheduling. The existing pulse remains based on maximum evidence score rather than priority position. Seven synthetic regression methods added; execution pending.

Also repair the missing GOAL_METADATA import in native constraint projection, which otherwise raises NameError before planning disposition.