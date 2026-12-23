"""Date helpers. SDTM wants ISO 8601 with no time zone suffix."""

import re
from datetime import date

_DTC = re.compile(r"^(\d{4}(?:-\d{2}(?:-\d{2}(?:T\d{2}:\d{2}(?::\d{2})?)?)?)?)")
_DATE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})")


def to_dtc(value):
    """FHIR date or dateTime to an SDTM --DTC value.

    2024-03-15T10:30:00Z      -> 2024-03-15T10:30:00
    1944-02-02T11:58:59+00:00 -> 1944-02-02T11:58:59
    2020-05                   -> 2020-05  (partial dates are kept as they are)
    """
    if not value:
        return ""
    match = _DTC.match(str(value).strip())
    return match.group(1) if match else ""


def to_date(dtc):
    """The calendar date of a --DTC value, or None when it is only partial."""
    match = _DATE.match(dtc or "")
    return date(*map(int, match.groups())) if match else None


def study_day(dtc, rfstdtc):
    """SDTM study day. Day 1 is the reference date and there is no day 0."""
    day, ref = to_date(dtc), to_date(rfstdtc)
    if day is None or ref is None:
        return ""
    delta = (day - ref).days
    return str(delta + 1 if delta >= 0 else delta)


def age_years(birthdate, ref_dtc):
    """Whole years between birth date and the reference date."""
    born, ref = to_date(birthdate), to_date(ref_dtc)
    if born is None or ref is None:
        return ""
    years = ref.year - born.year - ((ref.month, ref.day) < (born.month, born.day))
    return str(max(years, 0))


def is_valid_dtc(value):
    return bool(value) and _DTC.fullmatch(value) is not None
