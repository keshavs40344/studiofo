"""Tests for the source-gated optional Blender reconstruction engine."""
from __future__ import annotations

import pytest

from aevora_studio.graphics.blender_reconstruction import BlenderReconstructionEngine


def _spec() -> dict:
    return {
        "title": "Archaeological court reconstruction",
        "duration_sec": 6,
        "ground_size": 20,
        "source_records": [
            {
                "id": "src-plan-01",
                "title": "Measured excavation plan",
                "url": "https://example.org/excavation-plan",
                "page_or_section": "Plate 4 / Plan B",
            }
        ],
        "objects": [
            {
                "name": "Central court platform",
                "kind": "box",
                "location": [0, 0, 0.6],
                "size": [8, 5, 1.2],
                "material": "brick",
                "label": "Central court",
                "source_ref": "src-plan-01",
            },
            {
                "name": "Water channel",
                "kind": "box",
                "location": [4.2, 0, 0.12],
                "size": [0.4, 5, 0.24],
                "material": "water",
                "label": "Water channel",
                "source_ref": "src-plan-01",
            },
        ],
        "camera": {
            "start": [10, -12, 9],
            "end": [8, -10, 7],
            "target": [0, 0, 0],
            "lens_mm": 48,
        },
    }


def test_valid_reconstruction_spec_requires_sources_for_every_geometry_object() -> None:
    BlenderReconstructionEngine.validate_spec(_spec())


def test_reconstruction_spec_rejects_missing_source_pinpoint() -> None:
    spec = _spec()
    spec["source_records"][0].pop("page_or_section")
    with pytest.raises(ValueError, match="page/section pinpoint"):
        BlenderReconstructionEngine.validate_spec(spec)


def test_reconstruction_spec_rejects_object_without_matching_source_ref() -> None:
    spec = _spec()
    spec["objects"][1]["source_ref"] = "invented-source-id"
    with pytest.raises(ValueError, match="must point to a source record"):
        BlenderReconstructionEngine.validate_spec(spec)


def test_reconstruction_spec_rejects_zero_or_nonfinite_dimensions() -> None:
    spec = _spec()
    spec["objects"][0]["size"] = [8, 0, 1.2]
    with pytest.raises(ValueError, match="greater than zero"):
        BlenderReconstructionEngine.validate_spec(spec)
