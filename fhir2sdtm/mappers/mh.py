"""MH (Medical History) from Condition.

MHDECOD holds the SNOMED CT code (or the first available code when there is
no SNOMED coding). SDTM expects MedDRA, which needs a licensed dictionary and
a crosswalk. See docs/DESIGN.md.
"""

from ..dates import study_day, to_dtc
from ..fhir import SNOMED, coding_for, first_coding, ref_id, text_of
from .common import Out, assign_seq

DOMAIN = "MH"
COLUMNS = [
    "STUDYID", "DOMAIN", "USUBJID", "MHSEQ", "MHTERM", "MHDECOD", "MHSTDTC",
    "MHENDTC", "MHSTDY", "MHENDY",
]


def map_condition(condition, ctx):
    pid = ref_id(condition.get("subject", {}).get("reference"))
    rf = ctx.rfstdtc.get(pid, "")
    concept = condition.get("code") or {}
    coding = coding_for(concept, SNOMED) or first_coding(concept)
    start = to_dtc(condition.get("onsetDateTime") or condition.get("onsetPeriod", {}).get("start"))
    end = to_dtc(condition.get("abatementDateTime") or condition.get("abatementPeriod", {}).get("end"))

    rules = [
        "usubjid:STUDYID-Patient.id",
        "mhterm:verbatim condition text",
        "mhdecod:source code kept as is (no MedDRA translation)",
        "mhstdtc:Condition.onsetDateTime",
    ]
    row = {
        "STUDYID": ctx.studyid,
        "DOMAIN": DOMAIN,
        "USUBJID": ctx.usubjid(pid),
        "MHTERM": text_of(concept),
        "MHDECOD": coding["code"] if coding else "",
        "MHSTDTC": start,
        "MHENDTC": end,
        "MHSTDY": study_day(start, rf),
        "MHENDY": study_day(end, rf),
    }
    return Out(DOMAIN, row, "Condition", condition.get("id", ""), rules)


def build(conditions, ctx):
    outs = [map_condition(c, ctx) for c in conditions]
    return assign_seq(outs, DOMAIN, "MHSTDTC")
