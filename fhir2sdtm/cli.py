import argparse
import sys

from . import __version__, pipeline


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="fhir2sdtm",
        description="Convert FHIR R4 Bundles into SDTM datasets (DM, VS, LB, CM, MH).",
    )
    parser.add_argument("input", help="a FHIR Bundle .json file, or a folder of them")
    parser.add_argument("-o", "--output", default="sdtm_out", help="output folder (default: sdtm_out)")
    parser.add_argument("--studyid", default="STUDY01", help="value for STUDYID (default: STUDY01)")
    parser.add_argument("--siteid", default="SITE01", help="value for SITEID (default: SITE01)")
    parser.add_argument("--routing", help="LOINC routing CSV (default: the one shipped with the package)")
    parser.add_argument(
        "--disorders-only",
        action="store_true",
        help="keep only Conditions whose text ends in '(disorder)', which drops findings such as education level",
    )
    parser.add_argument("--version", action="version", version=f"fhir2sdtm {__version__}")
    args = parser.parse_args(argv)

    try:
        summary = pipeline.run(
            args.input, args.output, studyid=args.studyid, siteid=args.siteid,
            routing_path=args.routing, disorders_only=args.disorders_only,
        )
    except (FileNotFoundError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1

    read = ", ".join(f"{n} {name}" for name, n in summary.resources.items())
    print(f"Read {summary.files} bundle(s): {read}")
    print("Records written: " + ", ".join(f"{d} {n}" for d, n in summary.records.items()))
    print(f"Observations not routed: {summary.unrouted} across {summary.unrouted_codes} codes (unrouted_codes.csv)")
    if summary.orphans:
        print(f"Skipped {summary.orphans} resource(s) whose patient is not in the input")
    errors, warnings = summary.issues["ERROR"], summary.issues["WARNING"]
    print(f"Validation: {errors} error(s), {warnings} warning(s) (validation.csv)")
    print(f"Output folder: {summary.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
