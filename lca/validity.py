"""Compare an attached EPD's valid_until with today.

ÖKOBAUDAT stores a year (dataSetValidUntil, or the reference year when the
expiry is missing). EC3/openEPD stores an ISO date. Generic seeds have no
expiry and are not warned about.

A reference-year fallback is not an expiry, so it never produces the expired
warning. Year-only values are treated as valid through 31 December of that
year. A calendar date is valid through the end of that day. A datetime is
reduced to its UTC calendar date.
"""

from __future__ import annotations

import calendar
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from typing import List, Optional

from .models import LineItem


@dataclass
class ValidityAssessment:
    expired: List[str] = field(default_factory=list)
    reference_year_notes: List[str] = field(default_factory=list)
    unreadable_notes: List[str] = field(default_factory=list)


def end_date_of(value: str) -> Optional[date]:
    """Last calendar day on which `value` is still treated as current."""
    text = (value or "").strip()
    if not text:
        return None
    if re.fullmatch(r"\d{4}", text):
        return date(int(text), 12, 31)
    if re.fullmatch(r"\d{4}-\d{2}", text):
        year, month = int(text[:4]), int(text[5:7])
        if not 1 <= month <= 12:
            return None
        return date(year, month, calendar.monthrange(year, month)[1])
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        try:
            return date.fromisoformat(text)
        except ValueError:
            return None
    iso = text[:-1] + "+00:00" if text.endswith("Z") else text
    try:
        parsed = datetime.fromisoformat(iso)
    except ValueError:
        return None
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(timezone.utc)
    return parsed.date()


def _is_reference_year(basis: str, notes: str) -> bool:
    if (basis or "").strip() == "referenceYear":
        return True
    return "reference year instead" in (notes or "").lower()


def assess_line_items(items: List[LineItem], today: Optional[date] = None) -> ValidityAssessment:
    """Warnings for attached EPD datasets. Generic and override rows are skipped."""
    current = today or date.today()
    findings = ValidityAssessment()
    for item in items:
        factor = item.factor
        if (factor.source_type or "").strip().lower() != "epd":
            continue
        name = factor.material_name or item.material_name or factor.record_id or "EPD"
        label = f"{name} ({factor.record_id})" if factor.record_id else name
        raw = (factor.valid_until or "").strip()
        if _is_reference_year(factor.validity_basis, factor.notes):
            note = (
                f"{label}: no expiry date was in the source. valid_until shows the reference year "
                f"({raw or 'unknown'}), not a validity date."
            )
            end = end_date_of(raw)
            if end is not None and end < current:
                note += " The reference year is already in the past; that still is not an expiry date."
            findings.reference_year_notes.append(note)
            continue
        if not raw:
            continue
        end = end_date_of(raw)
        if end is None:
            findings.unreadable_notes.append(
                f"{label}: valid_until ({raw!r}) could not be read as a date."
            )
            continue
        if end < current:
            findings.expired.append(
                f"{label}: the attached EPD expired on {raw} ({factor.source}). "
                "It is still used in the totals. Confirm a current dataset before relying on this row."
            )
    return findings
