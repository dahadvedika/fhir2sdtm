"""Run the whole pipeline: extract, route, map, trace, validate, write."""

from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from . import extract, trace, validate, writer
from .dates import to_dtc
from .fhir import ref_id, text_of
from .mappers import cm, dm, lb, mh, vs
from .mappers.common import Context
from .routing import Router, observation_items

DOMAIN_MODULES = {"DM": dm, "VS": vs, "LB": lb, "CM": cm, "MH": mh}


@dataclass
class Summary:
    files: int = 0
    resources: dict = field(default_factory=dict)
    records: dict = field(default_factory=dict)
    unrouted: int = 0
    unrouted_codes: int = 0
    orphans: int = 0
    issues: Counter = field(default_factory=Counter)
    output: str = ""


def _patient_of(resource):
    return ref_id(resource.get("subject", {}).get("reference"))


def derive_rfstdtc(conditions, requests):
    """Reference start date: the first diagnosis or first treatment date.

    This follows the CDISC convention for observational studies, where there is
    no randomization or first-dose date to anchor on.
    """
    dates = {}
    for condition in conditions:
        start = to_dtc(condition.get("onsetDateTime") or condition.get("onsetPeriod", {}).get("start"))
        if start:
            pid = _patient_of(condition)
            dates[pid] = min(start, dates.get(pid, start))
    for request in requests:
        start = to_dtc(request.get("authoredOn"))
        if start:
            pid = _patient_of(request)
            dates[pid] = min(start, dates.get(pid, start))
    return dates


def run(input_path, output_dir, studyid="STUDY01", siteid="SITE01",
        routing_path=None, disorders_only=False, processed_at=None):
    processed_at = processed_at or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    output_dir = Path(output_dir)
    summary = Summary(output=str(output_dir))

    # Stage 1: extract
    resources = extract.load(input_path)
    summary.files = resources.files
    summary.resources = {k: len(v) for k, v in resources.by_type.items()}

    patients = resources["Patient"]
    known = {p.get("id") for p in patients}
    conditions = resources["Condition"]
    if disorders_only:
        conditions = [c for c in conditions if text_of(c.get("code")).endswith("(disorder)")]

    def belongs(resource):
        if _patient_of(resource) in known:
            return True
        summary.orphans += 1
        return False

    observations = [o for o in resources["Observation"] if belongs(o)]
    requests = [r for r in resources["MedicationRequest"] if belongs(r)]
    conditions = [c for c in conditions if belongs(c)]

    ctx = Context(studyid, siteid, processed_at, derive_rfstdtc(conditions, requests))

    # Stage 2: route observations
    router = Router.from_csv(routing_path)
    routed = {"VS": [], "LB": []}
    unrouted = Counter()
    for observation in observations:
        for item in observation_items(observation):
            route = router.route(item.code) if item.code else None
            if route:
                routed[route.domain].append((observation, item, route))
            else:
                label = item.display or text_of(item.container.get("code"))
                unrouted[(item.code, label)] += 1

    # Stage 3: map
    outs = {
        "DM": dm.build(patients, ctx),
        "VS": vs.build(routed["VS"], ctx),
        "LB": lb.build(routed["LB"], ctx),
        "CM": cm.build(requests, ctx, {m.get("id"): m for m in resources["Medication"]}),
        "MH": mh.build(conditions, ctx),
    }

    # Stage 4: write datasets, trace log, and reports
    all_outs, issues = [], []
    for domain, domain_outs in outs.items():
        module = DOMAIN_MODULES[domain]
        writer.write_csv(output_dir / f"{domain}.csv", module.COLUMNS, [o.row for o in domain_outs])
        summary.records[domain] = len(domain_outs)
        all_outs.extend(domain_outs)
        issues.extend(validate.check(domain, domain_outs))

    writer.write_csv(output_dir / "trace_log.csv", trace.COLUMNS, trace.rows(all_outs, processed_at))
    writer.write_csv(output_dir / "validation.csv", validate.COLUMNS, issues)
    writer.write_csv(
        output_dir / "unrouted_codes.csv",
        ["loinc", "description", "count"],
        [
            {"loinc": code, "description": label, "count": n}
            for (code, label), n in sorted(unrouted.items(), key=lambda kv: -kv[1])
        ],
    )

    summary.unrouted = sum(unrouted.values())
    summary.unrouted_codes = len(unrouted)
    summary.issues = Counter(i["severity"] for i in issues)
    return summary
