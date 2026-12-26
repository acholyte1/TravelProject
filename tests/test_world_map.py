"""018 map assets: no database or network required."""
import csv
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAPS = ROOT / "static" / "maps"


class WorldMapAssetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.geo = json.loads((MAPS / "world-50m.geojson").read_text(encoding="utf-8"))
        cls.catalogue = json.loads((MAPS / "world-50m-keys.json").read_text(encoding="utf-8"))
        cls.items = {item["code"]: item for item in cls.catalogue["items"]}

    def test_unique_exact_keys_and_geometry(self):
        features = self.geo["features"]
        keys = [f["properties"]["name"] for f in features]
        self.assertEqual(self.catalogue["key_count"], 242)
        self.assertEqual(len(keys), len(set(keys)))
        self.assertEqual(set(keys), set(self.items))
        self.assertTrue(all(re.fullmatch(r"[A-Z]{3}", k) for k in keys))
        self.assertTrue(all(f["properties"]["map_code"] == f["properties"]["name"] for f in features))
        self.assertTrue(all(f["geometry"]["type"] in {"Polygon", "MultiPolygon"} for f in features))

    def test_independent_regions_and_microstates(self):
        self.assertTrue({"CHN", "HKG", "MAC", "TWN", "GBR", "FRA", "BEL"} <= self.items.keys())
        for code in ("HKG", "MAC", "SGP", "LUX", "VAT", "MCO", "LIE"):
            row = self.items[code]
            self.assertTrue(row["marker"], code)
            self.assertTrue(-180 <= row["longitude"] <= 180)
            self.assertTrue(-90 <= row["latitude"] <= 90)

    def test_csv_matches_json_for_manual_entry(self):
        with (MAPS / "world-50m-keys.csv").open(encoding="utf-8-sig", newline="") as handle:
            rows = list(csv.DictReader(handle))
        self.assertEqual([r["code"] for r in rows], list(self.items))
        for row in rows:
            self.assertEqual(row["name_en"], self.items[row["code"]]["name_en"])

    @unittest.skipUnless(shutil.which("node"), "Node.js is required for ECharts SVG SSR test")
    def test_echarts_render_offline_and_marker_colors(self):
        result = subprocess.run(["node", str(ROOT / "tests" / "world-map-ssr.cjs")], cwd=ROOT,
                                text=True, capture_output=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("242 keys; real ECharts SVG render OK", result.stdout)
