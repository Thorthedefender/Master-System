# PR38-10 — existing native adapter regression

Materialized existing PR36 enrollment fixture test unchanged (blob ec6562545889ea1c64086869cffb23dd33ea3ae0) and exercised the real in-memory HTTP adapter with two new synthetic grant validity cases. The declared active grant permits ordinary fixture registration; inactive or revoked declarations deny without creating records. No listener, network, external requests, real people, or actual grants used.

Validation: 169/169 selected local checks (13 original enrollment, two new adapter tests, 154 prior checks). Fixture-only SQLite, sockets and subprocess prohibited. Actual deployed HTTP/owner consent and complete scope acceptance remain pending. No publication/CI.
