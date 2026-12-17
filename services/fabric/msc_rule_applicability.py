"""PR37-074: three-valued data-only applicability, including scope and exceptions."""
import math
from services.fabric.msc_context_budget import canonical

KINDS={"premise","scope","unless"}
OPS={"eq","neq","gt","gte","lt","lte","in","contains","exists"}

def numeric(value):
    return type(value) is int or (type(value) is float and math.isfinite(value))

def truth(actual,op,expected):
    """True/False only on known, well-typed operands; None is unknown."""
    if actual is None or expected is None or op not in OPS:
        return None
    try:
        if op=="exists":
            return expected if type(expected) is bool else None
        if op in {"eq","neq"}:
            equal=canonical(actual)==canonical(expected)
            return equal if op=="eq" else not equal
        if op in {"gt","gte","lt","lte"}:
            if not numeric(actual) or not numeric(expected):
                return None
            return {"gt":actual>expected,"gte":actual>=expected,"lt":actual<expected,"lte":actual<=expected}[op]
        if op=="in":
            return any(canonical(actual)==canonical(v) for v in expected) if type(expected) is list else None
        if op=="contains":
            if type(actual) is str and type(expected) is str:
                return expected.casefold() in actual.casefold()
            if type(actual) is list:
                return any(canonical(expected)==canonical(v) for v in actual)
            if type(actual) is dict and type(expected) is str:
                return expected in actual
            return None
    except (ValueError,TypeError,OverflowError,RecursionError):
        return None
    return None

def check_condition(facts,condition):
    key=condition["fact"]
    kind=condition.get("kind","premise")
    actual=facts.get(key)
    result=truth(actual,condition["op"],condition.get("value")) if kind in KINDS and key in facts else None
    passed=(result is False if kind=="unless" else result is True)
    return {**condition,"actual":actual,"present":key in facts,"truth":"unknown" if result is None else "true" if result else "false",
            "passed":passed}

def applicable(checks):
    return bool(checks) and any(x.get("kind","premise")=="premise" for x in checks) and all(x["passed"] is True for x in checks)
