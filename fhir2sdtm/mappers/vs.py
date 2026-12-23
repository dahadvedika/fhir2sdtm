"""VS (Vital Signs) from Observation."""

from . import findings

DOMAIN = "VS"
COLUMNS = findings.columns(DOMAIN)


def build(routed, ctx):
    return findings.build(DOMAIN, routed, ctx)
