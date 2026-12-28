# PR37 — truthful minor-unit financial display

The existing read-only financial display coerced arbitrary input into a
JavaScript number. A boolean or empty string could become an apparent zero,
fractional/non-finite and unsafe integer amounts could be printed as valid,
and missing currency could produce an unlabeled amount. A zero or invalid
amount could also receive positive or negative styling.

The display now requires a safe integer minor-unit value with a three-letter
uppercase ISO-style currency code. Values outside exact JavaScript integer
precision, malformed amounts and unavailable currency show an unavailable
marker; only valid nonzero values receive sign styling. Known zero and valid
signed values remain in minor units without rescaling. This is a presentation
boundary, not a currency-conversion, accounting, recording, or payment change.
Existing manual action handlers, API destinations, storage and permissions
remain unchanged.

Five isolated synthetic formatter/render tests evaluated the original
implementation: four failed and one passed. All five passed after repair,
and JavaScript syntax checking passed. The fixture used stub DOM and synthetic
records without app initialization, network, real money or record writes.
Actual browser, persisted data, integration and production acceptance remain
unverified; no transaction status was promoted.

Lawbook: Article V 5.1 (data truth), Article VII 7.3–7.4 (actual contracts and
honest failures). Unsafe precision is unavailable evidence, not a valid
amount or zero.
