"""Inventory table conversion, kept out of Streamlit so it can be unit-tested.

The data editor round-trips every run, so EPD validity, module D, thickness
and mass per area have to live in the frame or they are wiped on the next edit.
"""

from __future__ import annotations

import math
from typing import List

import pandas as pd

from .models import EmissionFactorSet, LineItem, module_dict, new_id


def as_float(value: object, default: float = 0.0) -> float:
    try:
        if value == "" or value is None:
            return default
        if isinstance(value, float) and math.isnan(value):
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


def as_optional_float(value: object):
    if value in ("", None):
        return None
    try:
        if isinstance(value, float) and math.isnan(value):
            return None
    except TypeError:
        pass
    return as_float(value)


def line_items_to_frame(items: List[LineItem]) -> pd.DataFrame:
    rows = []
    for item in items:
        rows.append(
            {
                "id": item.id,
                "element_name": item.element_name,
                "category": item.category,
                "material_name": item.material_name,
                "quantity": item.quantity,
                "unit": item.unit,
                "declared_unit": item.factor.declared_unit,
                "density_kg_per_m3": item.density_kg_per_m3,
                "thickness_m": item.thickness_m,
                "mass_per_area_kg_m2": item.mass_per_area_kg_m2,
                "transport_distance_km": item.transport_distance_km,
                "transport_mode": item.transport_mode,
                "wastage_rate": item.wastage_rate,
                "source_type": item.factor.source_type,
                "source": item.factor.source,
                "factor_record_id": item.factor.record_id,
                "A1A3": item.factor.factor("A1A3"),
                "C1": item.factor.factor("C1"),
                "C2": item.factor.factor("C2"),
                "C3": item.factor.factor("C3"),
                "C4": item.factor.factor("C4"),
                "module_d": item.factor.module_d,
                "valid_until": item.factor.valid_until,
                "validity_basis": item.factor.validity_basis,
                "geography": item.factor.geography,
                "citation": item.factor.citation,
                "factor_notes": item.factor.notes,
                "notes": item.notes,
            }
        )
    return pd.DataFrame(rows)


def _cell(row, key: str, default: str = ""):
    """Data-editor cells use NaN for an empty number. Treat that as missing."""
    if key not in row.index:
        return default
    value = row[key]
    if value is None:
        return default
    if isinstance(value, float) and math.isnan(value):
        return default
    return value


def frame_to_line_items(frame: pd.DataFrame) -> List[LineItem]:
    items: List[LineItem] = []
    if frame is None or frame.empty:
        return items
    for _, row in frame.iterrows():
        material = str(_cell(row, "material_name")).strip()
        if not material:
            continue
        factors = module_dict()
        for module in ("A1A3", "C1", "C2", "C3", "C4"):
            factors[module] = as_float(_cell(row, module, 0.0))
        line_id = str(_cell(row, "id")).strip() or new_id("line")
        record_id = str(_cell(row, "factor_record_id")).strip() or line_id
        source_type = str(_cell(row, "source_type")).strip() or "override"
        factor = EmissionFactorSet(
            record_id=record_id,
            material_name=material,
            source=str(_cell(row, "source")).strip() or "manual",
            source_type=source_type,
            declared_unit=str(_cell(row, "declared_unit")).strip() or str(_cell(row, "unit", "kg")).strip() or "kg",
            gwp_by_module=factors,
            citation=str(_cell(row, "citation")),
            geography=str(_cell(row, "geography")),
            valid_until=str(_cell(row, "valid_until")),
            validity_basis=str(_cell(row, "validity_basis")),
            data_quality=source_type,
            notes=str(_cell(row, "factor_notes")),
            module_d=as_optional_float(_cell(row, "module_d")),
        )
        items.append(
            LineItem(
                id=line_id,
                element_name=str(_cell(row, "element_name")).strip() or "Unassigned",
                category=str(_cell(row, "category")).strip() or "Other",
                material_name=material,
                quantity=as_float(_cell(row, "quantity", 0.0)),
                unit=str(_cell(row, "unit")).strip() or "kg",
                density_kg_per_m3=as_optional_float(_cell(row, "density_kg_per_m3")),
                thickness_m=as_optional_float(_cell(row, "thickness_m")),
                mass_per_area_kg_m2=as_optional_float(_cell(row, "mass_per_area_kg_m2")),
                transport_distance_km=as_optional_float(_cell(row, "transport_distance_km")),
                transport_mode=str(_cell(row, "transport_mode")).strip() or "road",
                wastage_rate=as_optional_float(_cell(row, "wastage_rate")),
                factor=factor,
                notes=str(_cell(row, "notes")),
            )
        )
    return items
