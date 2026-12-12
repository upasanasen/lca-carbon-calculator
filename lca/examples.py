"""In-app worked example: a small office with a second design option.

This is not the PRD numeric worked example (100,000 kg → 15,100 kg CO2e),
which stays the engine unit test. Quantities here are illustrative screening
amounts. Emission factors are the bundled generic seeds only, and B6 is left
at 0 so a grid preset is never applied for the user.
"""

from __future__ import annotations

from typing import Dict, Optional

from .factors.generic import GenericFactorAdapter
from .models import LineItem, Project

OPTION_A_NAME = "Worked example A - concrete office"
OPTION_B_NAME = "Worked example B - CLT office"

_GRID_SOURCE = "Unset. B6 stays 0 until you enter a sourced grid factor or apply a preset."
_GENERIC_NOTE = "Worked example quantity. Generic seed factor, indicative only."
_GLAZING_NOTE = (
    "Worked example. 400 m² of glazing at an illustrative 20 kg/m² "
    "(a quantity assumption so A4 has a mass, not an emission factor). "
    "Generic seed factor, indicative only."
)


def _item(
    adapter: GenericFactorAdapter,
    record_id: str,
    *,
    element_name: str,
    category: str,
    quantity: float,
    unit: Optional[str] = None,
    mass_per_area_kg_m2: Optional[float] = None,
    notes: Optional[str] = None,
) -> LineItem:
    factor = adapter.get(record_id)
    defaults = adapter.defaults_for(record_id)
    return LineItem(
        element_name=element_name,
        category=category,
        material_name=factor.material_name,
        quantity=quantity,
        unit=unit or factor.declared_unit,
        density_kg_per_m3=defaults["density_kg_per_m3"],
        mass_per_area_kg_m2=mass_per_area_kg_m2,
        transport_distance_km=50,
        transport_mode="road",
        wastage_rate=defaults["wastage_rate"],
        factor=factor,
        notes=notes or _GENERIC_NOTE,
    )


def _envelope_and_finishes(adapter: GenericFactorAdapter) -> list[LineItem]:
    return [
        _item(
            adapter,
            "generic-mineral-wool",
            element_name="Insulation",
            category="Envelope",
            quantity=3000,
        ),
        _item(
            adapter,
            "generic-glazing",
            element_name="Glazing",
            category="Envelope",
            quantity=400,
            unit="m2",
            mass_per_area_kg_m2=20.0,
            notes=_GLAZING_NOTE,
        ),
        _item(
            adapter,
            "generic-gypsum-board",
            element_name="Linings",
            category="Internal finishes",
            quantity=6000,
        ),
    ]


def _project(name: str, items: list[LineItem]) -> Project:
    return Project(
        name=name,
        building_type="Office",
        gross_floor_area_m2=1000,
        study_period_years=60,
        location="Illustrative example — no grid preset applied",
        dataset_version="worked-example-generic-seed",
        default_transport_distance_km=50,
        grid_emission_factor_kgco2e_kwh=0.0,
        grid_factor_source=_GRID_SOURCE,
        line_items=items,
    )


def worked_example_projects() -> Dict[str, Project]:
    """Option A is a concrete frame; option B swaps the frame for CLT."""
    adapter = GenericFactorAdapter()
    option_a = _project(
        OPTION_A_NAME,
        [
            _item(
                adapter,
                "generic-concrete-c30",
                element_name="Foundations",
                category="Substructure",
                quantity=150_000,
            ),
            _item(
                adapter,
                "generic-concrete-c30",
                element_name="Frame",
                category="Superstructure / frame",
                quantity=200_000,
            ),
            _item(
                adapter,
                "generic-rebar",
                element_name="Reinforcement",
                category="Superstructure / frame",
                quantity=12_000,
            ),
            *_envelope_and_finishes(adapter),
        ],
    )
    option_b = _project(
        OPTION_B_NAME,
        [
            _item(
                adapter,
                "generic-concrete-c30",
                element_name="Foundations",
                category="Substructure",
                quantity=80_000,
            ),
            _item(
                adapter,
                "generic-cross-laminated-timber",
                element_name="Frame",
                category="Superstructure / frame",
                quantity=60_000,
            ),
            _item(
                adapter,
                "generic-rebar",
                element_name="Reinforcement",
                category="Superstructure / frame",
                quantity=4_000,
            ),
            *_envelope_and_finishes(adapter),
        ],
    )
    return {option_a.name: option_a, option_b.name: option_b}
