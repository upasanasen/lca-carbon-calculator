from __future__ import annotations

import html as html_lib
from copy import deepcopy
from typing import List

import pandas as pd
import plotly.express as px
import streamlit as st

from lca.engine import TRANSPORT_FACTORS_KGCO2E_PER_TONNE_KM, calculate_project
from lca.examples import worked_example_projects
from lca.factors.ec3 import Ec3Adapter, Ec3NotConfigured, Ec3RequestError, resolve_ec3_api_key
from lca.factors.generic import GenericFactorAdapter
from lca.factors.okobaudat import OkobaudatAdapter
from lca.factors.openlca import OpenLCAIPCClient, discover_openlca, ipc_command
from lca.grid_factors import NO_PRESET_LABEL, GRID_PRESETS, apply_grid_preset, preset_by_label
from lca.inventory import frame_to_line_items, line_items_to_frame
from lca.models import MODULES, LineItem, Project, new_id
from lca.persistence import list_project_files, load_project, save_project
from lca.reporting import module_d_statement
from lca.validity import assess_line_items


st.set_page_config(page_title="FOOTE — Footprint Operations, Outputs & Total Emissions Calculator", layout="wide")

ELEMENT_CATEGORIES = [
    "Substructure",
    "Superstructure / frame",
    "Envelope",
    "Internal finishes",
    "Services",
    "Other",
]


@st.cache_resource
def generic_adapter() -> GenericFactorAdapter:
    return GenericFactorAdapter()


@st.cache_resource
def okobaudat_adapter() -> OkobaudatAdapter:
    return OkobaudatAdapter()


def init_state() -> None:
    if "projects" not in st.session_state:
        # Recruiters land on a finished comparison, not an empty sheet.
        # B6 stays 0; generic seeds are labelled indicative in the example notes.
        st.session_state.projects = worked_example_projects()
    if "current_project_name" not in st.session_state or st.session_state.current_project_name not in st.session_state.projects:
        st.session_state.current_project_name = next(iter(st.session_state.projects))


def current_project() -> Project:
    return st.session_state.projects[st.session_state.current_project_name]


def set_current_project(project: Project) -> None:
    old_name = st.session_state.current_project_name
    if old_name != project.name:
        st.session_state.projects.pop(old_name, None)
        st.session_state.current_project_name = project.name
    st.session_state.projects[project.name] = project


def result_to_csv(result) -> bytes:
    frame = pd.DataFrame(result.rows_as_dicts())
    columns = [
        "material_name",
        "element_name",
        "category",
        "quantity",
        "unit",
        "declared_quantity",
        "declared_unit",
        "mass_kg",
        "source_type",
        "source",
        "citation",
    ] + list(MODULES) + ["D_beyond_system_boundary", "total_gwp", "warnings", "excluded"]
    available = [column for column in columns if column in frame.columns]
    return frame[available].to_csv(index=False).encode("utf-8")


def _html_items(messages: List[str]) -> str:
    return "".join(f"<li>{html_lib.escape(message)}</li>" for message in messages)


def result_to_html(project: Project, result) -> bytes:
    a4_note = ""
    if result.a4_omitted_rows:
        a4_note = (
            f"<p><strong>A4 coverage:</strong> transport omitted for {result.a4_omitted_rows} of "
            f"{result.included_rows} included rows (mass unknown): "
            f"{html_lib.escape(', '.join(result.a4_omitted_materials))}. The A4 total is understated.</p>"
        )
    expired = ""
    if result.expired_epd_warnings:
        expired = f"<h2>Expired EPDs</h2><ul>{_html_items(result.expired_epd_warnings)}</ul>"
    reference_year = ""
    if result.reference_year_notes:
        reference_year = (
            "<h2>Validity notes</h2><ul>" + _html_items(result.reference_year_notes) + "</ul>"
        )
    rows = "".join(
        f"<tr><td>{html_lib.escape(module)}</td><td>{value:,.1f}</td></tr>"
        for module, value in result.module_totals.items()
    )
    beyond = (
        "<h2>Beyond the system boundary</h2>"
        f"<p>{html_lib.escape(module_d_statement(result))}</p>"
    )
    html = f"""
    <html>
      <head>
        <title>{html_lib.escape(project.name)} LCA Summary</title>
        <style>
          body {{ font-family: Arial, sans-serif; margin: 2rem; color: #1f2933; }}
          table {{ border-collapse: collapse; width: 100%; margin-top: 1rem; }}
          th, td {{ border: 1px solid #d9e2ec; padding: 0.5rem; text-align: left; }}
          th {{ background: #f0f4f8; }}
          .muted {{ color: #52606d; }}
        </style>
      </head>
      <body>
        <h1>{html_lib.escape(project.name)}</h1>
        <p class="muted">Screening LCA summary aligned to EN 15978 module structure. The total is A–C plus B6.</p>
        <p><strong>Total:</strong> {result.total_gwp:,.1f} kg CO2e</p>
        <p><strong>Intensity:</strong> {result.intensity_kgco2e_m2:,.1f} kg CO2e/m2</p>
        {expired}
        {reference_year}
        <h2>Module Totals</h2>
        <table><tr><th>Module</th><th>kg CO2e</th></tr>{rows}</table>
        {beyond}
        <h2>Data Quality</h2>
        <p>{result.data_quality_summary}</p>
        {a4_note}
        <p class="muted">Generic seed factors are for screening and app testing only. Replace with EPD/openLCA data before external reporting.</p>
      </body>
    </html>
    """
    return html.encode("utf-8")


def _stage_grid_widgets(project: Project) -> None:
    """Push a project's grid factor into the Setup widgets before they are drawn."""
    st.session_state["grid_factor_input"] = float(project.grid_emission_factor_kgco2e_kwh or 0.0)
    st.session_state["grid_factor_source_input"] = project.grid_factor_source


def sidebar() -> None:
    st.sidebar.title("Project Options")
    names = list(st.session_state.projects.keys())
    previous = st.session_state.current_project_name
    selected = st.sidebar.selectbox(
        "Current option",
        names,
        index=names.index(st.session_state.current_project_name) if previous in names else 0,
    )
    st.session_state.current_project_name = selected
    if selected != previous and selected in st.session_state.projects:
        _stage_grid_widgets(st.session_state.projects[selected])

    if st.sidebar.button("Duplicate option"):
        source = current_project()
        copy = deepcopy(source)
        copy.id = new_id("project")
        copy.name = f"{source.name} copy"
        for item in copy.line_items:
            item.id = new_id("line")
        st.session_state.projects[copy.name] = copy
        st.session_state.current_project_name = copy.name
        st.rerun()

    if st.sidebar.button("Load example project", key="load_worked_example"):
        loaded = worked_example_projects()
        st.session_state.projects = loaded
        st.session_state.current_project_name = next(iter(loaded))
        _stage_grid_widgets(loaded[st.session_state.current_project_name])
        st.rerun()
    st.sidebar.caption(
        "Reloads the 1,000 m² office (concrete frame and a CLT alternative) on indicative generic seeds. "
        "Replaces the options open in this session. B6 stays 0 until you apply a grid preset."
    )

    project_files = list_project_files()
    if project_files:
        labels = [path.name for path in project_files]
        chosen = st.sidebar.selectbox("Load saved project", [""] + labels)
        if chosen and st.sidebar.button("Load"):
            path = next(path for path in project_files if path.name == chosen)
            loaded = load_project(path)
            st.session_state.projects[loaded.name] = loaded
            st.session_state.current_project_name = loaded.name
            _stage_grid_widgets(loaded)
            st.rerun()


def render_setup(project: Project) -> Project:
    pending_preset = st.session_state.pop("pending_grid_preset", None)
    if pending_preset:
        apply_grid_preset(project, pending_preset)
        _stage_grid_widgets(project)
    st.subheader("Project setup")
    col1, col2, col3 = st.columns(3)
    with col1:
        project.name = st.text_input("Project / option name", project.name)
        project.building_type = st.text_input("Building type", project.building_type)
        project.location = st.text_input("Location", project.location)
    with col2:
        project.gross_floor_area_m2 = st.number_input(
            "Gross floor area (m2)",
            min_value=0.0,
            value=float(project.gross_floor_area_m2),
            step=100.0,
        )
        project.study_period_years = int(
            st.number_input("Study period (years)", min_value=1, value=int(project.study_period_years), step=1)
        )
        project.default_transport_distance_km = st.number_input(
            "Default A4 distance (km)",
            min_value=0.0,
            value=float(project.default_transport_distance_km),
            step=10.0,
        )
    with col3:
        project.energy_intensity_kwh_m2yr = st.number_input(
            "B6 energy intensity (kWh/m2/yr)",
            min_value=0.0,
            value=float(project.energy_intensity_kwh_m2yr or 0.0),
            step=5.0,
        )
        project.annual_energy_kwh = st.number_input(
            "B6 annual energy override (kWh/yr)",
            min_value=0.0,
            value=float(project.annual_energy_kwh or 0.0),
            step=1000.0,
        )
        if project.annual_energy_kwh == 0:
            project.annual_energy_kwh = None
        grid_kwargs = {}
        if "grid_factor_input" not in st.session_state:
            grid_kwargs["value"] = float(project.grid_emission_factor_kgco2e_kwh or 0.0)
        project.grid_emission_factor_kgco2e_kwh = st.number_input(
            "Grid factor (kgCO2e/kWh)",
            min_value=0.0,
            step=0.000001,
            format="%.6f",
            key="grid_factor_input",
            **grid_kwargs,
        )
        source_kwargs = {}
        if "grid_factor_source_input" not in st.session_state:
            source_kwargs["value"] = project.grid_factor_source
        project.grid_factor_source = st.text_input(
            "Grid factor source",
            key="grid_factor_source_input",
            **source_kwargs,
        )
    st.markdown("**Grid factor presets**")
    st.caption(
        "Official, dated electricity factors. Nothing is applied until you press the button. "
        "B6 stays 0 until a factor is entered or a preset is applied. These are not defaults."
    )
    labels = [NO_PRESET_LABEL] + [preset.label for preset in GRID_PRESETS]
    choice = st.selectbox("Preset", labels, index=0, key="grid_preset_choice")
    if choice != NO_PRESET_LABEL:
        preset = preset_by_label(choice)
        st.caption(preset.citation)
        if st.button("Apply selected grid preset", key="apply_grid_preset"):
            st.session_state["pending_grid_preset"] = preset.preset_id
            st.rerun()
    return project


def render_validity_notices(project: Project) -> None:
    findings = assess_line_items(project.line_items)
    for message in findings.expired:
        st.error(message)
    for message in findings.reference_year_notes:
        st.caption(message)
    for message in findings.unreadable_notes:
        st.caption(message)


def render_inventory(project: Project) -> Project:
    st.subheader("Inventory")
    st.caption(
        "Use generic seed factors to start, search an EPD source, or type factors in the table. "
        "For an m² row, set thickness (m) and density, or kg/m², so A4 transport has a mass."
    )
    render_validity_notices(project)

    adapter = generic_adapter()
    with st.expander("Add from bundled generic factors", expanded=True):
        query = st.text_input("Search material", "")
        candidates = adapter.search(query, limit=20)
        labels = [
            f"{candidate.material_name} | {candidate.preview_gwp_a1a3:g} kgCO2e/{candidate.declared_unit}"
            for candidate in candidates
        ]
        if labels:
            selected = st.selectbox("Candidate", labels)
            selected_index = labels.index(selected)
            candidate = candidates[selected_index]
            col1, col2, col3, col4 = st.columns(4)
            with col1:
                element_name = st.text_input("Element name", "Frame")
            with col2:
                category = st.selectbox("Category", ELEMENT_CATEGORIES)
            with col3:
                quantity = st.number_input("Quantity", min_value=0.0, value=1000.0, step=100.0)
            with col4:
                unit = st.text_input("Input unit", candidate.declared_unit)
            if st.button("Add material"):
                factor = adapter.get(candidate.record_id)
                defaults = adapter.defaults_for(candidate.record_id)
                project.line_items.append(
                    LineItem(
                        element_name=element_name,
                        category=category,
                        material_name=factor.material_name,
                        quantity=quantity,
                        unit=unit,
                        density_kg_per_m3=defaults["density_kg_per_m3"],
                        transport_distance_km=project.default_transport_distance_km,
                        transport_mode="road",
                        wastage_rate=defaults["wastage_rate"],
                        factor=factor,
                    )
                )
                st.rerun()
        else:
            st.info("No generic factor matched that search.")

    with st.expander("Add from ÖKOBAUDAT (live EPD database)", expanded=False):
        st.caption(
            "Searches the German Federal ÖKOBAUDAT database via its public soda4LCA API "
            "(no key required; needs internet). Imports third-party EPD data: A1–A3 and C1–C4 "
            "modules. A4/A5/B6 stay engine-derived to avoid double counting."
        )
        oko = okobaudat_adapter()
        col_q, col_n = st.columns([3, 1])
        with col_q:
            oko_query = st.text_input("Search EPD materials", "concrete", key="oko_query")
        with col_n:
            oko_n = st.number_input("Max results", min_value=1, max_value=50, value=15, step=5, key="oko_n")
        if st.button("Search ÖKOBAUDAT"):
            try:
                with st.spinner("Querying ÖKOBAUDAT…"):
                    st.session_state["oko_candidates"] = [c.__dict__ for c in oko.search(oko_query, limit=int(oko_n))]
                    st.session_state["oko_total"] = oko.total_count(oko_query)
            except Exception as exc:  # network/parse failure must never block the app
                st.session_state["oko_candidates"] = []
                st.error(f"ÖKOBAUDAT request failed: {exc}. Generic and manual factors still work.")
        candidates = st.session_state.get("oko_candidates", [])
        if candidates:
            st.caption(f"{st.session_state.get('oko_total', len(candidates))} total matches; showing {len(candidates)}.")
            labels = [
                f"{c['material_name'][:70]} | {c['geography']}"
                + (f" | valid until {c['valid_until']}" if c.get("valid_until") else "")
                for c in candidates
            ]
            chosen = st.selectbox("EPD record", labels, key="oko_choice")
            chosen_c = candidates[labels.index(chosen)]
            c1, c2, c3 = st.columns(3)
            with c1:
                oko_element = st.text_input("Element name", "Frame", key="oko_el")
            with c2:
                oko_category = st.selectbox("Category", ELEMENT_CATEGORIES, key="oko_cat")
            with c3:
                oko_qty = st.number_input("Quantity", min_value=0.0, value=10.0, step=1.0, key="oko_qty")
            if st.button("Add EPD material"):
                try:
                    with st.spinner("Loading EPD dataset…"):
                        factor = oko.get(chosen_c["record_id"])
                    project.line_items.append(
                        LineItem(
                            element_name=oko_element,
                            category=oko_category,
                            material_name=factor.material_name,
                            quantity=oko_qty,
                            unit=factor.declared_unit,
                            density_kg_per_m3=factor.__dict__.get("density_kg_per_m3_hint"),
                            transport_distance_km=project.default_transport_distance_km,
                            transport_mode="road",
                            wastage_rate=0.0,
                            factor=factor,
                            notes="ÖKOBAUDAT EPD. Set wastage/density to enable A5/A4 if needed.",
                        )
                    )
                    st.success(
                        f"Added {factor.material_name[:50]} "
                        f"({factor.declared_unit}, A1–A3 {factor.gwp_by_module['A1A3']:.3g} kgCO2e)."
                    )
                    st.rerun()
                except Exception as exc:
                    st.error(f"Could not load EPD dataset: {exc}")

    with st.expander("Add from EC3 / openEPD (optional)", expanded=False):
        ec3_key = resolve_ec3_api_key()
        if not ec3_key:
            st.info(
                "EC3 is an optional source and no API key is configured. "
                "Set EC3_API_KEY (or OPENEPD_API_TOKEN) in the environment or in "
                ".streamlit/secrets.toml. Generic seed factors and ÖKOBAUDAT still work; "
                "this source is not required for a result."
            )
        else:
            st.caption(
                "Searches Building Transparency's openEPD API. Attribute results to "
                "Building Transparency / EC3. A4, A5 and B6 are not imported. "
                "Module D is kept outside the A–C total. The key is not stored on the project."
            )
            ec3 = Ec3Adapter(api_key=ec3_key)
            col_eq, col_en = st.columns([3, 1])
            with col_eq:
                ec3_query = st.text_input("Search EC3 materials", "concrete", key="ec3_query")
            with col_en:
                ec3_n = st.number_input("Max results", min_value=1, max_value=50, value=10, step=5, key="ec3_n")
            if st.button("Search EC3"):
                try:
                    with st.spinner("Querying EC3 / openEPD…"):
                        found = ec3.search(ec3_query, limit=int(ec3_n))
                    st.session_state["ec3_candidates"] = [c.__dict__ for c in found]
                    st.session_state["ec3_total"] = ec3.total_count
                except Ec3NotConfigured as exc:
                    st.session_state["ec3_candidates"] = []
                    st.info(str(exc))
                except Ec3RequestError as exc:
                    st.session_state["ec3_candidates"] = []
                    st.error(str(exc))
                except Exception as exc:
                    st.session_state["ec3_candidates"] = []
                    st.error(f"EC3 request failed: {exc}. Generic and ÖKOBAUDAT factors still work.")
            ec3_candidates = st.session_state.get("ec3_candidates", [])
            if ec3_candidates:
                st.caption(
                    f"{st.session_state.get('ec3_total', len(ec3_candidates))} total matches; "
                    f"showing {len(ec3_candidates)}."
                )
                ec3_labels = [
                    f"{c['material_name'][:70]} | {c['declared_unit']} | A1–A3 {c['preview_gwp_a1a3']:.3g}"
                    + (f" | valid until {c['valid_until']}" if c.get("valid_until") else "")
                    for c in ec3_candidates
                ]
                ec3_chosen = st.selectbox("EC3 record", ec3_labels, key="ec3_choice")
                ec3_c = ec3_candidates[ec3_labels.index(ec3_chosen)]
                e1, e2, e3 = st.columns(3)
                with e1:
                    ec3_element = st.text_input("Element name", "Frame", key="ec3_el")
                with e2:
                    ec3_category = st.selectbox("Category", ELEMENT_CATEGORIES, key="ec3_cat")
                with e3:
                    ec3_qty = st.number_input("Quantity", min_value=0.0, value=10.0, step=1.0, key="ec3_qty")
                if st.button("Add EC3 material"):
                    try:
                        with st.spinner("Loading openEPD dataset…"):
                            factor = ec3.get(ec3_c["record_id"])
                        project.line_items.append(
                            LineItem(
                                element_name=ec3_element,
                                category=ec3_category,
                                material_name=factor.material_name,
                                quantity=ec3_qty,
                                unit=factor.declared_unit,
                                density_kg_per_m3=factor.__dict__.get("density_kg_per_m3_hint"),
                                mass_per_area_kg_m2=factor.__dict__.get("mass_per_area_kg_m2_hint"),
                                transport_distance_km=project.default_transport_distance_km,
                                transport_mode="road",
                                wastage_rate=0.0,
                                factor=factor,
                                notes="EC3 / openEPD. Module D, if declared, is reported outside the A–C total.",
                            )
                        )
                        st.success(
                            f"Added {factor.material_name[:50]} "
                            f"({factor.declared_unit}, A1–A3 {factor.gwp_by_module['A1A3']:.3g} kgCO2e)."
                        )
                        st.rerun()
                    except (Ec3NotConfigured, Ec3RequestError) as exc:
                        st.error(str(exc))
                    except Exception as exc:
                        st.error(f"Could not load EC3 dataset: {exc}")

    frame = line_items_to_frame(project.line_items)
    edited = st.data_editor(
        frame,
        use_container_width=True,
        num_rows="dynamic",
        hide_index=True,
        column_config={
            "id": st.column_config.TextColumn("id", disabled=True),
            "category": st.column_config.SelectboxColumn("category", options=ELEMENT_CATEGORIES),
            "thickness_m": st.column_config.NumberColumn(
                "thickness_m",
                help="Metres. With density, turns an m² quantity into mass for A4.",
                format="%.4f",
            ),
            "mass_per_area_kg_m2": st.column_config.NumberColumn(
                "kg/m²",
                help="If set on an m² row, this mass is used instead of thickness × density.",
                format="%.2f",
            ),
            "transport_mode": st.column_config.SelectboxColumn(
                "transport_mode", options=list(TRANSPORT_FACTORS_KGCO2E_PER_TONNE_KM.keys())
            ),
            "source_type": st.column_config.SelectboxColumn(
                "source_type", options=["generic", "epd", "override", "openlca"]
            ),
            "factor_record_id": st.column_config.TextColumn("factor_record_id", disabled=True),
            "module_d": st.column_config.NumberColumn(
                "module D (not in total)",
                disabled=True,
                help="Beyond the system boundary. Not added to the A–C total.",
                format="%.4f",
            ),
            "valid_until": st.column_config.TextColumn("valid_until", disabled=True),
            "validity_basis": st.column_config.TextColumn("validity_basis", disabled=True),
            "factor_notes": st.column_config.TextColumn("factor_notes", disabled=True),
        },
    )
    project.line_items = frame_to_line_items(edited)
    return project


def render_results(project: Project):
    st.subheader("Results")
    result = calculate_project(project)
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Total GWP", f"{result.total_gwp:,.0f} kg CO2e")
    col2.metric("Intensity", f"{result.intensity_kgco2e_m2:,.1f} kg CO2e/m2")
    col3.metric("Embodied", f"{result.embodied_gwp:,.0f} kg CO2e")
    col4.metric("Operational B6", f"{result.operational_gwp:,.0f} kg CO2e")
    st.caption("The total is A–C plus B6. Module D is not included.")

    render_validity_notices(project)
    st.markdown(f"**{module_d_statement(result)}**")

    if result.warnings:
        with st.expander("Warnings and assumptions", expanded=True):
            for warning in result.warnings:
                st.warning(warning)

    module_frame = pd.DataFrame(
        [{"module": module, "kgCO2e": value} for module, value in result.module_totals.items()]
    )
    element_frame = pd.DataFrame(
        [{"element": element, "kgCO2e": value} for element, value in result.element_totals.items()]
    )
    left, right = st.columns(2)
    with left:
        st.plotly_chart(px.bar(module_frame, x="module", y="kgCO2e", title="Breakdown by EN 15978 module"), use_container_width=True)
    with right:
        if not element_frame.empty:
            st.plotly_chart(px.bar(element_frame, x="element", y="kgCO2e", title="Breakdown by element"), use_container_width=True)

    st.write("Data quality", result.data_quality_summary)
    if result.a4_omitted_rows:
        st.caption(
            f"A4 coverage: {result.included_rows - result.a4_omitted_rows} of "
            f"{result.included_rows} included rows have transport calculated."
        )
    st.dataframe(pd.DataFrame(result.rows_as_dicts()), use_container_width=True)
    return result


def render_compare() -> None:
    st.subheader("Compare options")
    names = list(st.session_state.projects.keys())
    if len(names) < 2:
        st.info("Duplicate an option from the sidebar to compare designs.")
        return
    left_name, right_name = st.columns(2)
    with left_name:
        option_a = st.selectbox("Option A", names, index=0)
    with right_name:
        option_b = st.selectbox("Option B", names, index=1)
    result_a = calculate_project(st.session_state.projects[option_a])
    result_b = calculate_project(st.session_state.projects[option_b])
    delta = result_b.total_gwp - result_a.total_gwp
    pct = (delta / result_a.total_gwp * 100.0) if result_a.total_gwp else 0.0
    st.metric("Delta, B minus A", f"{delta:,.0f} kg CO2e", f"{pct:,.1f}%")
    st.caption("This delta uses the A–C + B6 total. Module D is not part of it.")
    render_validity_notices(st.session_state.projects[option_a])
    if option_b != option_a:
        render_validity_notices(st.session_state.projects[option_b])

    st.markdown("**Beyond the system boundary**")
    st.caption(module_d_statement(result_a))
    st.caption(module_d_statement(result_b))

    def _d_cell(result):
        if not result.module_d_declared_rows:
            return "not declared"
        return result.module_d_gwp

    if result_a.module_d_declared_rows and result_b.module_d_declared_rows:
        d_delta = (result_b.module_d_gwp or 0.0) - (result_a.module_d_gwp or 0.0)
    else:
        d_delta = "n/a"
    st.dataframe(
        pd.DataFrame(
            [
                {
                    "item": "Module D (beyond the system boundary)",
                    option_a: _d_cell(result_a),
                    option_b: _d_cell(result_b),
                    "delta": d_delta,
                }
            ]
        ),
        use_container_width=True,
    )

    rows = []
    for module in MODULES:
        rows.append(
            {
                "module": module,
                option_a: result_a.module_totals[module],
                option_b: result_b.module_totals[module],
                "delta": result_b.module_totals[module] - result_a.module_totals[module],
            }
        )
    st.dataframe(pd.DataFrame(rows), use_container_width=True)


def render_export(project: Project, result) -> None:
    st.subheader("Export and save")
    col1, col2, col3 = st.columns(3)
    with col1:
        st.download_button("Download line-item CSV", result_to_csv(result), file_name=f"{project.name}-lca-results.csv")
    with col2:
        st.download_button("Download HTML summary", result_to_html(project, result), file_name=f"{project.name}-lca-summary.html")
    with col3:
        if st.button("Save project JSON"):
            path = save_project(project)
            st.success(f"Saved to {path}")


def render_openlca() -> None:
    st.subheader("openLCA connection")
    st.caption(
        "Local-only power feature: connects to openLCA running on your own machine. "
        "On a hosted deployment (e.g. Streamlit Cloud) this will report 'not found' — "
        "that is expected. Use ÖKOBAUDAT (Inventory tab) for the live, hosted data source."
    )
    status = discover_openlca()
    col1, col2, col3 = st.columns(3)
    col1.metric("App found", "yes" if status.app_found else "no")
    col2.metric("Workspace found", "yes" if status.workspace_found else "no")
    col3.metric("Databases detected", len(status.database_names))
    st.code(status.app_path)
    st.code(status.workspace_path)
    if status.database_names:
        db_name = st.selectbox("Database", status.database_names)
        st.write("IPC command")
        st.code(" ".join(ipc_command(db_name)))
        client = OpenLCAIPCClient()
        if st.button("Check running IPC server"):
            if client.is_available():
                st.success("openLCA IPC server responded.")
            else:
                st.warning("No running IPC server responded on http://127.0.0.1:8080.")
    else:
        st.info("No openLCA database folder was detected in ~/openLCA-data-1.4. Import or create a database in openLCA, then this app can connect through the bundled IPC server.")


def render_intro() -> None:
    st.title("FOOTE — Footprint Operations, Outputs & Total Emissions Calculator")
    st.markdown(
        """
**Early-stage whole-life carbon screening for buildings**, built by **Upasana Sen**.

Enter element quantities and see global warming potential (kg CO₂e) by **EN 15978**
module. The whole-life total covers **A1–A3** (product), **A4** (transport to site),
**A5** (wastage), **B6** (operational energy), and **C1–C4** (end of life).
**Module D** is shown separately, beyond the system boundary, and is not added to that total.

This session opens on a **1,000 m² office** (concrete frame, plus a CLT alternative in Compare).
The factors are the bundled generic seeds: indicative only, not verified EPDs.
**B6 stays 0** until you type a grid factor or apply a dated preset.
ÖKOBAUDAT needs the internet and no key. EC3 is optional and stays off without an API key.
This is a screening tool, not a certified EN 15978 assessment.
        """
    )


def main() -> None:
    init_state()
    sidebar()
    render_intro()

    project = current_project()
    results_tab, compare_tab, inventory_tab, setup_tab, export_tab, openlca_tab = st.tabs(
        ["Results", "Compare", "Inventory", "Setup", "Export", "openLCA"]
    )
    with setup_tab:
        project = render_setup(project)
    with inventory_tab:
        project = render_inventory(project)
    set_current_project(project)
    with results_tab:
        result = render_results(project)
    with compare_tab:
        render_compare()
    with export_tab:
        render_export(project, calculate_project(project))
    with openlca_tab:
        render_openlca()


if __name__ == "__main__":
    main()
