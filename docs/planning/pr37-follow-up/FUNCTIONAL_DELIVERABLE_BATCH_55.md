# PR37-438 — Notification inbox display redaction, recipient delivery still pending

Original acceptance concerns approved recipient binding, redacted delivery summaries and duplicate-send intent. This local repair is restricted to the existing inbox presentation, not sending, recipient authorization or delivery.

At reviewed parent `ad0f0d18a28b50902b0eddccdd9954612f105abf`, HTTP error detail and transport exception messages appeared verbatim in the status banner, and a malformed timestamp appeared as the original string in a notification card. Three independent synthetic read-only fixture assertions reproduced these defects. The existing browser asset now uses fixed non-sensitive failure messages and unavailable timestamps rather than raw failure details. The existing acknowledgment failure banners also use fixed messages without exposing returned exception text; acknowledgment behavior itself is unchanged and was not exercised. Legitimate displayed notification title/body and local filtering are unchanged. No added recipients, permissions, delivery, network requests or operations.

22/22 local synthetic DOM/fetch fixture checks passed, including 3 new read-only methods and all 19 earlier checks rerun. Both edited JavaScript files parsed. The fixture rejects POST; no actual browser, device, server, or external delivery used. Source Git blob `3238846024fb366836d279c3e6469fe7e42ad851`; fixture `45d731a8dfc15a8f61ba4b80fa6c8d52ec66bd8a`. Visual inspection deferred to owner on actual TEST server. 

**Not closed:** PR37-438 still requires recipient binding and redacted source-content admission in the actual authorized send service, duplicate delivery receipts and authenticated integration/host acceptance. This receipt is presentation-only and confers no new delivery or authorization.

Local evidence and disposition index passed 139/139; all 500 original IDs retained and PR37-438 remains partial, without closure promotion.
