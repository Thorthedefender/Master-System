# PR37 — selected-scope freshness in financial and medical read views

CASE-MSC-001 (Current Scope Before Display) applies to the same defect class
in two additional existing filtered views. Previously an earlier read could
replace the current selection's presentation, and stale records and choices
could remain visible while a new selection loaded or failed. A failed
medical timeline read could also be followed by a misleading success label.

The financial read view now retains the requested scope and read revision,
clears previous records and calendar-independent account choices while the
requested view is pending or unavailable, and ignores obsolete success and
failure completions. The medical timeline now likewise clears old timeline
and grant rows and withholds existing record/access action controls until
the current scope is loaded; outdated timeline and overview completions are
ignored, and a nested timeline failure is not reported as a successful
refresh. Existing action handlers, request destinations, permissions,
storage, payment and medical-record behavior are unchanged. This is a
client presentation correctness improvement, not an authorization mechanism.

Eleven isolated synthetic tests evaluated the actual read-view functions
with stub document nodes and local promise responses. Nine failed before
the repair, two passed; after the repair all eleven passed. Combined with
the previously checked six calendar scope tests and five financial
minor-unit display tests, all 22 isolated checks passed. Both updated files
passed JavaScript syntax checks. No application bootstrap, real records,
network requests, service actions, or live browser were used. These checks
do not establish actual device or native integration acceptance and do
not promote any numbered transaction.

Lawbook: Article V §§5.1, 5.6, Article VII §§7.3–7.4, CASE-MSC-001 and
CASE-MSC-002; apply approved precedent to independently reproduced defects
rather than create a new rule for each instance.
