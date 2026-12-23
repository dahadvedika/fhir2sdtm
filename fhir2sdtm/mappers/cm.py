"""CM (Concomitant Medications) from MedicationRequest.

CMDECOD holds the RxNorm code. SDTM expects WHO Drug coding, which needs a
licensed dictionary and a crosswalk. See docs/DESIGN.md.
"""

from ..dates import study_day, to_dtc
from ..fhir import RXNORM, coding_for, fmt_number, ref_id, text_of
from .common import Out, assign_seq

DOMAIN = "CM"
COLUMNS = [
    "STUDYID", "DOMAIN", "USUBJID", "CMSEQ", "CMTRT", "CMDECOD", "CMSTDTC",
    "CMENDTC", "CMSTDY", "CMENDY", "CMDOSE", "CMDOSU",
]


def medication_concept(request, medications):
    """The medication CodeableConcept, inline or through medicationReference."""
    if request.get("medicationCodeableConcept"):
        return request["medicationCodeableConcept"]
    medication = medications.get(ref_id(request.get("medicationReference", {}).get("reference")))
    return (medication or {}).get("code") or {}


def map_request(request, ctx, medications=None):
    pid = ref_id(request.get("subject", {}).get("reference"))
    rf = ctx.rfstdtc.get(pid, "")
    concept = medication_concept(request, medications or {})
    rxnorm = coding_for(concept, RXNORM)
    start = to_dtc(request.get("authoredOn"))
    end = to_dtc(request.get("dispenseRequest", {}).get("validityPeriod", {}).get("end"))

    dose, unit = "", ""
    for instruction in request.get("dosageInstruction", []):
        for rate in instruction.get("doseAndRate", []):
            quantity = rate.get("doseQuantity") or {}
            if quantity.get("value") is not None:
                dose = fmt_number(quantity["value"])
                unit = quantity.get("unit") or quantity.get("code") or ""
                break
        if dose:
            break

    rules = [
        "usubjid:STUDYID-Patient.id",
        "cmtrt:verbatim medication text",
        "cmdecod:RxNorm code kept as is (no WHO Drug translation)",
        "cmstdtc:MedicationRequest.authoredOn",
    ]
    row = {
        "STUDYID": ctx.studyid,
        "DOMAIN": DOMAIN,
        "USUBJID": ctx.usubjid(pid),
        "CMTRT": text_of(concept),
        "CMDECOD": rxnorm["code"] if rxnorm else "",
        "CMSTDTC": start,
        "CMENDTC": end,
        "CMSTDY": study_day(start, rf),
        "CMENDY": study_day(end, rf),
        "CMDOSE": dose,
        "CMDOSU": unit,
    }
    return Out(DOMAIN, row, "MedicationRequest", request.get("id", ""), rules)


def build(requests, ctx, medications=None):
    outs = [map_request(r, ctx, medications) for r in requests]
    return assign_seq(outs, DOMAIN, "CMSTDTC")
