# PR37-014 carryover — source authority review

**Local engineering closure.** Original acceptance: contradictory evidence retained, documented precedence, no lower-authority replacement or duplicate confidence. Existing ConflictResolutionStore has exact owner-reviewed explicit adjudication and reopens on new evidence; never automatically selects a winner.

Repaired pure source descriptors returned for review so serialized/caller metadata cannot present inflated rank or authentication/authority flags. Normalize unrecognized lanes consistently, reject malformed/oversized identity and nonfinite/unserializable values, retain different claims from the same source and deduplicate identical claims without confidence aggregation. Canonical precedence remains a review priority, not authorization or truth.

Validation: 5/5 local, including unchanged existing native persistent synthetic conflict resolution test (duplicate source held, conflicting lower rank retained with higher rank first, explicit reviewed fixture adjudication, later source reopens and preserves claims) and four new metadata/duplicate/nonfinite tests. Initial baseline pure fixtures reproduced invalid or misleading metadata; final zero forbidden operations, SQLite restricted to disposable fixture root. The first aggregate test lacked a local module dependency and was rerun with the exact preceding context blob; no application bootstrap or external effect. No real grants/people/financial data.

Formal/deployed host and owner acceptance pending. No actual source authentication, automated winner, production or external activity.
