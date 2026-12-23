"""Small helpers for reading FHIR R4 resources."""

LOINC = "http://loinc.org"
SNOMED = "http://snomed.info/sct"
RXNORM = "http://www.nlm.nih.gov/research/umls/rxnorm"


def ref_id(reference):
    """Resource id from 'Patient/123' or 'urn:uuid:abc'."""
    if not reference:
        return ""
    return reference.rsplit("/", 1)[-1].replace("urn:uuid:", "")


def coding_for(codeable, system):
    for coding in (codeable or {}).get("coding", []):
        if coding.get("system") == system and coding.get("code"):
            return coding
    return None


def first_coding(codeable):
    for coding in (codeable or {}).get("coding", []):
        if coding.get("code"):
            return coding
    return None


def text_of(codeable):
    """Verbatim text for a CodeableConcept."""
    codeable = codeable or {}
    if codeable.get("text"):
        return codeable["text"]
    coding = first_coding(codeable)
    return (coding or {}).get("display", "")


def fmt_number(value):
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, int):
        return str(value)
    return f"{value:.10g}"


def observation_value(container):
    """Result, unit, and numeric result for an Observation or one of its components.

    Returns (orres, orresu, stresn). stresn is "" when the result is not numeric.
    """
    if "valueQuantity" in container:
        quantity = container["valueQuantity"]
        value = quantity.get("value")
        if value is None:
            return "", "", ""
        number = fmt_number(value)
        unit = quantity.get("unit") or quantity.get("code") or ""
        return number, unit, number
    if "valueInteger" in container:
        number = fmt_number(container["valueInteger"])
        return number, "", number
    if "valueCodeableConcept" in container:
        return text_of(container["valueCodeableConcept"]), "", ""
    if "valueString" in container:
        return container["valueString"], "", ""
    return "", "", ""
