"""A4 transport omissions must be visible in the project result.

Area- and count-based line items with no density have no derivable mass, so
A4 transport cannot be calculated and is left at zero. The engine used to
filter those per-row warnings out of the project-level list and put nothing
in their place, so the Results view showed an A4 total that silently excluded
every such row. These tests pin the aggregated warning and the coverage fields.
"""

import unittest

from lca.engine import calculate_project
from lca.models import EmissionFactorSet, LineItem, Project, module_dict


def factor(declared_unit="kg", **values):
    modules = module_dict()
    modules.update(values)
    return EmissionFactorSet(
        record_id=f"test-{declared_unit}",
        source="test",
        source_type="override",
        declared_unit=declared_unit,
        gwp_by_module=modules,
        material_name="Test",
    )


def mass_item(name="Rebar"):
    return LineItem(material_name=name, quantity=1000, unit="kg",
                    transport_distance_km=50, factor=factor(A1A3=1.5))


def area_item(name="Glazing", density=None, thickness=None, mass_per_area=None, declared_unit="m2"):
    return LineItem(
        material_name=name,
        quantity=200,
        unit="m2",
        density_kg_per_m3=density,
        thickness_m=thickness,
        mass_per_area_kg_m2=mass_per_area,
        transport_distance_km=50,
        factor=factor(declared_unit=declared_unit, A1A3=30.0),
    )


class A4CoverageTests(unittest.TestCase):
    def test_area_item_without_density_is_counted_and_warned(self):
        project = Project(name="p", line_items=[mass_item(), area_item()])
        result = calculate_project(project)

        self.assertEqual(result.a4_omitted_rows, 1)
        self.assertEqual(result.a4_omitted_materials, ["Glazing"])
        self.assertEqual(result.included_rows, 2)
        a4_lines = [w for w in result.warnings if w.startswith("A4 transport omitted")]
        self.assertEqual(len(a4_lines), 1, result.warnings)
        self.assertIn("1 of 2 included rows", a4_lines[0])
        self.assertIn("Glazing", a4_lines[0])

    def test_omitted_row_still_contributes_its_other_modules(self):
        """Omission is of A4 only; the row is not excluded from the totals."""
        project = Project(name="p", line_items=[area_item()])
        result = calculate_project(project)
        self.assertFalse(result.rows[0].excluded)
        self.assertAlmostEqual(result.module_totals["A1A3"], 200 * 30.0)
        self.assertEqual(result.module_totals["A4"], 0.0)

    def test_all_mass_items_produce_no_a4_warning(self):
        project = Project(name="p", line_items=[mass_item("a"), mass_item("b")])
        result = calculate_project(project)
        self.assertEqual(result.a4_omitted_rows, 0)
        self.assertEqual(result.a4_omitted_materials, [])
        self.assertFalse(any(w.startswith("A4 transport omitted") for w in result.warnings))
        self.assertGreater(result.module_totals["A4"], 0.0)

    def test_excluded_rows_are_not_counted_as_a4_omissions(self):
        """A row that failed unit conversion is reported as excluded, not as an A4 gap."""
        bad = LineItem(material_name="Mystery", quantity=5, unit="m3",
                       factor=factor(declared_unit="kg", A1A3=1.0))  # no density -> cannot convert
        project = Project(name="p", line_items=[bad, mass_item()])
        result = calculate_project(project)
        self.assertTrue(result.rows[0].excluded)
        self.assertEqual(result.a4_omitted_rows, 0)
        self.assertEqual(result.included_rows, 1)
        self.assertTrue(any(w.startswith("Mystery excluded") for w in result.warnings))

    def test_per_row_a4_warnings_are_rolled_up_not_repeated(self):
        items = [area_item(f"Panel {i}") for i in range(8)]
        result = calculate_project(Project(name="p", line_items=items))
        a4_lines = [w for w in result.warnings if "A4 transport" in w]
        self.assertEqual(len(a4_lines), 1)
        self.assertIn("8 of 8 included rows", a4_lines[0])
        self.assertIn("…", a4_lines[0], "long lists should be truncated in the message")
        self.assertEqual(len(result.a4_omitted_materials), 8, "the full list stays on the result")

    def test_density_alone_does_not_give_an_area_item_a_mass(self):
        with_density = area_item(density=2500)
        result = calculate_project(Project(name="p", line_items=[with_density]))
        # Density is kg/m³. Without a thickness it still cannot turn m² into mass.
        self.assertEqual(result.a4_omitted_rows, 1)
        self.assertIsNone(result.rows[0].mass_kg)
        self.assertEqual(result.module_totals["A4"], 0.0)

    def test_thickness_and_density_include_an_area_item_in_a4(self):
        # 200 m² × 0.01 m × 2500 kg/m³ = 5000 kg = 5 t; 5 × 50 km × 0.1 = 25 kg CO2e.
        item = area_item(density=2500, thickness=0.01)
        result = calculate_project(Project(name="p", line_items=[item]))
        self.assertEqual(result.a4_omitted_rows, 0)
        self.assertAlmostEqual(result.rows[0].mass_kg, 5000)
        self.assertAlmostEqual(result.module_totals["A4"], 25)
        self.assertAlmostEqual(result.module_totals["A1A3"], 200 * 30.0)

    def test_thickness_without_density_still_omits_a4(self):
        result = calculate_project(Project(name="p", line_items=[area_item(thickness=0.01)]))
        self.assertFalse(result.rows[0].excluded)
        self.assertEqual(result.a4_omitted_rows, 1)
        self.assertEqual(result.module_totals["A4"], 0.0)

    def test_mass_per_area_includes_an_area_item_in_a4(self):
        # 200 m² × 20 kg/m² = 4000 kg = 4 t; 4 × 50 km × 0.1 = 20 kg CO2e.
        result = calculate_project(Project(name="p", line_items=[area_item(mass_per_area=20)]))
        self.assertEqual(result.a4_omitted_rows, 0)
        self.assertAlmostEqual(result.rows[0].mass_kg, 4000)
        self.assertAlmostEqual(result.module_totals["A4"], 20)

    def test_mass_per_area_wins_over_thickness_and_density(self):
        item = area_item(density=2500, thickness=0.01, mass_per_area=20)
        result = calculate_project(Project(name="p", line_items=[item]))
        self.assertAlmostEqual(result.rows[0].mass_kg, 4000)
        self.assertAlmostEqual(result.module_totals["A4"], 20)
        self.assertTrue(any("Mass per area was used" in warning for warning in result.rows[0].warnings))

    def test_area_quantity_against_a_mass_factor_without_mass_data_is_excluded(self):
        item = area_item(declared_unit="kg")
        result = calculate_project(Project(name="p", line_items=[item]))
        self.assertTrue(result.rows[0].excluded)
        self.assertEqual(result.a4_omitted_rows, 0)

    def test_mass_per_area_converts_an_area_quantity_onto_a_per_kg_factor(self):
        item = area_item(declared_unit="kg", mass_per_area=20)
        result = calculate_project(Project(name="p", line_items=[item]))
        self.assertFalse(result.rows[0].excluded)
        self.assertAlmostEqual(result.rows[0].declared_quantity, 4000)
        self.assertAlmostEqual(result.rows[0].mass_kg, 4000)
        self.assertAlmostEqual(result.module_totals["A1A3"], 4000 * 30.0)
        self.assertAlmostEqual(result.module_totals["A4"], 20)


if __name__ == "__main__":
    unittest.main()
