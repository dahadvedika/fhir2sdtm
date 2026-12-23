# Design notes

These notes explain how fhir2sdtm is put together and why. For how to run it,
see the [README](../README.md).

## The problem

You have patient data in FHIR and you need it in SDTM. FHIR moves data between
healthcare systems in real time. SDTM organizes finished research data into fixed
domains for regulatory review. The two were built for different jobs, so they
organize information in incompatible ways.

Four things make the conversion hard:

1. **Structure.** One FHIR resource, Observation, has to be split across many
   SDTM domains. SDTM IG 3.3 defines 28 Findings domains, and they all collapse
   into this one resource.
2. **Terminology.** FHIR data uses LOINC, SNOMED CT, and RxNorm. SDTM expects
   CDISC Controlled Terminology, MedDRA, and WHO Drug.
3. **Data quality.** EHR data was collected to care for patients, not to answer a
   research question. Values are missing, formats vary, and units differ.
4. **Process.** A submission needs to show where every value came from, and
   21 CFR Part 11 expects audit trails.

The HL7 and CDISC joint mapping guide says which FHIR element lines up with
which SDTM variable. It does not say how to run that mapping at scale.

## This solution

A pipeline that converts FHIR R4 Bundles into SDTM datasets for retrospective
observational studies, tested on synthetic Synthea data.

```
Bundles -> Extract -> Route -> Map -> Write
                        |               |
                 routing.csv      datasets, trace log,
                                  validation report
```

| FHIR resource | SDTM domain |
| --- | --- |
| Patient | DM |
| Observation (vital signs) | VS |
| Observation (labs) | LB |
| MedicationRequest | CM |
| Condition | MH |

### 1. Extract

Read every `.json` Bundle in a folder and keep Patient, Observation,
MedicationRequest, and Condition resources. Medication resources are read too,
only to resolve `medicationReference` on a MedicationRequest.

### 2. Route

Every Observation is checked against a routing table that maps a LOINC code to an
SDTM domain, test code, and test name. The table is a CSV file, so adding a test
means adding a row.

LOINC is the most reliable signal available. FHIR has no field that says which
SDTM domain an Observation belongs to, and categories are often blank or
inconsistent.

An Observation that carries `component` entries, such as a blood pressure panel,
is split first. Each component is routed on its own code.

Observations with no route are counted and reported, never silently dropped.

### 3. Map

Each domain has its own mapper. A mapper renames fields, recodes values to CDISC
terms (for example, FHIR `male` becomes SDTM `M`), and builds derived variables
such as USUBJID, AGE, study days, and `--SEQ`. The variable-by-variable rules are
in the [README](../README.md#mapping-reference).

### 4. Write

Write one CSV per domain, plus:

- `trace_log.csv`, one row per output record with its source resource and the
  rules applied
- `validation.csv`, from a small set of conformance checks
- `unrouted_codes.csv`, the Observation codes that had no route

## Decisions and why

**Route on LOINC, in a config file.** Keeping the table outside the code makes the
pipeline easy to extend and easy to review. A clinical data manager can read a CSV.

**Observational studies only.** Interventional trials depend on randomization and
first-dose dates that do not exist in EHR data. In observational studies the
CDISC guide allows RFSTDTC to be the first diagnosis or first treatment date. The
pipeline uses the earlier of the two for each patient.

**Keep the source codes for now.** The SNOMED code goes in MHDECOD and the RxNorm
code goes in CMDECOD, with the original text in MHTERM and CMTRT. This is
acceptable for observational work when the original coding is retained. A real
MedDRA or WHO Drug translation needs licensed dictionaries and a crosswalk such
as UMLS, which adds complexity and room for error.

**Leave out VISITNUM and EPOCH.** Routine care has no visit schedule and EPOCH is
a protocol concept. Inventing values would mean assumptions that are hard to
defend.

**Write the trace log from the start.** Provenance is expected in real-world data
studies, and it is the audit trail for Part 11. It also separates two kinds of
problem: bad source data and a bad mapping.

**No dependencies.** The package uses only the Python standard library. Anyone can
read the code, install it in seconds, and see exactly what each step does.

## What changed from the original design

The design in the course paper was the starting point. Building it showed a few
gaps, so the code differs in these ways:

| Original design | In the code | Why |
| --- | --- | --- |
| 7 routed tests | 29 routed tests | The 7 left most Synthea vitals and labs unrouted. The 22 extra rows are marked `added` |
| Observations routed whole | Panels split into components | Blood pressure is a panel with systolic and diastolic components |
| Read from a FHIR R4 server | Read Bundle files | Simpler to run and test. Server extraction is not built |
| Four resource types | Plus Medication, read only to resolve references | Synthea sometimes writes `medicationReference` instead of an inline medication |
| Not specified | ARMCD `NOTASSGN`, ARM `Not Assigned` | DM requires arm variables and observational data has no arm |
| Not specified | SITEID from `--siteid` | DM requires SITEID |
| Not specified | `--STRESC/N/U` copied from the original result | Keeps the variables populated until unit conversion exists |
| Data quality via format checks | A separate `validation.csv` | Gives a reviewer something to read |

Building against real Synthea output also found a bug the hand-built tests would
not have: some MedicationRequests had an empty medication name because the
medication lived in a separate Medication resource. That is now handled and
covered by a test.

## Data quality

The FDA's 2024 guidance on real-world data names three dimensions: completeness,
conformance, and plausibility.

- **Completeness** is reported as warnings when RACE, ETHNIC, COUNTRY, or RFSTDTC
  cannot be filled, and when a VS or LB record has no result.
- **Conformance** is handled in the mappers (ISO 8601 dates, CDISC terms for SEX,
  RACE, and ETHNIC) and checked in `validation.csv`.
- **Plausibility** is not built. The trace log lets a reviewer follow an odd value
  back to its source, but there are no range checks yet.

## Limitations

- Routing only works for Observations with LOINC codes. Local or missing codes
  need a fallback, such as text matching or a manual review queue.
- No SNOMED to MedDRA or RxNorm to WHO Drug translation.
- No unit conversion, so standardized results equal original results.
- Synthea data is cleaner than real EHR data. The pipeline has not been run on
  real records.
- No AE, EX, or trial design datasets (TS, TA, TE), no define.xml, and no SAS
  transport output. This is not a submission package.
- The output has not been checked in Pinnacle 21.
- Real patient data would also need consent handling and SMART on FHIR
  authorization. Synthetic data avoids both.
- The routing rows marked `added` should be checked against current CDISC
  controlled terminology.

## What's next

1. Read from a FHIR R4 server.
2. Check output in Pinnacle 21 and fix what it finds.
3. SAS transport (XPT) output.
4. Unit conversion for standardized results.
5. A routing fallback for local codes.
6. AE and EX domains.
7. Range checks for plausibility.

## Inspiration

- HL7 and CDISC, [FHIR to CDISC Joint Mapping Implementation Guide v1.0](https://build.fhir.org/ig/HL7/fhir-cdisc-mapping/)
- Zopf, Abolafia, and Reddy, [Use of FHIR in the generation of real world evidence](https://www.cdisc.org/kb/articles/use-fast-healthcare-interoperability-resources-fhir-generation-real-world-evidence-rwe), CDISC Knowledge Base (2018)
- PHUSE, [FHIR to OMOP to SDTM: a mock Alzheimer's disease regulatory submission pipeline](https://phuse.s3.eu-central-1.amazonaws.com/Archive/2024/Connect/EU/Strasbourg/PAP_RE04.pdf) (2024)
