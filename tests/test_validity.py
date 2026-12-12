import unittest
from datetime import date

from lca.engine import calculate_project
from lca.models import EmissionFactorSet, LineItem, Project, module_dict
from lca.validity import assess_line_items, end_date_of

TODAY = date(2026, 12, 12)


def epd_item(valid_until, basis="", notes="", source_type="epd", name="Board"):
    modules = module_dict()
    modules["A1A3"] = 2.0
    factor = EmissionFactorSet(
        record_id="epd-1",
        source="ÖKOBAUDAT (soda4LCA)",
        source_type=source_type,
        declared_unit="kg",
        gwp_by_module=modules,
        material_name=name,
        valid_until=valid_until,
        validity_basis=basis,
        notes=notes,
    )
    return LineItem(material_name=name, quantity=10, unit="kg", factor=factor)


class ValidityTests(unittest.TestCase):
    def test_year_only_dates_run_through_december(self):
        self.assertEqual(end_date_of("2026"), date(2026, 12, 31))
        self.assertEqual(end_date_of("2026-02"), date(2026, 2, 28))
        self.assertEqual(end_date_of("2026-12-12"), date(2026, 12, 12))
        self.assertEqual(end_date_of("2026-02-24T00:00:00Z"), date(2026, 2, 24))

    def test_expired_epd_is_a_warning_and_stays_in_the_total(self):
        project = Project(name="p", line_items=[epd_item("2020", basis="dataSetValidUntil")])
        result = calculate_project(project)
        self.assertEqual(len(result.expired_epd_warnings), 1)
        self.assertIn("expired on 2020", result.expired_epd_warnings[0])
        self.assertEqual(result.reference_year_notes, [])
        self.assertAlmostEqual(result.module_totals["A1A3"], 20.0)
        self.assertFalse(any("expired" in warning for warning in result.warnings))

    def test_current_year_and_future_year_are_not_expired(self):
        for value in ("2026", "2028", "2026-12-12", "2030-01-01T00:00:00Z"):
            findings = assess_line_items([epd_item(value, basis="dataSetValidUntil")], today=TODAY)
            self.assertEqual(findings.expired, [], value)

    def test_iso_date_in_the_past_is_expired(self):
        findings = assess_line_items(
            [epd_item("2026-02-24T00:00:00Z", basis="valid_until")], today=TODAY
        )
        self.assertEqual(len(findings.expired), 1)
        self.assertIn("2026-02-24", findings.expired[0])

    def test_reference_year_fallback_is_a_milder_note(self):
        item = epd_item("2020", basis="referenceYear", notes="valid_until shows the reference year instead")
        findings = assess_line_items([item], today=TODAY)
        self.assertEqual(findings.expired, [])
        self.assertEqual(len(findings.reference_year_notes), 1)
        note = findings.reference_year_notes[0]
        self.assertIn("not a validity date", note)
        self.assertIn("not an expiry date", note)
        self.assertIn("2020", note)

    def test_note_phrase_alone_is_enough_to_keep_the_milder_note(self):
        item = epd_item("2019", notes="No dataSetValidUntil in source; valid_until shows the reference year instead.")
        findings = assess_line_items([item], today=TODAY)
        self.assertEqual(findings.expired, [])
        self.assertEqual(len(findings.reference_year_notes), 1)

    def test_generic_rows_are_not_validity_warned(self):
        item = epd_item("2010", source_type="generic")
        findings = assess_line_items([item], today=TODAY)
        self.assertEqual(findings.expired, [])
        self.assertEqual(findings.reference_year_notes, [])

    def test_unreadable_date_is_a_note_not_an_expiry(self):
        findings = assess_line_items([epd_item("sometime", basis="dataSetValidUntil")], today=TODAY)
        self.assertEqual(findings.expired, [])
        self.assertEqual(len(findings.unreadable_notes), 1)


if __name__ == "__main__":
    unittest.main()
