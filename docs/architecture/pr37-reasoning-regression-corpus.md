# PR37-097 Reasoning regression corpus

Versioned 18-case synthetic fixture spanning ambiguity, contradiction, uncertainty, injection, constraints, numerical and temporal checks. Each category has positive and negative controls. Evaluator invokes native functions, rejects duplicate/malformed cases, reports coverage and mismatches by case ID without echoing input, binds corpus digest, and fails incomplete coverage. Six regression methods. Synthetic unit-level corpus is not live accuracy or acceptance evidence; no automatic threshold changes or dispatch.
