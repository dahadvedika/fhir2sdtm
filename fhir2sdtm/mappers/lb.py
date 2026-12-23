"""LB (Laboratory Test Results) from Observation."""

from . import findings

DOMAIN = "LB"
COLUMNS = findings.columns(DOMAIN)


def build(routed, ctx):
    return findings.build(DOMAIN, routed, ctx)
