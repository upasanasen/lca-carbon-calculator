"""Optional EC3 / openEPD adapter (Building Transparency).

Public shape this client follows (checked December 2026, no live call):

- Auth: ``Authorization: Bearer <token>`` (`TokenAuth` in the openepd client).
- Search: ``GET {base}/v2/epds/search?omf=...&page_number=&page_size=``
  returning ``{"payload": [<epd>, ...], "meta": {"paging": {"total_count": N}}}``.
  See ``EpdApi.find_raw`` in cchangelabs/openepd.
- Detail: ``GET {base}/epds/{id}`` returning the openEPD object itself
  (``EpdApi.get_by_openxpd_uuid`` validates that JSON directly).
- An EPD's GWP lives under ``impacts[<LCIA method>].gwp[<module>]`` as a
  measurement ``{"mean": <number>, "unit": "kgCO2e"}``. Modules use openEPD
  names such as ``A1A2A3`` and ``D``. ``declared_unit`` is ``{"qty": 1, "unit": "m2"}``.
  ``valid_until`` is an ISO datetime. The published example is
  ``EXAMPLE_EPD_WORK_SURFACES`` in the openepd repository.

The API key is read from the ``EC3_API_KEY`` or ``OPENEPD_API_TOKEN``
environment variable, or from the same names in Streamlit secrets. With no
key the adapter refuses to call the network. Generic seeds stay the fallback.

A4, A5 and B6 are not imported (the engine derives them). Module D is stored
on ``module_d`` and is not part of the A–C total.

Building Transparency asks tools that show EC3 data to attribute it and to
link each record back to EC3.
"""

from __future__ import annotations

import os
import re
from typing import Any, Dict, List, Optional, Tuple

import requests

from .base import FactorAdapter, FactorCandidate
from ..models import EmissionFactorSet, module_dict

DEFAULT_BASE_URL = "https://openepd.buildingtransparency.org/api"
EC3_RECORD_URL = "https://buildingtransparency.org/epds/"

# Prefer an EN 15804 / Environmental Footprint GWP-total set over North American
# TRACI when a document carries more than one. Rank is a substring match.
_METHOD_PREFERENCE = (
    "15804",
    "ef 3",
    "ef3",
    "environmental footprint",
    "ipcc",
    "cml",
    "traci",
)

_UNIT_MAP = {
    "kg": "kg",
    "kilogram": "kg",
    "g": "g",
    "t": "t",
    "tonne": "t",
    "tonnes": "t",
    "m2": "m2",
    "m^2": "m2",
    "m²": "m2",
    "qm": "m2",
    "sqm": "m2",
    "m3": "m3",
    "m^3": "m3",
    "m³": "m3",
    "cbm": "m3",
    "pcs": "each",
    "piece": "each",
    "pieces": "each",
    "item": "each",
    "unit": "each",
    "each": "each",
}

_KG_CO2E_UNITS = {"", "kgco2e", "kgco2eq", "kgco2-eq", "kgco₂e"}
_TONNE_CO2E_UNITS = {"tco2e", "tco2eq", "tonneco2e", "tonnesco2e"}
_MODULE_KEYS = {"A1A2A3", "A1A3", "A1", "A2", "A3", "A4", "A5", "B1", "B6", "C1", "C2", "C3", "C4", "D"}


class Ec3NotConfigured(RuntimeError):
    """Raised when a call needs an API key and none is configured."""


class Ec3RequestError(RuntimeError):
    """Raised when the openEPD API cannot be used. The app should keep going."""


def resolve_ec3_api_key() -> str:
    """Key from the environment, then Streamlit secrets. Empty string if unset."""
    for name in ("EC3_API_KEY", "OPENEPD_API_TOKEN"):
        value = os.environ.get(name, "").strip()
        if value:
            return value
    try:
        import streamlit as st

        secrets = getattr(st, "secrets", None)
        if not secrets:
            return ""
        for name in ("EC3_API_KEY", "OPENEPD_API_TOKEN"):
            try:
                value = secrets[name]
            except Exception:
                continue
            if value and str(value).strip():
                return str(value).strip()
    except Exception:
        return ""
    return ""


def build_omf(query: str) -> str:
    """Open Material Filter text search, matching the openEPD quickstart form."""
    cleaned = " ".join((query or "").replace('"', " ").split())
    return f'!EC3 search("{cleaned}") !pragma oMF("1.0/1")'


def _to_float(value: Any) -> Optional[float]:
    try:
        if isinstance(value, bool) or value is None:
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _scope_key(raw: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", (raw or "").upper())


def _norm_unit(raw: Optional[str]) -> str:
    if not raw:
        return ""
    key = raw.strip().lower()
    return _UNIT_MAP.get(key, raw.strip())


def _gwp_kg(value: Any) -> Optional[float]:
    """Measurement mean in kg CO2e. Tonne units are scaled. Other units are refused."""
    if isinstance(value, dict):
        if "mean" not in value:
            return None
        mean = _to_float(value.get("mean"))
        if mean is None:
            return None
        unit = re.sub(r"[\s_]", "", str(value.get("unit") or "").strip().lower())
        if unit in _KG_CO2E_UNITS:
            return mean
        if unit in _TONNE_CO2E_UNITS:
            return mean * 1000.0
        return None
    return _to_float(value)


def _looks_like_scopes(value: Dict[str, Any]) -> bool:
    return any(_scope_key(str(key)) in _MODULE_KEYS for key in value)


def _method_rank(name: str) -> int:
    lowered = name.lower()
    for index, needle in enumerate(_METHOD_PREFERENCE):
        if needle in lowered:
            return index
    return len(_METHOD_PREFERENCE)


def _gwp_sets(impacts: Any) -> List[Tuple[str, Dict[str, Any]]]:
    found: List[Tuple[str, Dict[str, Any]]] = []
    if not isinstance(impacts, dict):
        return found
    for key, value in impacts.items():
        if not isinstance(value, dict):
            continue
        if str(key).lower() == "gwp" and _looks_like_scopes(value):
            found.append(("gwp", value))
            continue
        for inner_key, inner_val in value.items():
            if str(inner_key).lower() == "gwp" and isinstance(inner_val, dict):
                found.append((str(key), inner_val))
    found.sort(key=lambda item: _method_rank(item[0]))
    return found


def parse_declared_unit(raw: Any) -> Tuple[float, str]:
    """Return (qty, canonical unit). qty is the amount the impacts are stated per."""
    if isinstance(raw, dict):
        qty = _to_float(raw.get("qty")) or 1.0
        unit = _norm_unit(str(raw.get("unit") or "kg")) or "kg"
        return qty if qty > 0 else 1.0, unit
    if isinstance(raw, str):
        parts = raw.strip().split()
        if len(parts) == 2:
            qty = _to_float(parts[0])
            if qty is not None and qty > 0:
                return qty, _norm_unit(parts[1]) or parts[1]
        unit = _norm_unit(raw) or raw.strip() or "kg"
        return 1.0, unit
    return 1.0, "kg"


def _kg_per_declared_amount(raw: Any) -> Optional[float]:
    if isinstance(raw, dict):
        return _to_float(raw.get("mean"))
    return _to_float(raw)


def parse_openepd(
    detail: Dict[str, Any],
    record_id: str = "",
    base_url: str = DEFAULT_BASE_URL,
) -> EmissionFactorSet:
    """Parse one openEPD object into an EmissionFactorSet. No network."""
    if (
        isinstance(detail, dict)
        and "product_name" not in detail
        and "impacts" not in detail
        and isinstance(detail.get("payload"), dict)
    ):
        detail = detail["payload"]

    record_id = record_id or str(detail.get("id") or "")
    material_name = str(detail.get("product_name") or detail.get("name") or record_id or "EC3 EPD")
    qty, declared_unit = parse_declared_unit(detail.get("declared_unit"))

    sets = _gwp_sets(detail.get("impacts") or {})
    gwp = module_dict()
    module_d: Optional[float] = None
    method_name = ""
    notes: List[str] = []
    if not sets:
        notes.append("No GWP impact set was found in the openEPD document.")
    else:
        method_name, chosen = sets[0]
        a1a3 = 0.0
        a1a3_set = False
        parts: Dict[str, float] = {}
        skipped_units = False
        for raw_key, raw_value in chosen.items():
            key = _scope_key(str(raw_key))
            if "SCENARIO" in key:
                continue
            number = _gwp_kg(raw_value)
            if number is None:
                if isinstance(raw_value, dict) and "mean" in raw_value and raw_value.get("unit"):
                    skipped_units = True
                continue
            if key in ("A1A2A3", "A1A3"):
                a1a3 += number
                a1a3_set = True
            elif key in ("A1", "A2", "A3"):
                parts[key] = number
            elif key in ("C1", "C2", "C3", "C4"):
                gwp[key] += number
            elif key == "D":
                module_d = number if module_d is None else module_d + number
            # A4, A5 and B modules are left at 0 so the engine does not double-count.
        if not a1a3_set and parts:
            a1a3 = sum(parts.values())
        gwp["A1A3"] = a1a3
        if qty != 1.0:
            for module in gwp:
                gwp[module] = gwp[module] / qty
            if module_d is not None:
                module_d = module_d / qty
            notes.append(
                f"Impacts were normalised from per {qty:g} {declared_unit} to per 1 {declared_unit}."
            )
        if skipped_units:
            notes.append("A GWP value with a unit other than kgCO2e or tCO2e was skipped.")
        others = [name for name, _body in sets[1:]]
        notes.append(f"LCIA method used for GWP: {method_name}.")
        if others:
            notes.append("Other GWP sets were present and were not used: " + ", ".join(others) + ".")

    applicable = detail.get("applicable_in") or []
    if isinstance(applicable, list):
        geography = ", ".join(str(item) for item in applicable if item)
    elif isinstance(applicable, str):
        geography = applicable
    else:
        geography = ""

    raw_until = detail.get("valid_until") or ""
    if hasattr(raw_until, "isoformat"):
        raw_until = raw_until.isoformat()
    valid_until = str(raw_until).strip()

    per_amount = _kg_per_declared_amount(detail.get("kg_per_declared_unit"))
    per_one = (per_amount / qty) if per_amount is not None and qty else per_amount
    density_hint = per_one if per_one and declared_unit == "m3" else None
    areal_hint = per_one if per_one and declared_unit == "m2" else None

    link = f"{EC3_RECORD_URL}{record_id}" if record_id else EC3_RECORD_URL
    citation = (
        f"Building Transparency EC3 / openEPD: {material_name} (id {record_id or 'unknown'}). "
        f"LCIA method: {method_name or 'not found'}. GWP in kg CO2e per {declared_unit}. "
        f"{link} API: {base_url}. Attribution: Building Transparency. "
        "A4/A5/B6 are not taken from the EPD. Verify the validity date and declared unit."
    )
    notes.append(
        "A1-A3 and C1-C4 taken from the openEPD GWP set; A4/A5/B6 are not imported. "
        "Module D, when declared, is stored separately and is not part of the A–C total."
    )

    factor = EmissionFactorSet(
        record_id=record_id,
        source="EC3 / openEPD (Building Transparency)",
        source_type="epd",
        declared_unit=declared_unit,
        gwp_by_module=gwp,
        material_name=material_name,
        geography=geography,
        valid_until=valid_until,
        citation=citation,
        data_quality="epd",
        notes=" ".join(notes),
        module_d=module_d,
        validity_basis="valid_until" if valid_until else "",
    )
    factor.__dict__["density_kg_per_m3_hint"] = density_hint
    factor.__dict__["mass_per_area_kg_m2_hint"] = areal_hint
    return factor


def parse_search_response(payload: Any) -> Tuple[List[Dict[str, Any]], int]:
    """Split a documented v2 search body into records and total_count."""
    if not isinstance(payload, dict) or not isinstance(payload.get("payload"), list):
        raise Ec3RequestError(
            "EC3/openEPD search returned an unexpected shape (no payload list). "
            "Generic seeds and ÖKOBAUDAT still work."
        )
    records = payload["payload"]
    paging = {}
    meta = payload.get("meta")
    if isinstance(meta, dict) and isinstance(meta.get("paging"), dict):
        paging = meta["paging"]
    raw_total = paging.get("total_count")
    try:
        total = int(raw_total) if raw_total is not None else len(records)
    except (TypeError, ValueError):
        total = len(records)
    return records, total


class Ec3Adapter(FactorAdapter):
    name = "ec3"

    def __init__(
        self,
        api_key: str = "",
        base_url: str = DEFAULT_BASE_URL,
        timeout: int = 20,
        session: Any = None,
    ) -> None:
        self.api_key = (api_key or "").strip()
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self._session = session or requests.Session()
        self.total_count = 0

    @property
    def configured(self) -> bool:
        return bool(self.api_key)

    def _require_key(self) -> None:
        if not self.api_key:
            raise Ec3NotConfigured(
                "EC3/openEPD is optional and no API key is configured. "
                "Set EC3_API_KEY (or OPENEPD_API_TOKEN) in the environment or in Streamlit secrets. "
                "Generic seed factors and ÖKOBAUDAT still work."
            )

    def _get_json(self, path: str, params: Optional[Dict[str, Any]]) -> Any:
        self._require_key()
        url = self.base_url + (path if path.startswith("/") else f"/{path}")
        headers = {
            "Accept": "application/json",
            "Authorization": f"Bearer {self.api_key}",
            "User-Agent": "lca-carbon-calculator (openEPD screening)",
        }
        try:
            response = self._session.request(
                "GET", url, params=params, headers=headers, timeout=self.timeout
            )
            response.raise_for_status()
        except requests.HTTPError as exc:
            status = exc.response.status_code if exc.response is not None else "?"
            raise Ec3RequestError(
                f"EC3/openEPD request failed ({status}). Generic seeds and ÖKOBAUDAT still work."
            ) from exc
        except requests.RequestException as exc:
            raise Ec3RequestError(
                "EC3/openEPD could not be reached. Generic seeds and ÖKOBAUDAT still work."
            ) from exc
        return response.json()

    def search(self, query: str, limit: int = 20) -> List[FactorCandidate]:
        self._require_key()
        if not (query or "").strip():
            self.total_count = 0
            return []
        payload = self._get_json(
            "/v2/epds/search",
            {
                "omf": build_omf(query),
                "page_number": 1,
                "page_size": max(1, min(int(limit), 50)),
            },
        )
        records, total = parse_search_response(payload)
        self.total_count = total
        candidates: List[FactorCandidate] = []
        for record in records[:limit]:
            if not isinstance(record, dict):
                continue
            record_id = str(record.get("id") or "")
            try:
                parsed = parse_openepd(record, record_id=record_id, base_url=self.base_url)
                preview = parsed.factor("A1A3")
                unit = parsed.declared_unit
                name = parsed.material_name
                valid_until = parsed.valid_until
                geography = parsed.geography
            except Exception:
                preview = 0.0
                unit = "(load to resolve)"
                name = str(record.get("product_name") or record_id)
                valid_until = str(record.get("valid_until") or "")
                geography = ""
            candidates.append(
                FactorCandidate(
                    record_id=record_id,
                    material_name=name,
                    declared_unit=unit,
                    source="EC3 / openEPD (Building Transparency)",
                    source_type="epd",
                    geography=geography,
                    citation=f"EC3 {record_id}".strip(),
                    preview_gwp_a1a3=preview,
                    valid_until=valid_until,
                )
            )
        return candidates

    def get(self, record_id: str) -> EmissionFactorSet:
        detail = self._get_json(f"/epds/{record_id}", None)
        if not isinstance(detail, dict):
            raise Ec3RequestError(
                "EC3/openEPD returned a non-object EPD document. Generic seeds and ÖKOBAUDAT still work."
            )
        return parse_openepd(detail, record_id=record_id, base_url=self.base_url)
