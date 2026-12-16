"""Streamlit AppTest for the worked example, grid preset, and EPD warnings.

No network. EC3 stays unconfigured, so the run must not call it.
"""

import unittest
from pathlib import Path

from streamlit.testing.v1 import AppTest

from lca.grid_factors import preset_by_id

APP_PATH = str(Path(__file__).resolve().parents[1] / "app.py")


class AppFlowTests(unittest.TestCase):
    def test_worked_example_preset_and_validity_warnings(self):
        at = AppTest.from_file(APP_PATH, default_timeout=90)
        at.run()
        self.assertEqual(at.exception, [])
        self.assertEqual(at.session_state["current_project_name"], "Worked example A - concrete office")
        self.assertEqual(
            at.session_state["projects"]["Worked example A - concrete office"].gross_floor_area_m2,
            1000,
        )
        self.assertEqual(
            at.session_state["projects"]["Worked example A - concrete office"].grid_emission_factor_kgco2e_kwh,
            0.0,
        )
        self.assertTrue(any("Upasana Sen" in block.value for block in at.markdown))
        self.assertTrue(any("Load example project" == button.label for button in at.sidebar.button))

        at.sidebar.button(key="load_worked_example").click().run()
        self.assertEqual(at.exception, [])
        projects = at.session_state["projects"]
        self.assertEqual(
            set(projects),
            {"Worked example A - concrete office", "Worked example B - CLT office"},
        )
        option_a = projects["Worked example A - concrete office"]
        option_b = projects["Worked example B - CLT office"]
        self.assertEqual(option_a.grid_emission_factor_kgco2e_kwh, 0.0)
        self.assertEqual(option_b.grid_emission_factor_kgco2e_kwh, 0.0)
        self.assertEqual(
            [item.element_name for item in option_a.line_items],
            ["Foundations", "Frame", "Reinforcement", "Insulation", "Glazing", "Linings"],
        )

        preset = preset_by_id("uk-desnz-2026-generated-2025")
        at.selectbox(key="grid_preset_choice").set_value(preset.label).run()
        self.assertEqual(at.exception, [])
        self.assertEqual(option_a.grid_emission_factor_kgco2e_kwh, 0.0)

        at.button(key="apply_grid_preset").click().run()
        self.assertEqual(at.exception, [])
        option_a = at.session_state["projects"]["Worked example A - concrete office"]
        option_b = at.session_state["projects"]["Worked example B - CLT office"]
        self.assertEqual(option_a.grid_emission_factor_kgco2e_kwh, 0.13096)
        self.assertIn("DESNZ", option_a.grid_factor_source)
        self.assertEqual(option_b.grid_emission_factor_kgco2e_kwh, 0.0)

        option_a.line_items[0].factor.source_type = "epd"
        option_a.line_items[0].factor.valid_until = "2020"
        option_a.line_items[0].factor.validity_basis = "dataSetValidUntil"
        option_a.line_items[0].factor.record_id = "expired-1"
        option_a.line_items[1].factor.source_type = "epd"
        option_a.line_items[1].factor.valid_until = "2018"
        option_a.line_items[1].factor.validity_basis = "referenceYear"
        option_a.line_items[1].factor.record_id = "ref-1"
        at.run()
        self.assertEqual(at.exception, [])
        self.assertTrue(any("expired on 2020" in error.value for error in at.error))
        self.assertTrue(any("not a validity date" in caption.value for caption in at.caption))
        self.assertFalse(any("expired on 2018" in error.value for error in at.error))
        self.assertTrue(any("beyond the system boundary" in block.value.lower() for block in at.markdown))
        self.assertTrue(any("EC3 is an optional source" in info.value for info in at.info))


if __name__ == "__main__":
    unittest.main()
