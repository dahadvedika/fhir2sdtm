"""Stage 4: the traceability log.

One row per SDTM record: where it came from and which rules touched it. If a
value looks wrong, the log shows whether the problem was in the source data or
in the mapping.
"""

COLUMNS = [
    "domain", "seq", "usubjid", "source_resource_type", "source_resource_id",
    "rules_applied", "processed_at",
]


def rows(outs, processed_at):
    for out in outs:
        yield {
            "domain": out.domain,
            "seq": out.row.get(f"{out.domain}SEQ", ""),
            "usubjid": out.row["USUBJID"],
            "source_resource_type": out.source_type,
            "source_resource_id": out.source_id,
            "rules_applied": "; ".join(out.rules),
            "processed_at": processed_at,
        }
