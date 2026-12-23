"""Basic conformance checks on the SDTM output.

This is not a replacement for Pinnacle 21. It catches the problems this
pipeline is most likely to create, and writes them to a file a reviewer can read.
"""

from .dates import is_valid_dtc

REQUIRED = {
    "DM": ["STUDYID", "DOMAIN", "USUBJID", "SUBJID", "SITEID", "SEX", "ARMCD", "ARM"],
    "VS": ["STUDYID", "DOMAIN", "USUBJID", "VSSEQ", "VSTESTCD", "VSTEST"],
    "LB": ["STUDYID", "DOMAIN", "USUBJID", "LBSEQ", "LBTESTCD", "LBTEST"],
    "CM": ["STUDYID", "DOMAIN", "USUBJID", "CMSEQ", "CMTRT"],
    "MH": ["STUDYID", "DOMAIN", "USUBJID", "MHSEQ", "MHTERM"],
}
SEX_CT = {"M", "F", "U", "UNDIFFERENTIATED"}

COLUMNS = ["severity", "domain", "usubjid", "seq", "variable", "message"]


def _issue(severity, domain, row, variable, message):
    return {
        "severity": severity,
        "domain": domain,
        "usubjid": row.get("USUBJID", ""),
        "seq": row.get(f"{domain}SEQ", ""),
        "variable": variable,
        "message": message,
    }


def check(domain, outs):
    issues = []
    seen = set()
    for out in outs:
        row = out.row
        for variable in REQUIRED[domain]:
            if not row.get(variable):
                issues.append(_issue("ERROR", domain, row, variable, "required variable is empty"))
        for variable, value in row.items():
            if variable.endswith("DTC") and value and not is_valid_dtc(value):
                issues.append(_issue("ERROR", domain, row, variable, f"not ISO 8601: {value}"))
        testcd = row.get(f"{domain}TESTCD")
        if testcd and len(testcd) > 8:
            issues.append(_issue("ERROR", domain, row, f"{domain}TESTCD", "longer than 8 characters"))
        if domain != "DM":
            key = (row["USUBJID"], row.get(f"{domain}SEQ"))
            if key in seen:
                issues.append(_issue("ERROR", domain, row, f"{domain}SEQ", "not unique within subject"))
            seen.add(key)
        if domain == "DM":
            if row.get("SEX") not in SEX_CT:
                issues.append(_issue("ERROR", domain, row, "SEX", "not in CDISC controlled terminology"))
            if not row.get("RFSTDTC"):
                issues.append(_issue("WARNING", domain, row, "RFSTDTC", "no reference start date could be derived"))
            for variable in ("RACE", "ETHNIC", "COUNTRY"):
                if not row.get(variable):
                    issues.append(_issue("WARNING", domain, row, variable, "missing in source data"))
        if domain in ("VS", "LB") and not row.get(f"{domain}ORRES"):
            issues.append(_issue("WARNING", domain, row, f"{domain}ORRES", "no result value in source"))
    return issues
