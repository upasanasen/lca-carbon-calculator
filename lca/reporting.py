"""Text that must stay consistent between Results, Compare, and the HTML export."""

from __future__ import annotations

from .models import ProjectResult


def module_d_statement(result: ProjectResult) -> str:
    """EN 15978 module D, always outside the A–C and whole-life totals."""
    boundary = (
        "EN 15978 reports module D beyond the system boundary. "
        "It is not included in the module totals or in the whole-life total "
        f"({result.total_gwp:,.1f} kg CO2e, A–C + B6)."
    )
    if not result.module_d_declared_rows:
        return (
            "Module D (beyond the system boundary): not declared on the included rows. " + boundary
        )
    value = 0.0 if result.module_d_gwp is None else result.module_d_gwp
    rows = result.module_d_declared_rows
    noun = "row" if rows == 1 else "rows"
    return (
        f"Module D (beyond the system boundary): {value:,.1f} kg CO2e from {rows} {noun}. " + boundary
    )
