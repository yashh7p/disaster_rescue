"""Unit tests for the worker mock detector and worker geo mirror."""
import os
import sys

_WORKER_SRC = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "src", "worker"))
if _WORKER_SRC not in sys.path:
    sys.path.insert(0, _WORKER_SRC)

from worker.mock_detector import run_mock_detector
from worker.geo import temporal_factor, fused_score, FusionInputs


def test_mock_detector_returns_multiple_candidates_with_bboxes():
    results = run_mock_detector(12.9351, 77.6785, count=3)
    assert len(results) == 3
    for det in results:
        assert 0.0 <= det["model_score"] <= 1.0
        assert 0.0 <= det["overlap_with_flood"] <= 1.0
        assert det["n_dup"] >= 1
        assert det["detection_class"] in {"person", "group", "boat"}
        bbox = det["bounding_box_geojson"]
        assert bbox["type"] == "Polygon"
        assert len(bbox["coordinates"][0]) == 5


def test_worker_geo_matches_corrected_math():
    assert temporal_factor(5) == 1.4
    assert temporal_factor(100) == 1.5
    res = fused_score(FusionInputs(
        image_confidence=0.9,
        location_likelihood=0.001,
        t_now_epoch=60,
        t_sos_epoch=0,
        cloud_cover_pct=5.0,
    ))
    assert 0.0 < res.score < 1.0
