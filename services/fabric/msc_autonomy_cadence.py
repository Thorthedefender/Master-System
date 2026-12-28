"""PR37-156: strict interval and combined nomination-rate policy."""
from fractions import Fraction

MIN_INTERVAL=60
MAX_INTERVAL=86400
MIN_PROPOSAL_INTERVAL=300
# Admission rate only, not throughput, CPU capacity or worker concurrency.
MAX_NOMINATIONS_PER_MINUTE=Fraction(3)
MAX_OWNER_NOMINATIONS_PER_MINUTE=Fraction(2)
SCHEMA="MSC-AUTONOMY-CADENCE-1.0"

def interval(action,value):
    minimum=MIN_PROPOSAL_INTERVAL if action=="propose_candidate_review" else MIN_INTERVAL
    if type(value) is not int or not minimum<=value<=MAX_INTERVAL:
        raise ValueError("scheduler_interval_invalid")
    return value

def fraction_row(value):
    return {"numerator":value.numerator,"denominator":value.denominator}

def assess(rows):
    """Exact rational combined rate, including all enabled definitions.
    Disabled definitions still require valid intervals. Duplicate job and
    immutable owner checks are enforced by the registry separately.
    """
    total=Fraction(0)
    owners={}
    for row in rows:
        seconds=interval(row["action"],row["interval_seconds"])
        if row["enabled"] is True:
            rate=Fraction(60,seconds)
            total+=rate
            owners[row["owner"]]=owners.get(row["owner"],Fraction(0))+rate
    if total>MAX_NOMINATIONS_PER_MINUTE:
        raise ValueError("scheduler_combined_cadence_exceeded")
    if any(rate>MAX_OWNER_NOMINATIONS_PER_MINUTE for rate in owners.values()):
        raise ValueError("scheduler_owner_cadence_exceeded")
    return {"schema":SCHEMA,"enabled_count":sum(r["enabled"] is True for r in rows),
        "nominal_nominations_per_minute":fraction_row(total),
        "maximum_nominal_nominations_per_minute":fraction_row(MAX_NOMINATIONS_PER_MINUTE),
        "maximum_nominal_owner_nominations_per_minute":fraction_row(MAX_OWNER_NOMINATIONS_PER_MINUTE),
        "owner_rates":[{"owner":owner,"rate":fraction_row(rate)} for owner,rate in sorted(owners.items())],
        "minimum_interval_seconds":MIN_INTERVAL,"minimum_proposal_interval_seconds":MIN_PROPOSAL_INTERVAL,
        "maximum_interval_seconds":MAX_INTERVAL,"instantaneous_overlap_prevented":False,
        "physical_capacity_verified":False,"execution_allowed":False,"grants_authority":False}
