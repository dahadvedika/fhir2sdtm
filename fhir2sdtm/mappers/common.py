"""Shared pieces for the domain mappers."""

from dataclasses import dataclass, field


@dataclass
class Context:
    studyid: str
    siteid: str
    processed_at: str
    rfstdtc: dict = field(default_factory=dict)  # patient id -> RFSTDTC

    def usubjid(self, patient_id):
        return f"{self.studyid}-{patient_id}"


@dataclass
class Out:
    """One SDTM record plus where it came from."""

    domain: str
    row: dict
    source_type: str
    source_id: str
    rules: list


def assign_seq(outs, domain, date_var):
    """Order records by subject and date, then number them --SEQ."""
    seq_var = f"{domain}SEQ"
    outs.sort(
        key=lambda o: (
            o.row["USUBJID"],
            o.row.get(date_var) or "9999",
            o.source_id,
            o.row.get(f"{domain}TESTCD", ""),
        )
    )
    counters = {}
    for out in outs:
        subject = out.row["USUBJID"]
        counters[subject] = counters.get(subject, 0) + 1
        out.row[seq_var] = str(counters[subject])
    return outs
