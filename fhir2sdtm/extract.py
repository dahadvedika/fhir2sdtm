"""Stage 1: read FHIR R4 Bundle files and collect the resources we use."""

import json
from collections import Counter
from pathlib import Path

# Medication is read only to resolve MedicationRequest.medicationReference.
RESOURCE_TYPES = ("Patient", "Observation", "MedicationRequest", "Condition", "Medication")


class Resources:
    def __init__(self):
        self.by_type = {name: [] for name in RESOURCE_TYPES}
        self.files = 0
        self.seen = Counter()

    def __getitem__(self, name):
        return self.by_type[name]


def _bundle_files(path):
    path = Path(path)
    if path.is_dir():
        return sorted(path.glob("*.json"))
    return [path]


def load(path):
    """Read one Bundle file, or every .json Bundle in a folder."""
    resources = Resources()
    files = _bundle_files(path)
    if not files:
        raise FileNotFoundError(f"No .json files found in {path}")
    for file in files:
        with open(file, encoding="utf-8") as handle:
            bundle = json.load(handle)
        if bundle.get("resourceType") != "Bundle":
            raise ValueError(f"{file} is not a FHIR Bundle")
        resources.files += 1
        for entry in bundle.get("entry", []):
            resource = entry.get("resource") or {}
            kind = resource.get("resourceType")
            resources.seen[kind] += 1
            if kind in resources.by_type:
                resources.by_type[kind].append(resource)
    return resources
