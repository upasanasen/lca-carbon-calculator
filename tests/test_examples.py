import unittest

from lca.engine import calculate_project
from lca.examples import OPTION_A_NAME, OPTION_B_NAME, worked_example_projects
from lca.grid_factors import (
    EGRID2023_NATIONAL_KGCO2E_PER_KWH,
    EGRID2023_NATIONAL_LB_CO2E_PER_MWH,
    GRID_PRESETS,
    NO_PRESET_LABEL,
    POUND_KG,
    apply_grid_preset,
    preset_by_id,
)
from lca.models import Project


class WorkedExampleTests(unittest.TestCase):
    def setUp(self):
        self.projects = worked_example_projects()
        self.option_a = self.projects[OPTION_A_NAME]
        self.option_b = self.projects[OPTION_B_NAME]

    def test_two_options_for_compare(self):
        self.assertEqual(set(self.projects), {OPTION_A_NAME, OPTION_B_NAME})
        self.assertGreaterEqual(len(self.option_a.line_items), 5)
        elements_a = {item.element_name for item in self.option_a.line_items}
        self.assertIn("Frame", elements_a)
        self.assertIn("Reinforcement", elements_a)
        self.assertIn("Foundations", elements_a)
        frame_b = next(item for item in self.option_b.line_items if item.element_name == "Frame")
        self.assertIn("timber", frame_b.material_name.lower())
        self.assertTrue(all(item.factor.source_type == "generic" for item in self.option_a.line_items))

    def test_b6_stays_zero_and_no_preset_is_applied(self):
        for project in (self.option_a, self.option_b):
            self.assertEqual(project.grid_emission_factor_kgco2e_kwh, 0.0)
            self.assertNotIn("DESNZ", project.grid_factor_source)
            self.assertNotIn("Umweltbundesamt", project.grid_factor_source)
            self.assertNotIn("eGRID", project.grid_factor_source)
            result = calculate_project(project)
            self.assertEqual(result.module_totals["B6"], 0.0)
            self.assertEqual(result.a4_omitted_rows, 0)
            self.assertEqual(result.module_d_declared_rows, 0)

    def test_pinned_screening_totals_are_not_the_prd_15100_example(self):
        result_a = calculate_project(self.option_a)
        result_b = calculate_project(self.option_b)
        # Concrete 350 t × 0.12, rebar 12 t × 1.5, wool 3 t × 1.2,
        # glazing 400 m² × 20 kg/m² × 1.1, gypsum 6 t × 0.25.
        self.assertAlmostEqual(result_a.module_totals["A1A3"], 73900)
        self.assertAlmostEqual(result_b.module_totals["A1A3"], 50500)
        self.assertNotAlmostEqual(result_a.total_gwp, 15100)
        self.assertNotEqual(result_a.total_gwp, result_b.total_gwp)
        glazing = next(row for row in result_a.rows if row.element_name == "Glazing")
        self.assertAlmostEqual(glazing.mass_kg, 8000)
        self.assertAlmostEqual(glazing.module_gwps["A4"], 40)


class GridPresetTests(unittest.TestCase):
    def test_presets_are_explicit_and_cited(self):
        self.assertTrue(NO_PRESET_LABEL.startswith("No preset"))
        ids = [preset.preset_id for preset in GRID_PRESETS]
        labels = [preset.label for preset in GRID_PRESETS]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(len(labels), len(set(labels)))
        self.assertGreaterEqual(len(GRID_PRESETS), 3)
        for preset in GRID_PRESETS:
            self.assertGreater(preset.kgco2e_per_kwh, 0)
            self.assertGreaterEqual(preset.data_year, 2023)
            self.assertTrue(preset.url.startswith("https://"))
            self.assertIn(str(preset.data_year), preset.citation)
            self.assertIn(preset.url, preset.citation)

    def test_published_figures_are_not_recombined(self):
        uk_consumed = preset_by_id("uk-desnz-2026-consumed-2025")
        uk_generated = preset_by_id("uk-desnz-2026-generated-2025")
        germany = preset_by_id("de-uba-2026-upstream-2023")
        usa = preset_by_id("us-epa-egrid2023-rev2-output")
        self.assertEqual(uk_consumed.kgco2e_per_kwh, 0.14396)
        self.assertEqual(uk_generated.kgco2e_per_kwh, 0.13096)
        # 0.13096 + 0.01299 = 0.14395, which is not the published consumed total.
        self.assertNotEqual(uk_consumed.kgco2e_per_kwh, uk_generated.kgco2e_per_kwh + 0.01299)
        self.assertEqual(germany.kgco2e_per_kwh, 0.442)
        self.assertIn("442", germany.citation)
        self.assertIn("2023", germany.citation)
        self.assertAlmostEqual(
            usa.kgco2e_per_kwh,
            EGRID2023_NATIONAL_LB_CO2E_PER_MWH * POUND_KG / 1000.0,
        )
        self.assertEqual(usa.kgco2e_per_kwh, EGRID2023_NATIONAL_KGCO2E_PER_KWH)
        self.assertIn("770.884", usa.citation)

    def test_apply_is_opt_in(self):
        project = Project(name="p")
        self.assertEqual(project.grid_emission_factor_kgco2e_kwh, 0.0)
        apply_grid_preset(project, "uk-desnz-2026-generated-2025")
        self.assertEqual(project.grid_emission_factor_kgco2e_kwh, 0.13096)
        self.assertIn("0.13096", project.grid_factor_source)
        self.assertIn("https://", project.grid_factor_source)
        with self.assertRaises(KeyError):
            apply_grid_preset(project, "invented-grid")


if __name__ == "__main__":
    unittest.main()
