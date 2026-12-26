# PR37 — Calendar scoped-view refresh evidence

The existing Calendar interface could continue to display a previously selected
person's records and calendar choices while a new filtered view loaded or
failed. An asynchronous older success could overwrite a newer selection;
an older failure could replace the new view's success status. A delayed
identity response could also initiate a redundant calendar read.

The read-view refresh now captures the selected scope, uses a refresh revision
to ignore obsolete completions, and clears previous records, summary values
and calendar choices while the selected scope loads or is unavailable.
It retains current successful behavior. Existing manual action handlers,
request destinations, service contracts, permissions and durable records
are unchanged.

Six isolated synthetic view/request fixtures used stub document nodes and local
promise responses (no actual network, application startup, write or real
identity data). Five failed before the repair and one passed; after the
change all six passed, and JavaScript syntax checking passed. Actual browser,
native integration and live data acceptance remain unverified. No numbered
transaction status was promoted.

Lawbook connection: Article V, Sections 5.1 and 5.6; Article VII, Section 7.4;
CASE-RMM-005. The fact that a page rendered is not proof that its displayed
records belong to the currently selected scope.
