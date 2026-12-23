"""Stage 2: send each Observation to the right SDTM domain by LOINC code.

FHIR has one Observation resource for vitals, labs, and everything else. Nothing
in the resource says which SDTM domain it belongs to, so the lookup table lives
in a CSV file. Supporting a new test means adding a row.
"""

import csv
from collections import namedtuple
from pathlib import Path

from .fhir import LOINC, coding_for

DEFAULT_ROUTING = Path(__file__).parent / "config" / "routing.csv"
DOMAINS = {"VS", "LB"}

Route = namedtuple("Route", "loinc description domain testcd test origin")
Item = namedtuple("Item", "code display container component")


class RoutingError(ValueError):
    pass


class Router:
    def __init__(self, routes):
        self._routes = {}
        for route in routes:
            if route.domain not in DOMAINS:
                raise RoutingError(f"{route.loinc}: domain must be one of {sorted(DOMAINS)}")
            if not route.testcd or len(route.testcd) > 8:
                raise RoutingError(f"{route.loinc}: TESTCD must be 1 to 8 characters")
            if route.loinc in self._routes:
                raise RoutingError(f"{route.loinc}: listed twice")
            self._routes[route.loinc] = route

    @classmethod
    def from_csv(cls, path=None):
        with open(path or DEFAULT_ROUTING, newline="", encoding="utf-8") as handle:
            rows = csv.DictReader(handle)
            return cls(
                Route(
                    r["loinc"].strip(),
                    r["description"].strip(),
                    r["domain"].strip().upper(),
                    r["testcd"].strip().upper(),
                    r["test"].strip(),
                    (r.get("origin") or "").strip(),
                )
                for r in rows
            )

    def route(self, loinc):
        return self._routes.get(loinc)

    def __len__(self):
        return len(self._routes)


def observation_items(observation):
    """The measurements inside one Observation.

    A panel such as blood pressure carries its results in component[]. Each
    component is routed on its own code. Otherwise the Observation itself is
    the single measurement.
    """
    components = observation.get("component") or []
    if components:
        for component in components:
            coding = coding_for(component.get("code"), LOINC)
            if coding:
                yield Item(coding["code"], coding.get("display", ""), component, True)
        return
    coding = coding_for(observation.get("code"), LOINC)
    if coding:
        yield Item(coding["code"], coding.get("display", ""), observation, False)
    else:
        yield Item("", "", observation, False)
