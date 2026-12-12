from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from uuid import uuid4


MODULES = ("A1A3", "A4", "A5", "B6", "C1", "C2", "C3", "C4")
EMBODIED_MODULES = ("A1A3", "A4", "A5", "C1", "C2", "C3", "C4")


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid4().hex[:10]}"


def module_dict(default: float = 0.0) -> Dict[str, float]:
    return {module: default for module in MODULES}


@dataclass
class EmissionFactorSet:
    record_id: str
    source: str
    source_type: str
    declared_unit: str
    gwp_by_module: Dict[str, float]
    material_name: str = ""
    geography: str = "Global"
    valid_until: str = ""
    citation: str = ""
    data_quality: str = "screening"
    notes: str = ""
    # kg CO2e per declared unit for EN 15978 module D. None means the source
    # did not declare D. Never fold this into gwp_by_module: D sits outside
    # the A–C system boundary and must not change the cradle-to-grave total.
    module_d: Optional[float] = None
    # "" | "dataSetValidUntil" | "referenceYear" | "valid_until"
    # referenceYear means valid_until is not an expiry date.
    validity_basis: str = ""

    def factor(self, module: str) -> float:
        return float(self.gwp_by_module.get(module, 0.0) or 0.0)

    @classmethod
    def empty(cls, material_name: str = "") -> "EmissionFactorSet":
        return cls(
            record_id="manual-empty",
            source="manual",
            source_type="override",
            declared_unit="kg",
            gwp_by_module=module_dict(),
            material_name=material_name,
            citation="User supplied values required.",
            data_quality="manual",
        )

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "EmissionFactorSet":
        values = dict(data)
        values["gwp_by_module"] = {
            module: float(values.get("gwp_by_module", {}).get(module, 0.0) or 0.0)
            for module in MODULES
        }
        if "module_d" in values:
            raw_d = values["module_d"]
            values["module_d"] = None if raw_d in ("", None) else float(raw_d)
        values.setdefault("validity_basis", "")
        return cls(**values)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class LineItem:
    material_name: str
    quantity: float
    unit: str
    factor: EmissionFactorSet
    element_name: str = "Unassigned"
    category: str = "Other"
    id: str = field(default_factory=lambda: new_id("line"))
    density_kg_per_m3: Optional[float] = None
    # Optional ways to turn an area quantity into mass for A4. Mass per area
    # wins when both are set. Thickness is metres and needs a density.
    thickness_m: Optional[float] = None
    mass_per_area_kg_m2: Optional[float] = None
    transport_distance_km: Optional[float] = None
    transport_mode: str = "road"
    wastage_rate: Optional[float] = None
    notes: str = ""

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "LineItem":
        values = dict(data)
        values["factor"] = EmissionFactorSet.from_dict(values["factor"])
        for key in (
            "quantity",
            "density_kg_per_m3",
            "thickness_m",
            "mass_per_area_kg_m2",
            "transport_distance_km",
            "wastage_rate",
        ):
            if values.get(key) in ("", None):
                values[key] = None if key != "quantity" else 0.0
            else:
                values[key] = float(values[key])
        return cls(**values)

    def to_dict(self) -> Dict[str, Any]:
        values = asdict(self)
        values["factor"] = self.factor.to_dict()
        return values


@dataclass
class Project:
    name: str
    building_type: str = "Office"
    gross_floor_area_m2: float = 1000.0
    study_period_years: int = 60
    location: str = "Unspecified"
    id: str = field(default_factory=lambda: new_id("project"))
    dataset_version: str = "generic-seed-2026-06"
    created_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat(timespec="seconds")
    )
    default_transport_distance_km: float = 50.0
    annual_energy_kwh: Optional[float] = None
    energy_intensity_kwh_m2yr: Optional[float] = None
    grid_emission_factor_kgco2e_kwh: float = 0.0
    grid_factor_source: str = "Unset. Enter a sourced grid factor before using B6 results."
    line_items: List[LineItem] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        values = dict(data)
        values["line_items"] = [LineItem.from_dict(item) for item in values.get("line_items", [])]
        for key in (
            "gross_floor_area_m2",
            "default_transport_distance_km",
            "annual_energy_kwh",
            "energy_intensity_kwh_m2yr",
            "grid_emission_factor_kgco2e_kwh",
        ):
            if values.get(key) in ("", None):
                values[key] = None if key in ("annual_energy_kwh", "energy_intensity_kwh_m2yr") else 0.0
            else:
                values[key] = float(values[key])
        values["study_period_years"] = int(values.get("study_period_years", 60) or 60)
        return cls(**values)

    def to_dict(self) -> Dict[str, Any]:
        values = asdict(self)
        values["line_items"] = [item.to_dict() for item in self.line_items]
        return values


@dataclass
class ResultRow:
    line_item_id: str
    material_name: str
    element_name: str
    category: str
    quantity: float
    unit: str
    declared_quantity: float
    declared_unit: str
    mass_kg: Optional[float]
    source_type: str
    source: str
    citation: str
    module_gwps: Dict[str, float]
    total_gwp: float
    warnings: List[str] = field(default_factory=list)
    excluded: bool = False
    # Scaled module D (declared quantity × factor). None when D was not declared.
    # Not included in total_gwp.
    module_d_gwp: Optional[float] = None

    def to_dict(self) -> Dict[str, Any]:
        values = asdict(self)
        for module in MODULES:
            values[module] = self.module_gwps.get(module, 0.0)
        values["D_beyond_system_boundary"] = self.module_d_gwp
        return values


@dataclass
class ProjectResult:
    project_id: str
    project_name: str
    rows: List[ResultRow]
    module_totals: Dict[str, float]
    element_totals: Dict[str, float]
    category_totals: Dict[str, float]
    embodied_gwp: float
    operational_gwp: float
    total_gwp: float
    intensity_kgco2e_m2: float
    data_quality_summary: Dict[str, int]
    warnings: List[str] = field(default_factory=list)
    # Rows included in the totals whose A4 transport could not be calculated
    # because mass is unknown. Their A4 is zero, so the A4 total is understated.
    a4_omitted_rows: int = 0
    a4_omitted_materials: List[str] = field(default_factory=list)
    # Sum of declared module D values. None when no included row declared D.
    # Not included in embodied_gwp, operational_gwp, or total_gwp.
    module_d_gwp: Optional[float] = None
    module_d_declared_rows: int = 0
    expired_epd_warnings: List[str] = field(default_factory=list)
    reference_year_notes: List[str] = field(default_factory=list)
    unreadable_validity_notes: List[str] = field(default_factory=list)

    @property
    def included_rows(self) -> int:
        return sum(1 for row in self.rows if not row.excluded)

    def rows_as_dicts(self) -> List[Dict[str, Any]]:
        return [row.to_dict() for row in self.rows]
