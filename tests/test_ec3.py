"""EC3 / openEPD parser tests. The fixture follows the public openEPD shape and never touches the network."""

import os
import unittest

import requests

from lca.factors.ec3 import (
    Ec3Adapter,
    Ec3NotConfigured,
    Ec3RequestError,
    build_omf,
    parse_openepd,
    parse_search_response,
    resolve_ec3_api_key,
)


def _measurement(mean, unit="kgCO2e"):
    return {"mean": mean, "unit": unit, "dist": "log-normal"}


EPD = {
    "id": "ec3example1",
    "doctype": "openEPD",
    "product_name": "Ready-mix concrete 30 MPa",
    "declared_unit": {"qty": 1.0, "unit": "m3"},
    "kg_per_declared_unit": 2400,
    "valid_until": "2028-06-01T00:00:00Z",
    "applicable_in": ["DE"],
    "impacts": {
        "TRACI 2.1": {
            "gwp": {"A1A2A3": _measurement(999.0)},
        },
        "EF 3.1": {
            "gwp": {
                "A1A2A3": _measurement(300.0),
                "A4": _measurement(9.0),
                "A5": _measurement(4.0),
                "B6": _measurement(8.0),
                "C1": _measurement(1.0),
                "C3": _measurement(10.0),
                "C4": _measurement(5.0),
                "D": _measurement(-20.0),
                "C_scenarios": [],
            }
        },
    },
}

SEARCH = {
    "payload": [EPD],
    "meta": {"paging": {"page_size": 5, "total_count": 12, "total_pages": 3}},
}


class _Response:
    def __init__(self, payload, status=200):
        self._payload = payload
        self.status_code = status

    def raise_for_status(self):
        if self.status_code >= 400:
            error = requests.HTTPError(f"status {self.status_code}")
            error.response = self
            raise error

    def json(self):
        return self._payload


class _Session:
    def __init__(self, payload, status=200):
        self.payload = payload
        self.status = status
        self.calls = []

    def request(self, method, url, params=None, headers=None, timeout=None):
        self.calls.append({"method": method, "url": url, "params": params, "headers": headers})
        return _Response(self.payload, self.status)


class ExplodingSession:
    def request(self, *args, **kwargs):
        raise AssertionError("EC3 was called without a key")


class OpenEpdParserTests(unittest.TestCase):
    def test_prefers_ef_and_keeps_d_out_of_the_ac_modules(self):
        factor = parse_openepd(EPD, record_id="ec3example1")
        self.assertEqual(factor.material_name, "Ready-mix concrete 30 MPa")
        self.assertEqual(factor.declared_unit, "m3")
        self.assertEqual(factor.source_type, "epd")
        self.assertEqual(factor.validity_basis, "valid_until")
        self.assertEqual(factor.valid_until, "2028-06-01T00:00:00Z")
        self.assertAlmostEqual(factor.gwp_by_module["A1A3"], 300.0)  # EF, not the TRACI 999
        self.assertAlmostEqual(factor.gwp_by_module["C3"], 10.0)
        self.assertAlmostEqual(factor.gwp_by_module["C4"], 5.0)
        self.assertAlmostEqual(factor.gwp_by_module["A4"], 0.0)
        self.assertAlmostEqual(factor.gwp_by_module["A5"], 0.0)
        self.assertAlmostEqual(factor.gwp_by_module["B6"], 0.0)
        self.assertAlmostEqual(factor.module_d, -20.0)
        self.assertNotIn("D", factor.gwp_by_module)
        self.assertIn("EF 3.1", factor.notes)
        self.assertIn("TRACI 2.1", factor.notes)
        self.assertIn("Building Transparency", factor.citation)
        self.assertIn("https://buildingtransparency.org/epds/ec3example1", factor.citation)
        self.assertAlmostEqual(factor.__dict__["density_kg_per_m3_hint"], 2400.0)

    def test_separate_a1_a2_a3_are_summed_and_qty_is_normalised(self):
        detail = {
            "id": "ec3qty",
            "product_name": "Panel",
            "declared_unit": {"qty": 2, "unit": "m2"},
            "kg_per_declared_unit": 40,
            "impacts": {
                "gwp": {
                    "A1": _measurement(4),
                    "A2": _measurement(1),
                    "A3": _measurement(5),
                    "D": _measurement(-2),
                }
            },
        }
        factor = parse_openepd(detail)
        self.assertEqual(factor.declared_unit, "m2")
        self.assertAlmostEqual(factor.gwp_by_module["A1A3"], 5.0)  # 10 / qty 2
        self.assertAlmostEqual(factor.module_d, -1.0)
        self.assertAlmostEqual(factor.__dict__["mass_per_area_kg_m2_hint"], 20.0)
        self.assertIn("normalised", factor.notes)

    def test_missing_gwp_does_not_raise(self):
        factor = parse_openepd({"id": "empty", "product_name": "Unknown", "declared_unit": "kg"})
        self.assertEqual(factor.declared_unit, "kg")
        self.assertAlmostEqual(factor.gwp_by_module["A1A3"], 0.0)
        self.assertIsNone(factor.module_d)
        self.assertIn("No GWP impact set", factor.notes)

    def test_search_response_shape(self):
        records, total = parse_search_response(SEARCH)
        self.assertEqual(total, 12)
        self.assertEqual(records[0]["id"], "ec3example1")

    def test_unexpected_search_shape_is_an_error(self):
        with self.assertRaises(Ec3RequestError):
            parse_search_response({"items": [EPD]})


class Ec3AdapterOfflineTests(unittest.TestCase):
    def test_no_key_does_not_touch_the_network(self):
        adapter = Ec3Adapter(api_key="", session=ExplodingSession())
        self.assertFalse(adapter.configured)
        with self.assertRaises(Ec3NotConfigured):
            adapter.search("concrete")
        with self.assertRaises(Ec3NotConfigured):
            adapter.get("ec3example1")

    def test_search_uses_the_documented_endpoint(self):
        session = _Session(SEARCH)
        adapter = Ec3Adapter(api_key="test-key", session=session)
        candidates = adapter.search("concrete", limit=5)
        self.assertEqual(adapter.total_count, 12)
        self.assertEqual(len(candidates), 1)
        self.assertEqual(candidates[0].record_id, "ec3example1")
        self.assertAlmostEqual(candidates[0].preview_gwp_a1a3, 300.0)
        self.assertEqual(candidates[0].valid_until, "2028-06-01T00:00:00Z")
        call = session.calls[0]
        self.assertTrue(call["url"].endswith("/v2/epds/search"))
        self.assertIn('search("concrete")', call["params"]["omf"])
        self.assertEqual(call["params"]["page_size"], 5)
        self.assertEqual(call["headers"]["Authorization"], "Bearer test-key")
        self.assertNotIn("test-key", call["url"])

    def test_get_parses_the_epd_object(self):
        session = _Session(EPD)
        adapter = Ec3Adapter(api_key="test-key", session=session)
        factor = adapter.get("ec3example1")
        self.assertTrue(session.calls[0]["url"].endswith("/epds/ec3example1"))
        self.assertAlmostEqual(factor.module_d, -20.0)
        self.assertAlmostEqual(factor.gwp_by_module["A4"], 0.0)

    def test_http_error_stays_a_request_error(self):
        session = _Session({"detail": "nope"}, status=401)
        adapter = Ec3Adapter(api_key="test-key", session=session)
        with self.assertRaises(Ec3RequestError) as caught:
            adapter.search("concrete")
        self.assertIn("401", str(caught.exception))

    def test_blank_query_does_not_call_the_api(self):
        session = _Session(SEARCH)
        adapter = Ec3Adapter(api_key="test-key", session=session)
        self.assertEqual(adapter.search("   "), [])
        self.assertEqual(session.calls, [])

    def test_omf_strips_quotes(self):
        self.assertNotIn('""', build_omf('con"crete'))
        self.assertIn("con crete", build_omf('con"crete'))


class Ec3KeyResolutionTests(unittest.TestCase):
    def test_environment_variable_is_read(self):
        previous = os.environ.get("EC3_API_KEY")
        os.environ["EC3_API_KEY"] = "from-env"
        try:
            self.assertEqual(resolve_ec3_api_key(), "from-env")
        finally:
            if previous is None:
                os.environ.pop("EC3_API_KEY", None)
            else:
                os.environ["EC3_API_KEY"] = previous

    def test_opene_pd_token_is_the_second_name(self):
        previous_ec3 = os.environ.pop("EC3_API_KEY", None)
        previous_open = os.environ.get("OPENEPD_API_TOKEN")
        os.environ["OPENEPD_API_TOKEN"] = "from-openepd"
        try:
            self.assertEqual(resolve_ec3_api_key(), "from-openepd")
        finally:
            if previous_ec3 is None:
                os.environ.pop("EC3_API_KEY", None)
            else:
                os.environ["EC3_API_KEY"] = previous_ec3
            if previous_open is None:
                os.environ.pop("OPENEPD_API_TOKEN", None)
            else:
                os.environ["OPENEPD_API_TOKEN"] = previous_open


if __name__ == "__main__":
    unittest.main()
