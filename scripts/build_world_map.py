"""Build the checked-in map/key catalogue from Natural Earth v5.1.2 (50m countries).

Usage: python scripts/build_world_map.py path/to/ne_50m_admin_0_countries.geojson
The input is deliberately not downloaded by the script; use the pinned source
and verify the checksum in docs/018-map.md before regenerating.
"""
import argparse
import csv
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE_URL = ("https://raw.githubusercontent.com/nvkelso/natural-earth-vector/"
              "v5.1.2/geojson/ne_50m_admin_0_countries.geojson")
REQUIRED = {"GBR", "FRA", "KOR", "CHN", "HKG", "MAC", "TWN", "SGP", "LUX", "VAT", "MCO", "LIE"}
EXTRA_MARKERS = {"HKG", "MAC"}


def build(source):
    raw = source.read_bytes()
    original = json.loads(raw)
    features = []
    seen = set()
    items = []
    for feature in original["features"]:
        p = feature["properties"]
        code = p["ADM0_A3"]
        if not re.fullmatch(r"[A-Z]{3}", code) or code in seen:
            raise ValueError(f"Invalid or repeated ADM0_A3: {code!r}")
        seen.add(code)
        center = [p["LABEL_X"], p["LABEL_Y"]]
        if not (-180 <= center[0] <= 180 and -90 <= center[1] <= 90):
            raise ValueError(f"Invalid label point: {code}")
        marker = p["TINY"] > 0 or code in EXTRA_MARKERS
        item = dict(code=code, name_en=p["NAME_EN"], name_ko=p["NAME_KO"],
                    longitude=center[0], latitude=center[1], marker=marker)
        items.append(item)
        if feature["geometry"]["type"] not in {"Polygon", "MultiPolygon"}:
            raise ValueError(f"Unsupported geometry: {code}")
        # ECharts' default `name` property holds an IDENTIFIER, never a country name.
        features.append(dict(type="Feature", properties=dict(name=code, map_code=code),
                             geometry=feature["geometry"]))
    if not REQUIRED <= seen:
        raise ValueError(f"Missing required keys: {REQUIRED - seen}")
    items.sort(key=lambda r: r["code"])
    output = ROOT / "static" / "maps"
    output.mkdir(parents=True, exist_ok=True)
    (output / "world-50m.geojson").write_text(json.dumps(dict(type="FeatureCollection", features=features),
                                                           ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    metadata = dict(source=SOURCE_URL, source_sha256=hashlib.sha256(raw).hexdigest(),
                    natural_earth_version="5.1.2", key_property="ADM0_A3",
                    key_count=len(items), items=items)
    (output / "world-50m-keys.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    with (output / "world-50m-keys.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(items[0]))
        writer.writeheader()
        writer.writerows(items)
    print(f"{len(items)} unique {metadata['key_property']} keys; source sha256={metadata['source_sha256']}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    build(parser.parse_args().source)
