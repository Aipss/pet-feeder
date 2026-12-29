"""Validate the PetFeeder model against the local OneNET console template."""

from decimal import Decimal
import json
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[2]


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key}")
        result[key] = value
    return result


class ThingModelTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = json.loads((ROOT / "docs/onenet_thing_model.json").read_text(encoding="utf-8"),
                               object_pairs_hook=unique_keys)
        cls.template = json.loads((ROOT / "thingmodel-json-import.json").read_text(encoding="utf-8"))

    def check_parameter(self, param):
        self.assertRegex(param["identifier"], r"^[A-Za-z_][A-Za-z0-9_]*$")
        self.assertTrue(param["name"].strip())
        datatype = param["dataType"]
        self.assertEqual(set(datatype), {"type", "specs"})
        kind, specs = datatype["type"], datatype["specs"]
        if kind == "bool":
            self.assertEqual(set(specs), {"true", "false"})
            self.assertTrue(all(isinstance(label, str) and label for label in specs.values()))
        elif kind == "string":
            self.assertEqual(set(specs), {"length"})
            self.assertRegex(specs["length"], r"^[1-9][0-9]*$")
        else:
            self.assertIn(kind, {"int32", "int64", "double"})
            self.assertEqual(set(specs), {"min", "max", "step", "unit"})
            self.assertTrue(all(isinstance(value, str) for value in specs.values()))
            low, high, step = (Decimal(specs[key]) for key in ("min", "max", "step"))
            self.assertTrue(all(value.is_finite() for value in (low, high, step)))
            self.assertLessEqual(low, high)
            self.assertGreater(step, 0)
            if kind in {"int32", "int64"}:
                bits = int(kind[3:])
                self.assertGreaterEqual(low, -(2 ** (bits - 1)))
                self.assertLess(high, 2 ** (bits - 1))
                for value in (low, high, step):
                    self.assertEqual(value, value.to_integral_value())

    def test_console_template_shape(self):
        self.assertEqual(set(self.model), set(self.template))
        identifiers = set()
        for section, features in self.model.items():
            expected_keys = set(self.template[section][0])
            for feature in features:
                with self.subTest(identifier=feature["identifier"]):
                    self.assertEqual(set(feature), expected_keys)
                    self.assertEqual(feature["functionType"], "u")
                    self.assertIsInstance(feature["desc"], str)
                    self.assertTrue(feature["name"].strip())
                    self.assertNotIn(feature["identifier"], identifiers)
                    identifiers.add(feature["identifier"])
                    if section == "properties":
                        self.assertEqual(feature["accessMode"], "r")
                        self.check_parameter(feature)
                        continue
                    fields = ("outputData",) if section == "events" else ("input", "output")
                    for field in fields:
                        sample = self.template[section][0][field][0]
                        params = feature[field]
                        self.assertIsInstance(params, list)
                        self.assertTrue(params)
                        self.assertEqual(len(params), len({p["identifier"] for p in params}))
                        for param in params:
                            self.assertEqual(set(param), set(sample))
                            self.check_parameter(param)

    def test_model_contract(self):
        properties = {p["identifier"] for p in self.model["properties"]}
        self.assertEqual(properties, {
            "pet_present", "vision_valid", "bowl_weight_g", "bowl_weight_valid",
            "hopper_weight_g", "hopper_weight_valid", "temperature_c", "humidity_rh",
            "environment_valid", "auto_feeding_enabled", "feeding_active", "feeding_state",
            "daily_feeding_count", "daily_feeding_g", "cooldown_remaining_s", "fault_active",
            "fault_reason", "time_valid", "wifi_rssi",
        })
        self.assertEqual({e["identifier"]: e["eventType"] for e in self.model["events"]},
                         {"device_fault": "error", "feeding_result": "info"})
        inputs = {
            "feed_once": {"request_id": "string", "target_g": "double", "created_utc": "int64"},
            "cancel_feed": {"request_id": "string", "target_id": "string", "created_utc": "int64"},
        }
        self.assertEqual({s["identifier"] for s in self.model["services"]}, set(inputs))
        for service in self.model["services"]:
            self.assertEqual(service["callType"], "sync")
            self.assertEqual({p["identifier"]: p["dataType"]["type"] for p in service["input"]},
                             inputs[service["identifier"]])
            self.assertEqual([(p["identifier"], p["dataType"]["type"]) for p in service["output"]],
                             [("status", "int32")])


if __name__ == "__main__":
    unittest.main()
