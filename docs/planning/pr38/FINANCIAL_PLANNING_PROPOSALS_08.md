# PR38-08 — budget and goal draft records

Added two explicit manual proposal methods using existing budget and goal tables. Validate period or target date, finite nonnegative integer amount, currency, identity, source reference and active category where chosen. Record immutable draft and audit event atomically; exact repeat returns unchanged row, changed facts or foreign selected scope are held without changing existing proposal. No financial ledger, bank, balance, reservation or payment changes.

Validation: 141/141 selected synthetic local checks (five new regression cases), including interruption rollback, exact retry, changed-scope rejection, draft persistence, and absence of transactions and balances. Restricted SQLite fixture roots, no sockets/subprocess/outside writes. No real financial data.

PARTIAL: actual obligation revision/cancellation, classification, recurring proposals, review/display integration and host/owner acceptance pending.
