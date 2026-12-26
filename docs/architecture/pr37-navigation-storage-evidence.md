# PR37 — navigation when browser storage is unavailable

The shared navigation menu attempted to persist its history before rendering
links. If session storage was disabled, unavailable, or full, the exception
prevented navigation from rendering. The same unguarded write could interrupt
the Back action.

History persistence is now best effort. Navigation still renders, and Back
uses the existing Dashboard fallback when a storage write fails instead of
following an entry it could not retire. Normal bounded history, existing
destinations, and the keyboard Back shortcut are preserved. No permissions,
requests, service behavior, or durable application state changed.

Six isolated synthetic document, location and session-storage fixtures tested
the actual navigation script. Three failed before the fix and three passed;
after the fix all six passed, along with JavaScript syntax checking. The
fixtures performed no browser navigation, network requests or real storage
writes. Actual browser and full system acceptance remain pending; no
transaction status was promoted.
