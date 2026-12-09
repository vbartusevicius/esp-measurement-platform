import gzip
import json
import os
import re
import socket
import threading
import unittest
from http.server import ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import webui_mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(ROOT, "data")


class WebUiAssetAndContractTests(unittest.TestCase):
    def test_embedded_web_assets_are_offline_safe_and_within_flash_budget(self):
        total_gz = 0
        file_count = 0
        external_url = re.compile(r"https?://", re.IGNORECASE)
        for root, _, names in os.walk(DATA_DIR):
            for name in sorted(names):
                path = os.path.join(root, name)
                with open(path, "rb") as f:
                    raw = f.read()
                file_count += 1
                total_gz += len(gzip.compress(raw, compresslevel=9, mtime=0))
                text = raw.decode("utf-8")
                # Allow SVG XML namespace URI only, never external CDNs or links
                stripped = text.replace("http://www.w3.org/2000/svg", "")
                self.assertIsNone(external_url.search(stripped), f"External URL found in {path}")
        self.assertGreaterEqual(file_count, 7)
        self.assertLess(total_gz, 50000, f"Gzipped web UI too large: {total_gz} bytes")

    def test_all_mock_scenarios_emit_backend_status_and_diagnostic_keys(self):
        for name in webui_mock.SCENARIOS:
            st = webui_mock.status(name)
            cfg = webui_mock.config(name)
            self.assertIn("sensors", st)
            self.assertIn("relay", st)
            self.assertIn("events", st)
            self.assertIn("sensors", cfg)
            for s in st["sensors"]:
                keys = {e["key"] for e in s["stats"]}
                if s["id"] == "analog_voltage":
                    self.assertTrue({"rate_per_min", "sigma", "cycle_cut_in", "cycle_cut_out", "cycle_period_s"}.issubset(keys))
                if s["id"] == "pulse_meter":
                    self.assertTrue({"quiet_slots", "quiet_h", "total_slots", "peak_bar_l", "pace_30d_m3", "last_pulse_s"}.issubset(keys))
                    if name == "gas":
                        self.assertTrue({"energy_24h_kwh", "power_kw"}.issubset(keys))
                    else:
                        self.assertNotIn("energy_24h_kwh", keys)
                    if name == "water-leak":
                        self.assertIn("min_floor_lph", keys)

    def test_http_endpoints_enforce_relay_auto_lock_and_live_config(self):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        server = ThreadingHTTPServer(("127.0.0.1", port), webui_mock.Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            base = f"http://127.0.0.1:{port}"
            # Auto relay mode refuses manual relay toggle with 409
            req = Request(f"{base}/api/v1/relay?sensor=house-alarm&state=on", method="POST", data=b"")
            with self.assertRaises(HTTPError) as ctx:
                urlopen(req, timeout=5)
            self.assertEqual(ctx.exception.code, 409)

            # Manual relay mode allows toggle with 200
            req = Request(f"{base}/api/v1/relay?sensor=tank&state=on", method="POST", data=b"")
            with urlopen(req, timeout=5) as resp:
                self.assertEqual(resp.status, 200)

            # Chart endpoint returns litres for pulse_meter
            chart_req = Request(f"{base}/api/v1/chart?sensor=pulse_meter", headers={"Cookie": "mock_sensor=house"})
            with urlopen(chart_req, timeout=5) as resp:
                chart = json.loads(resp.read())
                self.assertEqual(chart["sensor"], "pulse_meter")
                self.assertEqual(chart["unit"], "L")
                self.assertEqual(chart["span_seconds"], 900)

            # Config endpoint rejects duplicate/unknown sensors with 400
            bad = Request(
                f"{base}/api/v1/config?sensor=house",
                method="POST",
                headers={"Content-Type": "application/json"},
                data=json.dumps({"sensors": "analog_distance,analog_distance"}).encode(),
            )
            with self.assertRaises(HTTPError) as ctx:
                urlopen(bad, timeout=5)
            self.assertEqual(ctx.exception.code, 400)
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main()
