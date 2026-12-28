# PR37-257 — Exact source integrity size metadata before inspection

Frozen deliverable: hash and source revision verified before downstream invocation. Exact reviewed parent `5eb7590a23914ad66f0f7acd345dbbc60fee0bd8`.

The existing read-only source integrity verifier accepted ambiguous byte-count metadata until after path lookup; it also coerced the expected byte count. Nine malformed size/limit subcases in two local fixture methods failed the expected typed pre-lookup rejection on the exact parent. The actual helper now admits only exact nonnegative integer values for optional declared size and capture limit, before any path lookup. Normal verified bytes, unbounded streaming hash-only inspection, exact bounded capture, zero-byte fixture, and wrong valid integer size denial retain their original behavior. No new file access or downstream operation is introduced.

6/6 selected offline fixture methods passed (4 new, 2 prior); all nine malformed metadata subcases held before file lookup, and exact content and zero-byte fixture checks passed. Prior local file mismatch, missing file and bounded capture checks passed. No actual ingest runtime, network or downstream delivery and no owner file accessed. Source `a34f5ed13c3c65e770f8ee6695c133e98907c627`; fixture `4ca75981b09ca3593b1755bd06eb4a4412472fa6`.

**PR37-257 remains partial:** authorized native handoff and independent source revision at the actual delivery/commit boundary remain unverified; actual integration/host acceptance pending. Local verifier behavior is not proof of source authority or delivery acceptance.

141/141 evidence/disposition index checks passed, combined 147/147 selected methods, zero forbidden process/network effects or skips. All original IDs and 85 local closures retained.
