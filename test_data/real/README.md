# Real test data (public documents)

Real standards and one real factory, downloaded on 2026-11-22 from official public sources, to test EcoCert AI on real documents next to the generated ones in `test_data/applications/`.

The documents are public, but they belong to their publishers (IFC, Natural Resources Wales, Heidelberg Materials UK, Royaume du Maroc). They are kept here only to test the project; the source of each file is given below.

## Functional side

### Standards

| File | What it is | Source |
|------|------------|--------|
| `../standards/2022-cement-lime-manufacturing-ehs-guidelines-en.pdf` | IFC / World Bank EHS Guidelines for Cement and Lime Manufacturing (2022): stack emission limits for NOx, SO2, dust (mg/Nm3). Published in the app as "IFC EHS Cement and Lime Manufacturing" | IFC |
| `../standards/2007-general-ehs-guidelines-air-emissions-and-ambient-air-quality-en.pdf` | IFC General EHS Guidelines: air emissions and ambient air quality. Agent 1 took the ambient air values (NOx 20, SO2 10, PM 23) instead of the stack limits | IFC |
| `standards/Maroc_decret_2-09-631_valeurs_limites_air.pdf` | Moroccan decree 2-09-631 (2010) on air emission limits from fixed sources, Bulletin Officiel 5862. **This copy holds only the first pages (title and article 1), not the limit tables**, so it cannot be used as a standard yet. Morocco has no cement-specific order | [FAOLEX](https://faolex.fao.org/docs/pdf/mor106712.pdf) |

Not included: the EU BAT conclusions for cement (decision 2013/163/EU). EUR-Lex and legislation.gov.uk block automatic downloads; download it by hand from [EUR-Lex](https://eur-lex.europa.eu/eli/dec_impl/2013/163/oj/eng/pdf) if needed.

### Factory: Padeswood Cement Works (`padeswood_cement_works/`)

Castle Cement Limited (trading as Hanson Cement / Heidelberg Materials UK), Padeswood, Mold, Flintshire, Wales, CH7 4HB. Environmental permit EPR/BL1096IB, regulated by Natural Resources Wales (NRW).

| File | EcoCert document type | What it shows |
|------|-----------------------|---------------|
| `emission_annual_report_2020.pdf` | **EMISSION** | Annual report to NRW. Kiln stack A8, 2020 annual means against the daily limits: particulates 1 (limit 10), SOx 15 (200), NOx 363 (450), TOC 11, HCl 2, CO 451, NH3 9 mg/m3. No breach. **Expected result: compliant.** |
| `emission_annual_performance_report_2015.pdf` | **EMISSION** (second case) | 2015: two NOx breaches (543 and 668 mg/Nm3 against 500), three particulate breaches on the cement mills (30.9 to 35.6 against 30), and a warning letter from NRW. **Expected result: non-compliant or needs review.** |
| `permit_EPR-BL1096IB_v013_consolidated.pdf` | **PERMIT** | Consolidated permit (variation V013, effective 19 July 2016), with the emission limit tables |
| `permit_EPR-BL1096IB_v014_variation.pdf` | PERMIT (newer variation) | Variation V014, issued 8 January 2018 |
| `permit_v014_decision_document.pdf` | (context) | NRW decision document for V014 |
| `liaison_committee_minutes_2026-03-02.pdf` | (context, closest to an inspection) | Community liaison minutes: "no regulatory inspections since the last meeting", two dust exceedances in December 2025 recorded in Compliance Assessment Report NRW0050620 |

Sources: [NRW permit decisions](https://naturalresources.wales/permits-and-permissions/permit-applications-consultations-and-decisions/final-permit-decisions-for-sites-under-industrial-emissions-directive/north-wales/padeswood-cement-works-v014/?lang=en), [Heidelberg Materials community documents](https://www.communities.heidelbergmaterials.co.uk/).

### What is missing (not public)

- **INSPECTION:** NRW inspection reports (Compliance Assessment Reports, CAR) are on the NRW public register only on request; none is downloadable. The inspection report is optional unless Agent 1 marks it as required for the standard.
- **SENSORS:** no factory publishes its daily CEMS readings. The 2020 report gives only the annual mean, the standard deviation and the monitor availability. EcoCert requires a sensor CSV, so a real request cannot be completed with public data only.

### How to test

1. Admin: Standards → create a standard with `test_data/standards/2022-cement-lime-manufacturing-ehs-guidelines-en.pdf` → Extract (Agent 1) → validate the criteria → Publish.
2. Factory: create an account "Padeswood Cement Works" (Cement, United Kingdom) → new request on that standard → upload `emission_annual_report_2020.pdf` (Emission report) and `permit_EPR-BL1096IB_v013_consolidated.pdf` (Permit).
3. Sensor logs: there is no real file (see above).

## Technical side

- Every PDF here has a text layer (checked with pdfplumber): 2 to 41 pages, 9,000 to 81,000 characters. No OCR is needed.
- Agent 2 expects a table "pollutant / value / unit". The Padeswood report puts the **limit before the annual mean** ("A8 NOx 450 363 37.6"), so this is a real test of Agent 2: it must read 363, not 450.
- Units are "mg/m3" in 2020 and "mg/Nm3" in 2015; the permit gives the reference conditions (273 K, 101.3 kPa, 10% O2, dry gas).
- The permits are long (41 pages): Agent 3 sends the whole text to the model, which is slow on CPU.
