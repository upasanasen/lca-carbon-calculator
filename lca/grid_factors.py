"""Dated official electricity factors the user can apply to B6 explicitly.

Nothing in this module is applied automatically. B6 stays 0 until the user
enters a factor or calls `apply_grid_preset`. Every figure below is copied
from the cited publication, not estimated. Years that the source marks as
preliminary or estimated are not included.

UK — DESNZ, 2026 Government GHG Conversion Factors, methodology paper Table 9,
data year 2025 (there is no 2024 row; the 2026 edition uses 2025 data).
Published consumed total is 0.14396 kg CO2e/kWh. The rounded generation
(0.13096) and T&D (0.01299) columns are cited beside it and are not re-added,
because the published consumed total is the figure to use.

Germany — Umweltbundesamt, Climate Change 16/2026, Table 1 and Table 2, data
year 2023: direkte THG-Emissionen des Stromverbrauchs mit Vorketten,
442 g CO2e/kWh. Table 2 marks 2024 as preliminary and 2025 as estimated, so
those years are not offered. 442 g is the CO2-equivalent factor with upstream
chains, not the direct CO2-only factor (379 g CO2/kWh in the same table).

United States — EPA eGRID2023 revision 2 national total output emission rate,
770.884 lb CO2e/MWh (summary table on epa.gov/egrid/summary-data; the PDF
rounds the same cell to 770.9). Converted with the exact international pound
(1 lb = 0.45359237 kg). This is a generation output rate.
"""

from __future__ import annotations

from dataclasses import dataclass

from .models import Project

# International avoirdupois pound, exact, used only to convert the EPA figure.
POUND_KG = 0.45359237
EGRID2023_NATIONAL_LB_CO2E_PER_MWH = 770.884
EGRID2023_NATIONAL_KGCO2E_PER_KWH = EGRID2023_NATIONAL_LB_CO2E_PER_MWH * POUND_KG / 1000.0

NO_PRESET_LABEL = "No preset — leave the grid factor unchanged"

_UK_METHODOLOGY = (
    "https://assets.publishing.service.gov.uk/media/6a2940543b15d05a7ce3202e/"
    "2026-GHG-conversion-factors-methodology-report.pdf"
)
_UK_PUBLICATION = "https://www.gov.uk/government/publications/greenhouse-gas-reporting-conversion-factors-2026"
_UBA_PAGE = "https://www.umweltbundesamt.de/publikationen/entwicklung-der-spezifischen-treibhausgas-0"
_UBA_PDF = "https://www.umweltbundesamt.de/system/files/medien/11850/publikationen/2026-03/16_2026_CC.pdf"
_EGRID_PAGE = "https://www.epa.gov/egrid/summary-data"


@dataclass(frozen=True)
class GridFactorPreset:
    preset_id: str
    label: str
    geography: str
    data_year: int
    publication_year: int
    kgco2e_per_kwh: float
    citation: str
    url: str


GRID_PRESETS: tuple[GridFactorPreset, ...] = (
    GridFactorPreset(
        preset_id="uk-desnz-2026-consumed-2025",
        label="United Kingdom — electricity consumed, data year 2025 (DESNZ 2026) — 0.14396 kg CO2e/kWh",
        geography="United Kingdom",
        data_year=2025,
        publication_year=2026,
        kgco2e_per_kwh=0.14396,
        url=_UK_PUBLICATION,
        citation=(
            "UK Government GHG Conversion Factors for Company Reporting 2026 (DESNZ), Table 9, "
            "data year 2025: electricity CONSUMED (generation, including imports, plus grid losses), "
            "total 0.14396 kg CO2e/kWh. Direct CO2, CH4 and N2O only; well-to-tank is not included. "
            "The same table publishes generation-only as 0.13096 and T&D losses as 0.01299; "
            "this preset uses the published consumed total, not a re-sum of those rounded columns. "
            f"Publication (11 June 2026): {_UK_PUBLICATION} Methodology: {_UK_METHODOLOGY}"
        ),
    ),
    GridFactorPreset(
        preset_id="uk-desnz-2026-generated-2025",
        label="United Kingdom — electricity generated, data year 2025 (DESNZ 2026) — 0.13096 kg CO2e/kWh",
        geography="United Kingdom",
        data_year=2025,
        publication_year=2026,
        kgco2e_per_kwh=0.13096,
        url=_UK_PUBLICATION,
        citation=(
            "UK Government GHG Conversion Factors for Company Reporting 2026 (DESNZ), Table 9, "
            "data year 2025: electricity GENERATED (supplied to the grid, plus imports), "
            "total 0.13096 kg CO2e/kWh. This is the Scope 2 factor described in the methodology. "
            "It does not include T&D losses (published as 0.01299) or the consumed total (0.14396). "
            "Direct CO2, CH4 and N2O only; well-to-tank is not included. "
            f"Publication (11 June 2026): {_UK_PUBLICATION} Methodology: {_UK_METHODOLOGY}"
        ),
    ),
    GridFactorPreset(
        preset_id="de-uba-2026-upstream-2023",
        label="Germany — electricity consumption with upstream, data year 2023 (UBA 2026) — 0.442 kg CO2e/kWh",
        geography="Germany",
        data_year=2023,
        publication_year=2026,
        kgco2e_per_kwh=0.442,
        url=_UBA_PAGE,
        citation=(
            "Umweltbundesamt, Climate Change 16/2026 (March 2026), Table 1 and Table 2, data year 2023: "
            "direkte THG-Emissionen des Stromverbrauchs mit Vorketten, 442 g CO2e/kWh "
            "(0.442 kg CO2e/kWh). Includes CH4 and N2O and upstream (Vorketten). "
            "The direct CO2-only Strommix factor in the same table is 379 g CO2/kWh and is not used here. "
            "2024 is marked preliminary and 2025 estimated in Table 2, so those years are not used. "
            f"{_UBA_PAGE} PDF: {_UBA_PDF}"
        ),
    ),
    GridFactorPreset(
        preset_id="us-epa-egrid2023-rev2-output",
        label="United States — eGRID2023 national output, data year 2023 (EPA, rev. 2) — 0.349664 kg CO2e/kWh",
        geography="United States",
        data_year=2023,
        publication_year=2025,
        kgco2e_per_kwh=EGRID2023_NATIONAL_KGCO2E_PER_KWH,
        url=_EGRID_PAGE,
        citation=(
            "US EPA eGRID2023 revision 2 (summary tables released 12 June 2025), "
            "U.S. total output emission rate 770.884 lb CO2e/MWh, data year 2023. "
            f"Converted to {EGRID2023_NATIONAL_KGCO2E_PER_KWH:.6f} kg CO2e/kWh "
            "using 1 lb = 0.45359237 kg and 1 MWh = 1000 kWh. "
            "Generation output rate, not a consumption factor, and not including upstream fuel-cycle emissions. "
            f"{_EGRID_PAGE}"
        ),
    ),
)


def preset_by_id(preset_id: str) -> GridFactorPreset:
    for preset in GRID_PRESETS:
        if preset.preset_id == preset_id:
            return preset
    raise KeyError(preset_id)


def preset_by_label(label: str) -> GridFactorPreset:
    for preset in GRID_PRESETS:
        if preset.label == label:
            return preset
    raise KeyError(label)


def apply_grid_preset(project: Project, preset_id: str) -> Project:
    """Copy one preset onto the project. Does nothing until the caller asks."""
    preset = preset_by_id(preset_id)
    project.grid_emission_factor_kgco2e_kwh = preset.kgco2e_per_kwh
    project.grid_factor_source = preset.citation
    return project
