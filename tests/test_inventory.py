import unittest
import warnings
from datetime import datetime, timezone

from lca.inventory import frame_to_line_items, line_items_to_frame
from lca.models import EmissionFactorSet, LineItem, Project, module_dict


class ModelRoundTripTests(unittest.TestCase):
    def test_created_at_is_timezone_aware_utc(self):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always", DeprecationWarning)
            project = Project(name="p")
        self.assertFalse(any("utcnow" in str(item.message) for item in caught))
        parsed = datetime.fromisoformat(project.created_at)
        self.assertIsNotNone(parsed.tzinfo)
        self.assertEqual(parsed.utcoffset().total_seconds(), 0)
        self.assertEqual(parsed.tzinfo, timezone.utc)

    def test_new_fields_survive_json(self):
        modules = module_dict()
        modules["A1A3"] = 1.0
        factor = EmissionFactorSet(
            record_id="uuid-1",
            source="ÖKOBAUDAT (soda4LCA)",
            source_type="epd",
            declared_unit="m2",
            gwp_by_module=modules,
            material_name="Board",
            valid_until="2028",
            validity_basis="dataSetValidUntil",
            notes="check the date",
            module_d=-3.5,
            geography="DE",
        )
        item = LineItem(
            material_name="Board",
            quantity=12,
            unit="m2",
            thickness_m=0.018,
            mass_per_area_kg_m2=14.5,
            factor=factor,
        )
        restored = Project.from_dict(Project(name="p", line_items=[item]).to_dict())
        got = restored.line_items[0]
        self.assertAlmostEqual(got.thickness_m, 0.018)
        self.assertAlmostEqual(got.mass_per_area_kg_m2, 14.5)
        self.assertAlmostEqual(got.factor.module_d, -3.5)
        self.assertEqual(got.factor.valid_until, "2028")
        self.assertEqual(got.factor.validity_basis, "dataSetValidUntil")
        self.assertNotIn("D", got.factor.gwp_by_module)


class InventoryFrameTests(unittest.TestCase):
    def test_editor_round_trip_keeps_validity_and_mass_fields(self):
        modules = module_dict()
        modules["A1A3"] = 4.0
        factor = EmissionFactorSet(
            record_id="epd-keep",
            source="EC3 / openEPD (Building Transparency)",
            source_type="epd",
            declared_unit="m2",
            gwp_by_module=modules,
            material_name="Cladding",
            valid_until="2024-01-01",
            validity_basis="valid_until",
            notes="reference year instead should not be invented here",
            module_d=0.0,
            citation="cite",
            geography="US",
        )
        item = LineItem(
            material_name="Cladding",
            quantity=8,
            unit="m2",
            thickness_m=0.02,
            mass_per_area_kg_m2=18,
            factor=factor,
            notes="row note",
        )
        restored = frame_to_line_items(line_items_to_frame([item]))
        self.assertEqual(len(restored), 1)
        got = restored[0]
        self.assertEqual(got.factor.record_id, "epd-keep")
        self.assertEqual(got.factor.valid_until, "2024-01-01")
        self.assertEqual(got.factor.validity_basis, "valid_until")
        self.assertEqual(got.factor.module_d, 0.0)
        self.assertAlmostEqual(got.thickness_m, 0.02)
        self.assertAlmostEqual(got.mass_per_area_kg_m2, 18)
        self.assertEqual(got.notes, "row note")
        self.assertIn("not be invented", got.factor.notes)


if __name__ == "__main__":
    unittest.main()
