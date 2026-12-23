"""Shared logic for the Findings domains that come from Observation (VS, LB)."""

from ..dates import study_day, to_dtc
from ..fhir import observation_value, ref_id
from .common import Out, assign_seq


def columns(domain):
    return [
        "STUDYID", "DOMAIN", "USUBJID", f"{domain}SEQ", f"{domain}TESTCD",
        f"{domain}TEST", f"{domain}ORRES", f"{domain}ORRESU", f"{domain}STRESC",
        f"{domain}STRESN", f"{domain}STRESU", f"{domain}DTC", f"{domain}DY",
    ]


def map_item(domain, observation, item, route, ctx):
    pid = ref_id(observation.get("subject", {}).get("reference"))
    orres, orresu, stresn = observation_value(item.container)
    dtc = to_dtc(observation.get("effectiveDateTime") or observation.get("effectivePeriod", {}).get("start"))
    rf = ctx.rfstdtc.get(pid, "")

    rules = [
        f"route:LOINC {item.code}->{route.domain}/{route.testcd}",
        "usubjid:STUDYID-Patient.id",
        "result:copied as collected (no unit conversion)",
        "dtc:ISO 8601, time zone dropped",
        "dy:from RFSTDTC" if rf else "dy:not derived (no RFSTDTC)",
    ]
    if item.component:
        rules.insert(1, f"component:{item.code} of panel")

    row = {
        "STUDYID": ctx.studyid,
        "DOMAIN": domain,
        "USUBJID": ctx.usubjid(pid),
        f"{domain}TESTCD": route.testcd,
        f"{domain}TEST": route.test,
        f"{domain}ORRES": orres,
        f"{domain}ORRESU": orresu,
        f"{domain}STRESC": orres,
        f"{domain}STRESN": stresn,
        f"{domain}STRESU": orresu,
        f"{domain}DTC": dtc,
        f"{domain}DY": study_day(dtc, rf),
    }
    return Out(domain, row, "Observation", observation.get("id", ""), rules)


def build(domain, routed, ctx):
    """routed is a list of (observation, item, route) already sent to this domain."""
    outs = [map_item(domain, obs, item, route, ctx) for obs, item, route in routed]
    return assign_seq(outs, domain, f"{domain}DTC")
