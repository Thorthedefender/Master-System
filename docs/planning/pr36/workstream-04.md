# PR36 workstream 04 — People identity pipeline

50 planned transactions. Each remains open until implementation, executable evidence, and applicable owner/host acceptance are recorded. Historical baseline is not current. See master ledger for gates and dependency rules.

| Transaction | Repair / upgrade | Acceptance evidence |
|---|---|---|
| PR36-151 | Identity scope inventory | document authorized identity records and opt-in intake sources |
| PR36-152 | Separate entity and person types | generic entity never automatically becomes a person |
| PR36-153 | Identity source permission contract | unapproved source cannot create identity record |
| PR36-154 | Owner enrollment reconciliation | explicitly enrolled identities reconcile to existing records |
| PR36-155 | Identity candidate lifecycle | candidate, confirmed, declined and withdrawn states distinguished |
| PR36-156 | Consent/provenance receipt | identity creation requires affirmative authorized source reference |
| PR36-157 | Minimum identity fields | only necessary user-supplied identifiers accepted |
| PR36-158 | Identifier namespace rules | external namespaces cannot collide with internal IDs |
| PR36-159 | Stable internal identity keys | renaming display label never changes primary key |
| PR36-160 | Explicit subject association | ambiguous subject stays unresolved instead of guessed |
| PR36-161 | Historical record attribution boundary | unverified historical participant remains an unlinked candidate |
| PR36-162 | Multiple participant handling | explicitly supplied participant IDs remain separate |
| PR36-163 | Ambiguous identifier resolution | collision yields review instead of automatic merge |
| PR36-164 | Duplicate registration guard | same authorized registration key returns existing record |
| PR36-165 | Identity normalization | Unicode and whitespace normalized without altering original display value |
| PR36-166 | Alias opt-in workflow | only explicitly authorized aliases linked |
| PR36-167 | Alias conflict handling | same alias across people requires review |
| PR36-168 | Identity merge preview | affected authorized references enumerated before owner approval |
| PR36-169 | Identity merge transaction | atomic merge or no changes, with preserved provenance |
| PR36-170 | Identity split recovery | authorized correction restores distinguishable references |
| PR36-171 | Identity retirement semantics | retired ID cannot be silently recreated from old source |
| PR36-172 | Consent withdrawal propagation | new association blocked and existing links handled per policy |
| PR36-173 | Deletion request workflow | authorized removal is scoped, recorded and verified |
| PR36-174 | Retention expiry processing | expired candidate data removed or minimized per policy |
| PR36-175 | Identity record access control | cross-person request denied even when ID known |
| PR36-176 | Field-level disclosure policy | unauthorized viewers cannot read restricted identity fields |
| PR36-177 | Cross-project isolation | identity link from one project cannot leak into another |
| PR36-178 | Identity import validation | invalid schema or missing consent receipt held |
| PR36-179 | Identity import dry run | counts intended records without persistent writes |
| PR36-180 | Identity import idempotency | same batch does not duplicate authorized records |
| PR36-181 | Identity import checkpoint | interrupted batch resumes only approved remaining records |
| PR36-182 | Owner correction revision | updated identity retains previous audit reference |
| PR36-183 | Version conflict rejection | stale edits rejected without overwriting current version |
| PR36-184 | Identity export redaction | default output contains only scoped approved fields |
| PR36-185 | Identity store schema migration | legacy records readable after upgrade and restart |
| PR36-186 | Identity index integrity | duplicate key and orphan reference checks report discrepancies |
| PR36-187 | Identity search pagination | only authorized records returned with stable cursor |
| PR36-188 | People UI empty-state diagnosis | distinguish zero enrolled records from unavailable service |
| PR36-189 | People UI candidate review | explicit confirm, decline and withdraw actions respect scope |
| PR36-190 | Identity intake rejection reason | missing consent, ambiguous ID and invalid schema distinct |
| PR36-191 | Identity candidate age report | aggregate counts reveal backlog without exposing names |
| PR36-192 | Identity audit event deduplication | replayed registration creates no extra logical event |
| PR36-193 | Identity service availability | unavailable identity service does not auto-assign a fallback |
| PR36-194 | Identity downstream reference validation | only current authorized confirmed IDs can be used |
| PR36-195 | Identity reference revocation handling | withdrawn references are held for authorized correction |
| PR36-196 | Identity API contract tests | malformed and unauthorized requests fail closed |
| PR36-197 | Identity privacy regression suite | no inference of sensitive attributes or covert identity linking |
| PR36-198 | Identity load test | bounded authorized lookup and import latency measured |
| PR36-199 | Identity reconciliation receipt | counts of authorized records and unresolved candidates reconcile |
| PR36-200 | Authorized identity acceptance report | explicitly authorized identity lifecycle validated without targeting third parties |
