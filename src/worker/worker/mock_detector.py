"""
Mock detector - Section 21 / starter-task step 3: "on new incident, fetch one
pre-stored sample tile, run a *mock* detector (returns synthetic candidates
near the SOS point using the corrected Section 3 formulas)".

Swap this module out for the real YOLOv8 + DeepLabV3+ pipeline (Section 5,
models/train_yolo.sh) once the end-to-end flow with this mock is verified
working end to end (Section 21 build order).
"""
import math
import random
from typing import List


def _make_bbox_geojson(lat: float, lon: float, half_size_m: float = 12.0) -> dict:
    """Build a small WGS84 GeoJSON Polygon bounding box around (lat, lon)."""
    dlat = half_size_m / 111320.0
    dlon = half_size_m / (111320.0 * max(0.1, abs(math.cos(math.radians(lat)))))
    ring = [
        [lon - dlon, lat - dlat],
        [lon + dlon, lat - dlat],
        [lon + dlon, lat + dlat],
        [lon - dlon, lat + dlat],
        [lon - dlon, lat - dlat],
    ]
    return {"type": "Polygon", "coordinates": [ring]}


def run_mock_detector(sos_lat: float, sos_lon: float, count: int = 3) -> List[dict]:
    """
    Returns synthetic detections near the SOS point with plausible model
    scores, flood-mask overlaps, duplicate counts, and GeoJSON bounding boxes,
    standing in for a real YOLOv8 + flood-segmentation pass over Sentinel-2 tiles.
    """
    candidates = []
    n = max(1, count)
    for idx in range(n):
        # First candidate is closer to SOS; subsequent candidates spread wider
        spread = 0.00035 * (idx + 1)
        jitter_lat = random.uniform(-spread, spread)
        jitter_lon = random.uniform(-spread, spread)
        cand_lat = sos_lat + jitter_lat
        cand_lon = sos_lon + jitter_lon
        det_class = random.choice(["person", "group", "boat"])
        half_m = 8.0 if det_class == "person" else 16.0
        candidates.append({
            "lat": cand_lat,
            "lon": cand_lon,
            "model_score": round(random.uniform(0.50, 0.94), 3),
            "overlap_with_flood": round(random.uniform(0.35, 0.96), 3),
            "n_dup": random.choice([1, 1, 2, 3]),
            "cloud_cover_pct": round(random.uniform(0, 30), 1),
            "detection_class": det_class,
            "source_tiles": ["MOCK_TILE_0001"],
            "bounding_box_geojson": _make_bbox_geojson(cand_lat, cand_lon, half_m),
        })
    return candidates
