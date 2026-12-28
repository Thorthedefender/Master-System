# PR37-078 Numerical reasoning checks

Optional structured observation numerical_checks declares sum/difference/convert/range over named admitted quantities {value: decimal, unit: supported unit}. Rational arithmetic, exact unit factors, explicit half-even rounding, inclusive bounds, missing/incompatible/unknown rejection. All requested checks recorded; mismatch or unverified check blocks candidate review and skill escalation through the information hold. Invalid target keys recorded, not silently corrected. No automatic discovery of arithmetic in prose, no currency exchange or general dimensional algebra, no factual verification of quantities. Seven regression methods. No schema migration.

Example: observations contain a={value:1,unit:m}, b={value:20,unit:cm}, total={value:120,unit:cm}; numerical_checks=[{operation:sum,inputs:[a,b],target:total}].
