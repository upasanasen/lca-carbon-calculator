# LCA Carbon Calculator (EN 15978)

> **Note:** This is the original and official repository of **lca-carbon-calculator**, created and maintained by [Upasana Sen](https://github.com/upasanasen) © 2026, MIT License. If you found this project elsewhere, please verify it links back here.

A Streamlit app for **early-stage whole-life carbon screening** of buildings,
structured by EN 15978 lifecycle modules. Enter building elements and material
quantities, pull emission factors from a live EPD database, and see global
warming potential (GWP, kg CO₂e) broken down by module and by element.

Built to the spec in [`PRD.md`](./PRD.md) (also `PRD.docx`). Standards context:
EN 15978 (building assessment) · EN 15804 (product EPDs) · ISO 14040/44 (LCA
framework).

## Live demo

<!-- DEMO_LINK
After the app is deployed on Streamlit Community Cloud (see DEPLOY.md), replace
this note with the real URL and badge. Do not commit a guessed address.

[![Open in Streamlit](https://static.streamlit.io/badges/streamlit_badge_black_white.svg)](https://YOUR-APP.streamlit.app)
-->

**Demo link: not deployed yet.** This repository does not invent a
`streamlit.app` URL. Publish the app (see [`DEPLOY.md`](./DEPLOY.md)), then paste
the real link and badge in place of this paragraph.

## What it does

- **Pure-Python calculation engine** for modules **A1–A3, A4, A5, B6, C1–C4**
  with unit reconciliation (kg ↔ m³ via density; m² via thickness or kg/m²).
- **Module D** (reuse, recovery, recycling benefits and loads) is shown on
  Results and Compare as **beyond the system boundary**. It is never added to
  the A–C or whole-life total.
- **Editable inventory** table (elements → line items) with transparent,
  per-row factor provenance, including EPD validity.
- **Factor sources**, blended with a clear trust hierarchy:
  1. **ÖKOBAUDAT (live EPD)** — primary external database, no API key.
  2. **EC3 / openEPD (optional)** — Building Transparency. Needs an API key.
     With no key the app does not call EC3.
  3. **Bundled generic seed factors** — offline fallback, *indicative only*.
  4. **Manual override** — type a value from a supplier datasheet, with a note.
  - Plus an **optional local openLCA** connector (see below).
- **Option comparison** (duplicate a design, or load the worked example, and
  compare module-by-module).
- **Exports**: line-item CSV and an EN 15978-structured HTML summary.
- **Save/load** projects as JSON.
- **Load worked example**: a small office with a concrete-frame option and a
  CLT option. Quantities are illustrative. Factors are the generic seeds.
  This is not the PRD numeric example (15,100 kg CO₂e). B6 stays 0.

## Data sources

### ÖKOBAUDAT (implemented, live)
`lca/factors/okobaudat.py` queries the German Federal **ÖKOBAUDAT** database
through its public **soda4LCA** REST API. Data is free and needs no API key, so
it works locally and on Streamlit Community Cloud. The adapter imports the
**GWP-total** indicator's **A1–A3** and **C1–C4** values and the declared unit
(kg / m² / m³ / piece). A4, A5 and B6 are intentionally **not** taken from the
EPD — the engine derives them from transport distance, wastage and operational
energy, so importing them would double-count. Module D is stored separately.

An attached EPD whose `valid_until` is before today is flagged in Inventory and
Results. If the source had no expiry and the parser fell back to the reference
year, the note is milder and is not treated as an expiry. Rows are still
included in the totals.

> The soda4LCA endpoints and field structure were confirmed against the live
> service in June 2026. APIs change — re-verify before relying on results
> externally, and check each EPD's validity date and declared unit.

### EC3 / openEPD (implemented, optional)
`lca/factors/ec3.py` can search Building Transparency's openEPD API
(`GET /v2/epds/search`, `GET /epds/{id}`, `Authorization: Bearer`). Put the key
in `EC3_API_KEY` or `OPENEPD_API_TOKEN` (environment, or
`.streamlit/secrets.toml`). Without a key, that panel explains how to set one
and the rest of the app is unchanged. Generic seeds stay the offline fallback.
Attribute EC3 records to Building Transparency. The parser was checked against
the public openEPD client and example object; a live call needs your key.

### Generic seed factors (implemented, indicative only)
`data/generic_factors.csv` ships a handful of common materials so the app runs
offline and out of the box. **These values are illustrative screening seeds for
development, not verified emission factors.** Replace them with EPD data (or a
manual override with a citation) before using any output externally. The UI
labels generic-backed rows distinctly from EPD-backed rows.

### Manual override (implemented)
Type A1–A3 / C factors directly into the inventory table and record the source
in the citation field. Rows are tagged `override`.

### openLCA (optional, local power-user path)
`lca/factors/openlca.py` can talk to a locally running **openLCA** desktop app
via its bundled IPC server (JSON-RPC on `127.0.0.1:8080`). This is an optional
extra beyond the PRD scope and only works **if** openLCA is installed on the
machine, a database has been imported, and the IPC server is started. The app's
**openLCA** tab detects this at runtime and reports what it actually finds — it
makes no assumptions about your setup. Mapping openLCA product systems into
EN 15978 module factors is database-specific and left as a follow-up.

To start the IPC server (after creating/importing a database in openLCA):

```bash
/Applications/openLCA.app/Contents/Eclipse/bin/ipc-server.sh "YOUR_DATABASE_NAME"
```

## A4 mass for area quantities

An m² line has no mass unless you set **thickness (m) and density (kg/m³)** or
**mass per area (kg/m²)**. Mass per area is used when both are set. Until one
of those is set, A4 for that row stays 0 and the results say how many rows were
omitted. Density alone does not turn an area into a mass.

## B6 grid factors

B6 stays **0** until you type a grid factor or press **Apply selected grid
preset**. Presets are official figures only, each with a data year and a
citation:

| Preset | Data year | kg CO₂e/kWh | Source |
|---|---|---|---|
| UK electricity consumed | 2025 | 0.14396 | DESNZ GHG Conversion Factors 2026, Table 9 |
| UK electricity generated | 2025 | 0.13096 | DESNZ GHG Conversion Factors 2026, Table 9 |
| Germany, with upstream | 2023 | 0.442 | UBA Climate Change 16/2026, Table 1 |
| US eGRID national output | 2023 | 0.349664 | EPA eGRID2023 revision 2, 770.884 lb CO₂e/MWh |

Nothing is chosen from the project location. Preliminary or estimated years in
those publications are not included. Details and URLs are on the preset itself.

## Run

```bash
cd "lca-carbon-calculator"
pip install -r requirements.txt
streamlit run app.py
```

## Test

```bash
cd "lca-carbon-calculator"
python3 -m unittest discover -s tests -v
```

GitHub Actions runs the same command on push and on pull requests
(`.github/workflows/tests.yml`).

Tests cover the engine (including the PRD worked example: A1–A3 12,000 + A4 500
+ A5 600 + C 2,000 = **15,100 kg CO₂e**, with module D kept outside that
total), A4 coverage for area items, EPD validity warnings, the ÖKOBAUDAT and
EC3 parsers (fixtures only — no network), the worked-example office, and the
grid presets.

## Repository layout

```
lca-carbon-calculator/
├── app.py                    # Streamlit UI
├── lca/
│   ├── engine.py             # pure calculation functions + aggregation
│   ├── models.py             # dataclasses
│   ├── inventory.py          # inventory table round-trip
│   ├── validity.py           # EPD expiry vs today
│   ├── reporting.py          # module D wording shared by the UI and HTML
│   ├── examples.py           # small-office worked example
│   ├── grid_factors.py       # dated official B6 presets
│   ├── persistence.py        # JSON project save/load
│   └── factors/
│       ├── base.py           # adapter interface
│       ├── generic.py        # bundled indicative seed factors
│       ├── okobaudat.py      # ÖKOBAUDAT / soda4LCA
│       ├── ec3.py            # optional EC3 / openEPD
│       └── openlca.py        # optional local openLCA IPC
├── data/generic_factors.csv  # indicative seed factors (NOT verified)
├── tests/
├── .github/workflows/tests.yml
├── requirements.txt
├── PRD.md / PRD.docx
├── DEPLOY.md
└── README.md
```

`setup-git.sh` is retired. It used to delete `.git`. Running it now only
prints a warning and exits.

## Data-quality & honesty notes

- Generic seed factors are **indicative only** — never present them as verified.
- ÖKOBAUDAT and EC3 results carry the source dataset's id and indicator in the
  citation; confirm the EPD's validity date and declared unit. Expired datasets
  are warned and still counted.
- The grid factor (B6) stays 0 until you enter one or apply a cited preset.
  Transport (A4) uses the editable distance and the engine's mode factors.
- Module D can be negative. That benefit is not subtracted from the total.
- This is a **screening** tool for early-design decisions, not a verified
  EN 15978 assessment for certification or regulatory filing.
