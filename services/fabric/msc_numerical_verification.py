"""PR37-078: bounded, exact rational numerical checks of declared quantities."""
import math
import re
from fractions import Fraction
from types import MappingProxyType
from services.fabric.msc_constraint_verification import digest, projection

SCHEMA="MSC-NUMERICAL-CHECK-1.0"
FIELD="numerical_checks"
MAX_CHECKS=32
MAX_TERMS=32
DECIMAL=re.compile(r"[+-]?[0-9]{1,24}(?:\.[0-9]{1,12})?")
# Exact scale to the named dimension's base unit. No implicit currency exchange,
# temperature offsets, or unit guessing.
UNITS=MappingProxyType({
    "1":("scalar",Fraction(1)), "%":("scalar",Fraction(1,100)),
    "mm":("length",Fraction(1,1000)), "cm":("length",Fraction(1,100)),
    "m":("length",Fraction(1)), "km":("length",Fraction(1000)),
    "in":("length",Fraction(127,5000)), "ft":("length",Fraction(381,1250)),
    "mg":("mass",Fraction(1,1000)), "g":("mass",Fraction(1)), "kg":("mass",Fraction(1000)),
    "ms":("time",Fraction(1,1000)), "s":("time",Fraction(1)),
    "min":("time",Fraction(60)), "h":("time",Fraction(3600)),
    "B":("bytes",Fraction(1)), "kB":("bytes",Fraction(1000)), "MB":("bytes",Fraction(1000000)),
    "KiB":("bytes",Fraction(1024)), "MiB":("bytes",Fraction(1048576)),
    "USD":("USD",Fraction(1)), "EUR":("EUR",Fraction(1)),
})

class Unverified(ValueError):
    pass

def number(v):
    if type(v) is float:
        if not math.isfinite(v):
            raise Unverified("nonfinite_value")
        v=str(v)
    elif type(v) is int:
        if abs(v)>=10**24:
            raise Unverified("invalid_decimal")
        v=str(v)
    if type(v) is not str or not DECIMAL.fullmatch(v):
        raise Unverified("invalid_decimal")
    return Fraction(v)

def quantity(facts,key):
    if type(key) is not str or key==FIELD or key not in facts:
        raise Unverified("missing_quantity")
    q=facts[key]
    if type(q) is not dict or set(q)!={"value","unit"} or type(q["unit"]) is not str or q["unit"] not in UNITS:
        raise Unverified("unsupported_quantity_or_unit")
    dimension,scale=UNITS[q["unit"]]
    return number(q["value"])*scale,dimension,scale

def compatible(items):
    if len({x[1] for x in items})!=1:
        raise Unverified("incompatible_units")

def rounded(value,places):
    # Fraction.__round__ implements ties-to-even without a floating conversion.
    if type(places) is not int or not 0<=places<=12:
        raise Unverified("invalid_rounding_precision")
    return round(value*10**places)/Fraction(10**places)

def rational_text(value):
    return str(value.numerator) if value.denominator==1 else f"{value.numerator}/{value.denominator}"

def evaluate(spec,facts):
    if type(spec) is not dict or type(spec.get("operation")) is not str:
        raise Unverified("invalid_check")
    op=spec["operation"]
    if op=="range":
        if set(spec)!={"operation","target","minimum","maximum"}:
            raise Unverified("invalid_range_fields")
        if spec["target"] in (spec["minimum"],spec["maximum"]):
            raise Unverified("self_referential_range")
        target=quantity(facts,spec["target"])
        lo=quantity(facts,spec["minimum"])
        hi=quantity(facts,spec["maximum"])
        compatible([target,lo,hi])
        if lo[0]>hi[0]:
            raise Unverified("inverted_range")
        return lo[0]<=target[0]<=hi[0],{"exact_target_base":rational_text(target[0]),"exact_minimum_base":rational_text(lo[0]),"exact_maximum_base":rational_text(hi[0]),"dimension":target[1]}
    if op not in {"sum","difference","convert"} or set(spec)-{"operation","inputs","target","round_places"} or not {"inputs","target"}<=set(spec):
        raise Unverified("unsupported_operation")
    refs=spec["inputs"]
    if type(refs) is not list or not 1<=len(refs)<=MAX_TERMS or any(type(k) is not str for k in refs):
        raise Unverified("invalid_terms")
    if len(set(refs))!=len(refs):
        raise Unverified("duplicate_terms")
    if spec["target"] in refs:
        raise Unverified("self_referential_total")
    if (op=="difference" and len(refs)!=2) or (op=="convert" and len(refs)!=1):
        raise Unverified("invalid_operand_count")
    terms=[quantity(facts,k) for k in refs]
    target=quantity(facts,spec["target"])
    compatible([*terms,target])
    expected=sum((x[0] for x in terms),Fraction(0)) if op=="sum" else terms[0][0]-terms[1][0] if op=="difference" else terms[0][0]
    exact=expected/target[2]
    expected=rounded(exact,spec["round_places"]) if "round_places" in spec else exact
    actual=target[0]/target[2]
    return actual==expected,{"exact_expected":rational_text(exact),"expected_in_target_unit":rational_text(expected),
            "actual_in_target_unit":rational_text(actual),"dimension":target[1],
            "rounding":"half_even" if "round_places" in spec else "none"}

def check(observations,facts):
    if type(observations) is not dict or type(facts) is not dict:
        raise ValueError("invalid_numeric_projection")
    if FIELD not in observations:
        specs=[]
    else:
        specs=observations[FIELD]
    original_digest=digest(specs)
    if type(specs) is not list or len(specs)>MAX_CHECKS or (FIELD in observations and not specs):
        specs=[None]
    rows=[]
    invalid=set()
    for i,spec in enumerate(specs):
        row={"index":i,"spec_sha256":digest(spec)}
        try:
            passed,details=evaluate(spec,facts)
            row.update(status="matched" if passed else "mismatch",details=details)
        except (Unverified,TypeError,OverflowError,ZeroDivisionError) as exc:
            row.update(status="unverified",reason=str(exc) if isinstance(exc,Unverified) else "invalid_numeric_operand")
        if row["status"]!="matched" and type(spec) is dict and type(spec.get("target")) is str:
            invalid.add(spec["target"])
        rows.append(row)
    return {"schema":SCHEMA,"specifications_sha256":original_digest,"projection_sha256":digest(facts),
            "checks":rows,"invalidated_target_keys":sorted(invalid),
            "review_hold":any(r["status"]!="matched" for r in rows),"arithmetic_only":True,
            "all_numeric_claims_verified":False,"external_truth_verified":False,"grants_authority":False}

def verify_cycle_numerics(cycle):
    ev=cycle["evidence"]
    expected=check(cycle["observations"],projection(cycle["logic"],ev,cycle["contradiction_graph"],cycle["observations"]))
    if expected!=ev["numerical_verification"]:
        raise ValueError("numerical_receipt_stale")
    return expected
