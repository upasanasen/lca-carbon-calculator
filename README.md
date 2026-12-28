# FOOTE — Footprint Operations, Outputs & Total Emissions Calculator

Early-stage whole-life carbon screening for buildings, in the browser.

Built by **[Upasana Sen](https://github.com/upasanasen)**.

## Live demo

[![Open in Streamlit](https://static.streamlit.io/badges/streamlit_badge_black_white.svg)](https://lca-carbon-calculator-ech4xvcsphxbkubd4qynee.streamlit.app/)

**[Open the live app](https://lca-carbon-calculator-ech4xvcsphxbkubd4qynee.streamlit.app/)**

If the app has been idle, the first visit may show a "wake up" button and take about a minute to load.

The repository stays private. The hosted app is the public link.

## The problem

Embodied carbon is fixed early, when the design is still a rough list of quantities, and measured late, when the structure is already chosen. This tool is a screening pass for that early moment: a bill of quantities in, global warming potential out, split by lifecycle module so two design options can be compared in one sitting.

It is a screening aid for design conversations. It is not a certified EN 15978 assessment.

## What you can do

- Start from a **1,000 m² office** example (concrete frame, and a CLT alternative). Results are on screen without typing. **Load example project** in the sidebar puts that example back.
- Edit quantities, wastage, transport distance, and — for m² items — thickness or kg/m² so transport has a mass.
- Search **ÖKOBAUDAT** (no API key) or attach a manual factor. **EC3 / openEPD** is optional: with no API key it shows a short note and the rest of the app keeps working.
- Compare two options module by module.
- Export a line-item CSV and an HTML summary.
- See **module D** (benefits and loads beyond the system boundary) on its own line. It is never added to the A–C total, even when the value is negative.

## Standards and data

| Topic | What this app uses |
|---|---|
| Building assessment | EN 15978 modules **A1–A3, A4, A5, B6, C1–C4** in the total. **Module D** reported separately. |
| Product data | EN 15804-style EPDs. ÖKOBAUDAT via the public soda4LCA API (no key). Optional EC3 / openEPD (Building Transparency) when an API key is set. |
| Offline fallback | Eight indicative generic seed factors in `data/generic_factors.csv`. Labelled as screening seeds, not verified EPDs. |
| Operational energy (B6) | Stays **0** until you type a factor or apply a preset. Presets are published figures only. |
| UK electricity, data year 2025 | 0.14396 kg CO₂e/kWh consumed, and 0.13096 kg CO₂e/kWh generated. DESNZ GHG Conversion Factors 2026, Table 9. |
| Germany electricity, data year 2023 | 0.442 kg CO₂e/kWh, with upstream. Umweltbundesamt, Climate Change 16/2026. |
| United States electricity, data year 2023 | EPA eGRID2023 revision 2 national output, 770.884 lb CO₂e/MWh, converted with 1 lb = 0.45359237 kg. |

Citations and URLs for the grid presets are in `lca/grid_factors.py` and in the app when you select a preset. Nothing is applied until you press **Apply selected grid preset**.

## Screenshots

The 1,000 m² office example on first load. Generic seed factors. B6 is 0.

![Results for the concrete-frame office example](docs/results.png)

Compare against the CLT frame. Module D is labelled as beyond the system boundary and is not part of the delta.

![Compare the concrete and CLT options](docs/compare.png)

Inventory for the same example, including the glazing row entered in m².

![Inventory of the worked example](docs/inventory.png)

## Skills demonstrated

- **Product thinking.** Scope, non-goals, and personas are written down in [`PRD.md`](./PRD.md). The calculator ships the screening workflow and leaves certification, BIM import, and modules B1–B5 and B7 out.
- **LCA methodology.** A pure-Python engine applies EN 15978 module math, keeps module D outside the total, warns on expired EPDs, and refuses to invent a grid factor.
- **Python and Streamlit.** The engine and the UI are separate. Factor sources sit behind one adapter interface (generic seeds, ÖKOBAUDAT, optional EC3, optional local openLCA).
- **Testing and CI.** `python -m unittest discover -s tests` covers the engine, including the documented 15,100 kg CO₂e worked example, plus parsers that do not touch the network. GitHub Actions runs that command on push and on pull requests (`.github/workflows/tests.yml`).

## Run locally

Python **3.12**. Dependencies are pinned in `requirements.txt` for Streamlit Community Cloud.

```bash
pip install -r requirements.txt
streamlit run app.py
```

```bash
python -m unittest discover -s tests
```

Deploy notes, including the Community Cloud form fields, are in [`DEPLOY.md`](./DEPLOY.md).

The product spec to read is [`PRD.md`](./PRD.md). `PRD.docx` is an older export and is out of date relative to `PRD.md`.

## Layout

```
app.py                      Streamlit entrypoint (Community Cloud main file path)
lca/engine.py               A1–A3, A4, A5, B6, C1–C4, and module D kept outside the total
lca/examples.py             1,000 m² office example
lca/grid_factors.py         Dated official B6 presets
lca/factors/                Generic seeds, ÖKOBAUDAT, optional EC3, optional openLCA
data/generic_factors.csv    Indicative seeds
tests/                      unittest
.github/workflows/tests.yml CI
runtime.txt                 python-3.12
```
