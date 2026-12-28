# PR38-11 — legacy People boundary inventory

Added standalone read-only, bounded historical store inventory using fixed table names and expected minimum columns. Missing and non-table objects, unknown shapes, corrupt stores and incomplete counts are explicitly distinguished. No labels, source contents or identity identifiers are returned, and the result never authorizes legacy access, identity matching or migration. No API route is re-enabled.

Validation: 174/174 selected synthetic local checks, five new tests for missing-store preservation, unchanged historical fixture bytes, bounded counts, unknown shapes and corrupt-store handling. Existing stores were not accessed; temporary synthetic fixture only, network/subprocess and writes/databases outside fixture denied.

PARTIAL: exact authorized source mapping, actual legacy/API boundaries and replacement reads, migration rollback and owner acceptance pending. No publication or CI.
