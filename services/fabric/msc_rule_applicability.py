"""PR37-074: three-valued data-only applicability, including scope and exceptions."""
import math
from services.fabric.msc_context_budget import canonical

KINDS={"premise","scope","unless"}
OPS={"eq","neq","gt","gte","lt","lte","in","contains","exists"}

def numeric(value):
    return type(value) is int or (type(value) is float and math.isfinite(value))

def truth(actual,op,expected):
    """True/False only on known, well-typed operands; None is unknown."""
    if actual is None or expected is None or type(op) is not str or op not in OPS:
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
    if type(facts) is not dict or type(condition) is not dict:
        return {"actual":None,"present":False,"truth":"unknown","passed":False}
    key=condition.get("fact")
    kind=condition.get("kind","premise")
    present=type(key) is str and key in facts
    actual=facts.get(key) if present else None
    result=truth(actual,condition.get("op"),condition.get("value")) if type(kind) is str and kind in KINDS and present else None
    passed=(result is False if kind=="unless" else result is True)
    return {**condition,"actual":actual,"present":present,"truth":"unknown" if result is None else "true" if result else "false",
            "passed":passed}

def applicable(checks):
    if type(checks) is not list or not checks:
        return False
    for check in checks:
        if type(check) is not dict:
            return False
        kind=check.get("kind","premise")
        if (type(kind) is not str or kind not in KINDS or check.get("present") is not True
                or check.get("passed") is not True
                or check.get("truth")!=("false" if kind=="unless" else "true")):
            return False
    return any(check.get("kind","premise")=="premise" for check in checks)
