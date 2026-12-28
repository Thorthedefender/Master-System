# PR37-040 carryover — mixed-version compatibility drift

Original acceptance: old/new supported APIs interoperate or fail closed. Existing pure negotiation supported both legacy revision 1 and explicit revision 1, but compatibility reports previously advertised the registry revision without verifying agreement with the concrete request schema or reviewed adapter implementation.

Defensive repair: require registry, declared contract and explicitly reviewed adapter revision to agree before advertising or negotiating. If configuration/dependency versions drift, report an empty accepted-revision set and hold rather than offer undocumented legacy fallback. Existing current adapters remain compatible, no automatic mutation retry, authorization, dispatch or increased capabilities.

Validation: 15/15 local checks (12 exact inherited tests and three new), including existing mixed client profiles and unsupported revisions, synthetic registry/schema/adapter mismatch, unchanged supported current adapter. Zero forbidden external/DB operations; no actual runtime dispatch or network.

PARTIAL: actual mixed-version HTTP profiles/deployment and owner acceptance remain pending; no broad runtime invocation, CI or publication.
