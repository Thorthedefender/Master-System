# PR37 — recover saved lineage graph display positions

A single damaged local layout entry could discard every valid saved
position. Missing or string coordinates were silently coerced to zero, and
non-finite or extreme coordinates could enter the SVG layout and distort
graph geometry. An array could be treated as a node-ID map.

The saved-layout reader now retains valid finite numeric coordinates
(including zero and fractions), rejects blank IDs and malformed positions
individually, and accepts only local coordinates within one million canvas
units. Invalid positions are left absent for the existing automatic
layout. No storage write occurs during this read. Graph contents, native
records, endpoints, server-side behavior and permissions are unchanged.

Six isolated synthetic-storage tests reproduced five defects (one valid
position case already passed), then all six passed after correction.
JavaScript syntax passed. Tests evaluate only the saved-layout reader,
with no graph requests, real storage, application initialization or native
integration. Browser/user-device validation remains deferred. No transaction
status promotion or release authorization is claimed.
