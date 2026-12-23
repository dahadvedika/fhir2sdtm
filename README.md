<h1 align="center">
  fhir2sdtm
</h1>
<p align="center" style="font-size: 1.2rem;">Turn FHIR R4 patient data into SDTM datasets: DM, VS, LB, CM, and MH.</p>

> [Read the design doc](docs/DESIGN.md) | [See example output](#examples)

<hr />

[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue.svg?style=flat-square)](pyproject.toml)
[![Dependencies: none](https://img.shields.io/badge/dependencies-none-brightgreen.svg?style=flat-square)](pyproject.toml)

## The problem

You have patient data in FHIR and you need it in SDTM. Hospitals and EHR
systems exchange data as FHIR. The FDA expects study data as CDISC SDTM. The two
standards organize information in different ways, and the 2021 HL7 and CDISC
[joint mapping guide][mapping-guide] describes how they line up in words, not in
code.

The hard part is the Observation resource. In FHIR, a body weight, a glucose
result, and a smoking status are all Observations. In SDTM they belong in
different domains, and nothing in the Observation says which one. On top of that,
the two worlds use different terminologies, EHR data was not collected for
research, and a submission needs to show where every value came from.

Today most teams solve this with one-off scripts or commercial platforms. In
2018, a [CDISC pilot][zopf] mapped Synthea data by hand and recommended
publishing template code. I could not find an open-source Python implementation
that does.

## This solution

fhir2sdtm is a small Python package with no dependencies. It reads FHIR R4
Bundles and writes one CSV per SDTM domain, plus a log of where every record
came from.

1. **Extract.** Read Patient, Observation, MedicationRequest, and Condition
   resources from Bundle files.
2. **Route.** Send each Observation to VS or LB by looking up its LOINC code in
   a [routing table](#routing).
3. **Map.** Each domain has its own mapper that renames fields, recodes values,
   and builds derived variables such as AGE and USUBJID.
4. **Write.** Save the datasets, a [traceability log](#traceability-log), a
   [validation report](#validation), and a list of Observations that could not
   be routed.

The routing table is a CSV file. Supporting a new lab test means adding a row.
No code changes.

This is version 0.1, a proof of concept built and tested on synthetic
[Synthea][synthea] data. It targets retrospective observational studies. It does
not produce a submission package. See the [FAQ](#faq) for what it leaves out
and why.

> NOTE: Reading from a live FHIR server is not built yet. The package reads
> Bundle files.

## Table of Contents

- [Installation](#installation)
- [Usage](#usage)
- [Command line options](#command-line-options)
- [Output files](#output-files)
- [Routing](#routing)
- [Mapping reference](#mapping-reference)
  - [DM](#dm)
  - [VS and LB](#vs-and-lb)
  - [CM](#cm)
  - [MH](#mh)
- [Traceability log](#traceability-log)
- [Validation](#validation)
- [Examples](#examples)
- [FAQ](#faq)
- [Inspiration](#inspiration)
- [Other solutions](#other-solutions)

## Installation

You need Python 3.9 or later. There are no other dependencies.

```
git clone https://github.com/<your-username>/fhir2sdtm.git
cd fhir2sdtm
pip install -e .
```

To run the tests:

```
pip install -e ".[dev]"
pytest
```

## Usage

Try it on the sample bundle that ships with the repo:

```
fhir2sdtm examples/sample_bundle.json -o sdtm_out
```

```
Read 1 bundle(s): 2 Patient, 7 Observation, 2 MedicationRequest, 3 Condition, 1 Medication
Records written: DM 2, VS 4, LB 1, CM 2, MH 3
Observations not routed: 2 across 2 codes (unrouted_codes.csv)
Skipped 1 resource(s) whose patient is not in the input
Validation: 0 error(s), 4 warning(s) (validation.csv)
Output folder: sdtm_out
```

To run it on more realistic data, generate patients with
[Synthea][synthea] and point fhir2sdtm at the output folder:

```
java -jar synthea-with-dependencies.jar -p 10 Massachusetts
fhir2sdtm output/fhir -o sdtm_out --disorders-only
```

`input` can be a single Bundle file or a folder of them.

## Command line options

| Option | Default | What it does |
| --- | --- | --- |
| `input` | required | A FHIR Bundle `.json` file, or a folder of them |
| `-o`, `--output` | `sdtm_out` | Output folder |
| `--studyid` | `STUDY01` | Value for STUDYID. USUBJID is STUDYID, a dash, and the Patient id |
| `--siteid` | `SITE01` | Value for SITEID |
| `--routing` | built-in table | Path to your own routing CSV |
| `--disorders-only` | off | Keep only Conditions whose text ends in `(disorder)`. See the [FAQ](#faq) |

## Output files

| File | Contents |
| --- | --- |
| `DM.csv`, `VS.csv`, `LB.csv`, `CM.csv`, `MH.csv` | The SDTM datasets |
| `trace_log.csv` | One row per SDTM record, pointing back to its source |
| `validation.csv` | Errors and warnings from the built-in checks |
| `unrouted_codes.csv` | Observation codes with no route, and how often each appeared |

## Routing

The router reads the LOINC code on each Observation and looks it up in
[`fhir2sdtm/config/routing.csv`](fhir2sdtm/config/routing.csv):

```
loinc,description,domain,testcd,test,origin
29463-7,Body Weight,VS,WEIGHT,Weight,paper
2339-0,Glucose in Blood,LB,GLUC,Glucose,paper
4548-4,Hemoglobin A1c in Blood,LB,HBA1C,Hemoglobin A1C,paper
```

| Column | Meaning |
| --- | --- |
| `loinc` | LOINC code to match |
| `description` | Free text for people reading the file |
| `domain` | `VS` or `LB` |
| `testcd` | SDTM test code, 8 characters or fewer |
| `test` | SDTM test name |
| `origin` | `paper` for the 7 tests in the original design, `added` for the rest |

The table ships with 29 tests: 9 vital signs and 20 labs. Seven come from the
original design. The other 22 are common Synthea vitals and labs that I added.
Check the `added` rows against the current CDISC controlled terminology before
you rely on them.

To support another test, add a row to a copy of the file and pass it with
`--routing`. The router stops with an error if a domain is not `VS` or `LB`, a
test code is longer than 8 characters, or a LOINC code is listed twice.

**Panels.** An Observation with `component` entries, such as a blood pressure
panel, is split. Each component is routed by its own code, so one panel becomes
one SYSBP record and one DIABP record.

**Observations with no route.** Anything without a matching LOINC code, such as
surveys, smoking status, or a local code, is not written to any domain. It is
counted in `unrouted_codes.csv` so you can see exactly what was left out.

## Mapping reference

### DM

From `Patient`. One record per patient.

| Variable | Source and rule |
| --- | --- |
| STUDYID | `--studyid` |
| USUBJID | STUDYID, a dash, and `Patient.id` |
| SUBJID | `Patient.id` |
| RFSTDTC | Earliest Condition onset or MedicationRequest `authoredOn` for the patient |
| SITEID | `--siteid` |
| BRTHDTC | `Patient.birthDate` |
| AGE, AGEU | Whole years from birth date to RFSTDTC, and `YEARS` |
| SEX | male to M, female to F, other to UNDIFFERENTIATED, unknown to U |
| RACE, ETHNIC | US Core race and ethnicity extensions, upper-cased. Blank if the value is not in the CDISC list |
| ARMCD, ARM | `NOTASSGN` and `Not Assigned`. Observational data has no trial arm |
| COUNTRY | `Patient.address.country`, as an ISO 3166 alpha-3 code. Two-letter codes are converted for US, CA, GB, IN, and IE. Others are left blank |
| DTHFL, DTHDTC | `Patient.deceasedDateTime` or `deceasedBoolean` |

### VS and LB

From `Observation`, one record per measurement.

| Variable | Source and rule |
| --- | --- |
| USUBJID | STUDYID, a dash, and the id in `Observation.subject` |
| --TESTCD, --TEST | From the routing table |
| --ORRES, --ORRESU | `valueQuantity` value and unit. Also reads `valueInteger`, `valueString`, and the text of `valueCodeableConcept` |
| --STRESC, --STRESN, --STRESU | Copied from the original result. There is no unit conversion yet |
| --DTC | `effectiveDateTime` or `effectivePeriod.start`, in ISO 8601 with the time zone dropped |
| --DY | Study day relative to RFSTDTC. Day 1 is the reference date, and there is no day 0 |
| --SEQ | Numbered per subject by date |

### CM

From `MedicationRequest`. If the request uses `medicationReference`, the package
looks up the `Medication` resource in the same input.

| Variable | Source and rule |
| --- | --- |
| CMTRT | Medication text as written |
| CMDECOD | The RxNorm code. This is not a WHO Drug term. See the [FAQ](#faq) |
| CMSTDTC | `authoredOn` |
| CMENDTC | `dispenseRequest.validityPeriod.end` |
| CMSTDY, CMENDY | Study days relative to RFSTDTC |
| CMDOSE, CMDOSU | First `dosageInstruction.doseAndRate.doseQuantity`, if present |

### MH

From `Condition`.

| Variable | Source and rule |
| --- | --- |
| MHTERM | Condition text as written |
| MHDECOD | The SNOMED CT code, or the first available code if there is no SNOMED coding. This is not a MedDRA term. See the [FAQ](#faq) |
| MHSTDTC | `onsetDateTime` or `onsetPeriod.start` |
| MHENDTC | `abatementDateTime` or `abatementPeriod.end` |
| MHSTDY, MHENDY | Study days relative to RFSTDTC |

**Left out on purpose:** VISITNUM and EPOCH, because routine care has no visit
schedule or trial epochs. Also not mapped yet: CMDOSFRQ, CMROUTE, LBNRIND,
reference ranges, and unit conversion.

## Traceability log

`trace_log.csv` has one row for every record in every dataset.

| Column | Meaning |
| --- | --- |
| `domain`, `seq`, `usubjid` | Which SDTM record this row describes |
| `source_resource_type`, `source_resource_id` | The FHIR resource it came from |
| `rules_applied` | The routing and mapping rules used, separated by semicolons |
| `processed_at` | UTC time of the run |

If a value looks wrong in an SDTM dataset, find its row in the log, then open the
source resource. You can tell whether the problem is in the source data or in the
mapping.

```
VS,1,STUDY01-123,Observation,o1,"route:LOINC 29463-7->VS/WEIGHT; usubjid:STUDYID-Patient.id; result:copied as collected (no unit conversion); dtc:ISO 8601, time zone dropped; dy:from RFSTDTC",2026-01-01T00:00:00Z
```

## Validation

`validation.csv` lists problems the pipeline can create or detect. It is not a
replacement for Pinnacle 21.

| Check | Severity |
| --- | --- |
| A required variable is empty | Error |
| A `--DTC` value is not ISO 8601 | Error |
| `--TESTCD` is longer than 8 characters | Error |
| `--SEQ` is not unique within a subject | Error |
| SEX is not in the CDISC list | Error |
| RFSTDTC could not be derived | Warning |
| RACE, ETHNIC, or COUNTRY is missing in the source | Warning |
| A VS or LB record has no result value | Warning |

## Examples

**One weight Observation, start to finish**

| FHIR | SDTM |
| --- | --- |
| `code` = 29463-7 | VSTESTCD = WEIGHT, VSTEST = Weight |
| `valueQuantity` = 82 kg | VSORRES = 82, VSORRESU = kg |
| `effectiveDateTime` = 2024-03-15T10:30:00Z | VSDTC = 2024-03-15T10:30:00 |
| `subject` = Patient/123 | USUBJID = STUDY01-123 |

**Six Synthea patients**

```
fhir2sdtm output/fhir -o sdtm_out --disorders-only
```

```
Read 6 bundle(s): 6 Patient, 1260 Observation, 131 MedicationRequest, 193 Condition, 16 Medication
Records written: DM 6, VS 445, LB 419, CM 131, MH 70
Observations not routed: 1421 across 65 codes (unrouted_codes.csv)
Validation: 0 error(s), 0 warning(s) (validation.csv)
```

Most of the unrouted Observations are surveys, social history, and smoking
status. The most common unrouted codes are listed in `unrouted_codes.csv`, so you
can decide which ones deserve a row in the routing table.

## FAQ

<details>

<summary>
  Can I submit this output to the FDA?
</summary>

No. This is a proof of concept. It does not produce define.xml, annotated CRFs,
trial design datasets (TS, TA, TE), or the AE and EX domains, and the output has
not been checked in Pinnacle 21. It writes CSV, not SAS transport files.

</details>

<details>

<summary>
  Why is MHDECOD a SNOMED code and not a MedDRA term?
</summary>

SDTM expects MedDRA for medical history and WHO Drug for medications. FHIR data
uses SNOMED CT, ICD-10, and RxNorm. Translating between them needs licensed
dictionaries and a crosswalk such as the UMLS Metathesaurus, which adds
complexity and room for error. For observational studies it is acceptable to keep
the original coding alongside the verbatim text, so that is what version 0.1
does: the source code goes in MHDECOD or CMDECOD, and the text goes in MHTERM or
CMTRT.

</details>

<details>

<summary>
  Why are VISITNUM and EPOCH missing?
</summary>

Patients in routine care visit their providers when they need to, not on a
protocol schedule, and EPOCH is a protocol concept. Inventing values would mean
making assumptions that are hard to defend. A future version could assign visits
from encounter dates and configurable windows.

</details>

<details>

<summary>
  How is RFSTDTC chosen, and what does --disorders-only do?
</summary>

Interventional trials anchor timing on randomization or first dose. Retrospective
data has neither, so fhir2sdtm follows the CDISC convention for observational
studies and uses the first diagnosis or first treatment date.

The catch is that FHIR Conditions include things that are not diseases. Synthea,
for example, records education level and employment status as Conditions. With
`--disorders-only`, only Conditions whose text ends in `(disorder)` are written
to MH and used to derive RFSTDTC.

</details>

<details>

<summary>
  What if my data does not use LOINC codes?
</summary>

Those Observations are not routed. They are listed in `unrouted_codes.csv`. Local
or missing codes need a fallback such as text matching or a manual review queue,
which is not built yet.

</details>

<details>

<summary>
  Why are the standardized results the same as the original results?
</summary>

Unit conversion is not implemented. --STRESC, --STRESN, and --STRESU are copied
from the original result so the variables are populated, but they are not
standardized.

</details>

## Inspiration

This started as a project for HINF 6355, Interoperability through Key Healthcare
Standards, at Northeastern University.

The mappings follow the [FHIR to CDISC Joint Mapping Implementation
Guide][mapping-guide] from HL7 and CDISC. The starting routing table comes from
the LOINC correspondences in [Zopf, Abolafia, and Reddy (2018)][zopf], who mapped
FHIR to SDTM by hand and recommended publishing automated template code. A 2024
[PHUSE paper][phuse] showed a FHIR to OMOP to SDTM pipeline for a mock
submission and noted that open-source tooling and end-to-end traceability were
missing.

## Other Solutions

These tools work at a different point in the process. fhir2sdtm covers the
retrospective transformation of FHIR data into SDTM.

- Flatiron Health's EHR-to-EDC workflow and the SMART on FHIR based Clinical Pipe
  move prospective trial data from the EHR into an EDC system. Their output is
  EDC data, not SDTM.
- The PHUSE FHIR to OMOP to SDTM pipeline is a proof of concept for a mock
  Alzheimer's disease submission.

[mapping-guide]: https://build.fhir.org/ig/HL7/fhir-cdisc-mapping/
[zopf]: https://www.cdisc.org/kb/articles/use-fast-healthcare-interoperability-resources-fhir-generation-real-world-evidence-rwe
[phuse]: https://phuse.s3.eu-central-1.amazonaws.com/Archive/2024/Connect/EU/Strasbourg/PAP_RE04.pdf
[synthea]: https://github.com/synthetichealth/synthea
