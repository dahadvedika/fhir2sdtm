"""DM (Demographics) from Patient."""

from ..dates import age_years, to_dtc
from ..fhir import ref_id  # noqa: F401  (kept for symmetry with other mappers)
from .common import Out

COLUMNS = [
    "STUDYID", "DOMAIN", "USUBJID", "SUBJID", "RFSTDTC", "SITEID", "BRTHDTC",
    "AGE", "AGEU", "SEX", "RACE", "ETHNIC", "ARMCD", "ARM", "COUNTRY",
    "DTHFL", "DTHDTC",
]

SEX = {"male": "M", "female": "F", "other": "UNDIFFERENTIATED", "unknown": "U"}

RACE_CT = {
    "AMERICAN INDIAN OR ALASKA NATIVE",
    "ASIAN",
    "BLACK OR AFRICAN AMERICAN",
    "NATIVE HAWAIIAN OR OTHER PACIFIC ISLANDER",
    "WHITE",
    "OTHER",
}
ETHNIC_CT = {"HISPANIC OR LATINO", "NOT HISPANIC OR LATINO"}

COUNTRY_ISO3 = {"US": "USA", "CA": "CAN", "GB": "GBR", "IN": "IND", "IE": "IRL"}


def _us_core_category(patient, suffix):
    for extension in patient.get("extension", []):
        if extension.get("url", "").endswith(suffix):
            parts = extension.get("extension", [])
            for part in parts:
                if part.get("url") == "ombCategory":
                    return part.get("valueCoding", {}).get("display", "")
            for part in parts:
                if part.get("url") == "text":
                    return part.get("valueString", "")
    return ""


def _country(patient):
    for address in patient.get("address", []):
        country = (address.get("country") or "").strip().upper()
        if len(country) == 3:
            return country
        if country in COUNTRY_ISO3:
            return COUNTRY_ISO3[country]
    return ""


def map_patient(patient, ctx):
    pid = patient.get("id", "")
    rfstdtc = ctx.rfstdtc.get(pid, "")
    birth = patient.get("birthDate", "")
    rules = [
        "usubjid:STUDYID-Patient.id",
        "sex:Patient.gender->CDISC SEX",
        "rfstdtc:earliest Condition onset or MedicationRequest authoredOn"
        if rfstdtc else "rfstdtc:not derivable (no Condition or MedicationRequest dates)",
        "age:years from birthDate to RFSTDTC",
        "arm:not assigned (observational data)",
    ]
    race = _us_core_category(patient, "us-core-race").upper()
    ethnic = _us_core_category(patient, "us-core-ethnicity").upper()

    dthdtc = to_dtc(patient.get("deceasedDateTime"))
    dead = bool(dthdtc) or patient.get("deceasedBoolean") is True

    row = {
        "STUDYID": ctx.studyid,
        "DOMAIN": "DM",
        "USUBJID": ctx.usubjid(pid),
        "SUBJID": pid,
        "RFSTDTC": rfstdtc,
        "SITEID": ctx.siteid,
        "BRTHDTC": to_dtc(birth),
        "AGE": age_years(birth, rfstdtc),
        "AGEU": "YEARS" if age_years(birth, rfstdtc) != "" else "",
        "SEX": SEX.get(patient.get("gender", "unknown"), "U"),
        "RACE": race if race in RACE_CT else "",
        "ETHNIC": ethnic if ethnic in ETHNIC_CT else "",
        "ARMCD": "NOTASSGN",
        "ARM": "Not Assigned",
        "COUNTRY": _country(patient),
        "DTHFL": "Y" if dead else "",
        "DTHDTC": dthdtc,
    }
    return Out("DM", row, "Patient", pid, rules)


def build(patients, ctx):
    outs = [map_patient(p, ctx) for p in patients]
    outs.sort(key=lambda o: o.row["USUBJID"])
    return outs
