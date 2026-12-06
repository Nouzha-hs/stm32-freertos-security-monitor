#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Suite de tests unitaires et d'intégration pour le projet STM32 + FreeRTOS Security Monitor.
Exécution : python -m unittest discover -s tests -v
"""

import os
import sys
import unittest

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
PC_CLIENT_DIR = os.path.join(ROOT_DIR, "pc_client")
ML_DIR = os.path.join(ROOT_DIR, "ml_perspective")

for path in (PC_CLIENT_DIR, ML_DIR):
    if path not in sys.path:
        sys.path.insert(0, path)

from telemetry_parser import parse_telemetry_line, should_trigger_alert
from tinyml_live_bridge import train_tinyml_model, predict_system_state


class TestTelemetryParser(unittest.TestCase):
    def test_nominal_line_with_miss(self):
        line = "cpu=1% idle=590000000 ref=279346 jitter_max=2 us miss=0"
        parsed = parse_telemetry_line(line)
        self.assertIsNotNone(parsed)
        self.assertEqual(parsed["type"], "telemetry")
        self.assertEqual(parsed["cpu"], 1)
        self.assertEqual(parsed["jitter"], 2)
        self.assertEqual(parsed["miss"], 0)
        self.assertEqual(parsed["idle"], 590000000)
        self.assertEqual(parsed["ref"], 279346)

    def test_alert_detail_line_with_deadline_miss_and_heap(self):
        line = "cpu=87% heap=45120 jitter_max=12 us deadline_miss=202"
        parsed = parse_telemetry_line(line)
        self.assertIsNotNone(parsed)
        self.assertEqual(parsed["type"], "telemetry")
        self.assertEqual(parsed["cpu"], 87)
        self.assertEqual(parsed["heap"], 45120)
        self.assertEqual(parsed["jitter"], 12)
        self.assertEqual(parsed["miss"], 202)

    def test_alert_frame(self):
        parsed = parse_telemetry_line("ALERT,100")
        self.assertEqual(parsed, {"type": "alert", "cpu": 100, "raw": "ALERT,100"})

        parsed_no_cpu = parse_telemetry_line("ALERT")
        self.assertEqual(parsed_no_cpu, {"type": "alert", "cpu": None, "raw": "ALERT"})

    def test_irrelevant_or_empty_lines(self):
        self.assertIsNone(parse_telemetry_line(""))
        self.assertIsNone(parse_telemetry_line("   "))
        self.assertIsNone(parse_telemetry_line("[BOOT] STM32 FreeRTOS initialized"))

    def test_alert_cooldown(self):
        self.assertTrue(should_trigger_alert(0, 100.0, 30))
        self.assertFalse(should_trigger_alert(100.0, 120.0, 30))
        self.assertTrue(should_trigger_alert(100.0, 131.0, 30))


class TestTinyMLPipeline(unittest.TestCase):
    def test_live_tinyml_predictions(self):
        model, scaler, features = train_tinyml_model()
        self.assertEqual(len(features), 15)

        proba_nom, anom_nom, _ = predict_system_state(model, scaler, cpu_live=1)
        self.assertFalse(anom_nom, f"Nominal state flagged as anomaly (proba={proba_nom:.3f})")

        proba_dos, anom_dos, _ = predict_system_state(model, scaler, cpu_live=100)
        self.assertTrue(anom_dos, f"DoS 100% CPU not flagged as anomaly (proba={proba_dos:.3f})")

        proba_stealth, anom_stealth, _ = predict_system_state(
            model, scaler, cpu_live=12, stealth_anomaly=True
        )
        self.assertTrue(anom_stealth, f"Stealth anomaly not flagged (proba={proba_stealth:.3f})")


class TestTFLiteHeaderFormatter(unittest.TestCase):
    def test_format_c_header_contains_all_bytes(self):
        # Import local sans dépendre de tensorflow à l'import
        import ast

        convert_path = os.path.join(ML_DIR, "convert_tflite.py")
        with open(convert_path, "r", encoding="utf-8") as f:
            source = f.read()

        tree = ast.parse(source)
        func_node = next(
            n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "format_c_header"
        )
        module_code = compile(ast.Module(body=[func_node], type_ignores=[]), convert_path, "exec")
        ns = {}
        exec(module_code, ns)
        format_c_header = ns["format_c_header"]

        payload = bytes(range(30))
        header = format_c_header(payload)
        self.assertIn("g_model_data_len = 30;", header)
        for b in payload:
            self.assertIn(f"0x{b:02x}", header)


if __name__ == "__main__":
    unittest.main()
