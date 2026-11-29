"""Optional evidence-driven Blender renderer for historical 3D reconstructions.

The renderer refuses incomplete or unsourced scene specifications. It does not
invent archaeological dimensions, building layouts, materials, or camera evidence.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

from aevora_studio.db.schemas import RightsStatus
from aevora_studio.graphics.rights import AssetRightsLedger


_ALLOWED_OBJECTS = {"box", "cylinder", "sphere", "plane", "cone", "torus"}
_ALLOWED_MATERIALS = {"mudbrick", "brick", "limestone", "stone", "wood", "water", "metal", "soil", "sand"}
_BLENDER_SCRIPT = r'''
import bpy
import json
import math
import sys
from mathutils import Vector

arguments = sys.argv[sys.argv.index("--") + 1:]
spec_path, output_path = arguments[0], arguments[1]
with open(spec_path, "r", encoding="utf-8") as handle:
    spec = json.load(handle)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
try:
    scene.render.engine = "BLENDER_EEVEE_NEXT"
except Exception:
    scene.render.engine = "BLENDER_EEVEE"

scene.render.resolution_x = 1920
scene.render.resolution_y = 1080
scene.render.resolution_percentage = 100
scene.render.fps = 24
scene.frame_start = 1
scene.frame_end = max(48, int(float(spec["duration_sec"]) * scene.render.fps))
scene.render.image_settings.file_format = "FFMPEG"
scene.render.ffmpeg.format = "MPEG4"
scene.render.ffmpeg.codec = "H264"
scene.render.ffmpeg.constant_rate_factor = "MEDIUM"
scene.render.filepath = output_path
scene.render.film_transparent = False

world = bpy.data.worlds.new("DocumentaryWorld")
scene.world = world
world.use_nodes = True
world.node_tree.nodes["Background"].inputs[0].default_value = (0.018, 0.024, 0.035, 1)
world.node_tree.nodes["Background"].inputs[1].default_value = 0.35

def material(name, color, roughness=0.78, metallic=0.0):
    item = bpy.data.materials.new(name=name)
    item.diffuse_color = (*color, 1)
    item.use_nodes = True
    principled = item.node_tree.nodes.get("Principled BSDF")
    if principled:
        principled.inputs["Base Color"].default_value = (*color, 1)
        principled.inputs["Roughness"].default_value = roughness
        principled.inputs["Metallic"].default_value = metallic
    return item

materials = {
    "mudbrick": material("Sun dried mud brick", (0.42, 0.24, 0.13)),
    "brick": material("Fired brick", (0.55, 0.18, 0.10)),
    "limestone": material("Limestone", (0.58, 0.53, 0.42)),
    "stone": material("Stone", (0.33, 0.35, 0.36)),
    "wood": material("Wood", (0.24, 0.12, 0.055)),
    "water": material("Water", (0.035, 0.22, 0.32), roughness=0.18, metallic=0.12),
    "metal": material("Metal", (0.42, 0.45, 0.47), roughness=0.32, metallic=0.65),
    "soil": material("Soil", (0.22, 0.14, 0.08)),
    "sand": material("Sand", (0.58, 0.46, 0.28)),
}

def add_object(item):
    kind = item["kind"]
    loc = item["location"]
    size = item["size"]
    name = item["name"]
    if kind == "box":
        bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
        obj = bpy.context.object
        obj.dimensions = size
    elif kind == "cylinder":
        bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=max(size[0], size[1]) / 2, depth=size[2], location=loc)
        obj = bpy.context.object
    elif kind == "sphere":
        bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=24, radius=max(size) / 2, location=loc)
        obj = bpy.context.object
    elif kind == "plane":
        bpy.ops.mesh.primitive_plane_add(size=1, location=loc)
        obj = bpy.context.object
        obj.dimensions = size
    elif kind == "cone":
        bpy.ops.mesh.primitive_cone_add(vertices=48, radius1=max(size[0], size[1]) / 2, radius2=0, depth=size[2], location=loc)
        obj = bpy.context.object
    elif kind == "torus":
        bpy.ops.mesh.primitive_torus_add(major_radius=max(size[0], size[1]) / 2, minor_radius=max(0.04, size[2] / 8), location=loc)
        obj = bpy.context.object
    else:
        raise ValueError("Unsupported reconstruction object kind: " + str(kind))

    obj.name = name
    obj.data.materials.append(materials[item["material"]])
    if kind in {"box", "cylinder", "cone"}:
        bevel = obj.modifiers.new("Soft edge highlights", "BEVEL")
        bevel.width = min(0.06, max(0.005, min(size) * 0.025))
        bevel.segments = 2
        obj.modifiers.new("Weighted corner normals", "WEIGHTED_NORMAL")

    label = str(item.get("label") or "").strip()
    if label:
        bpy.ops.object.text_add(location=(loc[0], loc[1], loc[2] + size[2] / 2 + 0.12))
        text_obj = bpy.context.object
        text_obj.name = name + " label"
        text_obj.data.body = label
        text_obj.data.size = 0.22
        text_obj.data.extrude = 0.001
        text_obj.data.materials.append(material("Label " + name, (0.92, 0.88, 0.76), roughness=0.5))

# Ground plane is a neutral presentation surface; all historical structures come from the supplied spec.
ground_size = float(spec.get("ground_size", 16))
bpy.ops.mesh.primitive_plane_add(size=ground_size, location=(0, 0, -0.08))
ground = bpy.context.object
ground.name = "Neutral presentation ground"
ground.data.materials.append(materials["sand"])

for entry in spec["objects"]:
    add_object(entry)

def add_area_light(name, location, power, size):
    data = bpy.data.lights.new(name=name, type="AREA")
    data.energy = power
    data.shape = "DISK"
    data.size = size
    obj = bpy.data.objects.new(name, data)
    scene.collection.objects.link(obj)
    obj.location = location
    direction = Vector((0, 0, 0)) - obj.location
    obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()

add_area_light("Large soft key", (5, -7, 11), 1800, 8)
add_area_light("Soft fill", (-7, -2, 6), 900, 7)
add_area_light("Rim light", (2, 8, 8), 1200, 5)

camera_spec = spec.get("camera") or {}
start = Vector(camera_spec.get("start", (9, -12, 9)))
end = Vector(camera_spec.get("end", (7, -10, 7)))
target = Vector(camera_spec.get("target", (0, 0, 0)))
camera_data = bpy.data.cameras.new("Documentary Camera")
camera = bpy.data.objects.new("Documentary Camera", camera_data)
scene.collection.objects.link(camera)
scene.camera = camera
camera_data.lens = float(camera_spec.get("lens_mm", 48))
for frame, position in ((1, start), (scene.frame_end, end)):
    camera.location = position
    direction = target - camera.location
    camera.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    camera.keyframe_insert(data_path="location", frame=frame)
    camera.keyframe_insert(data_path="rotation_euler", frame=frame)

for obj in scene.objects:
    if obj.animation_data and obj.animation_data.action:
        for curve in obj.animation_data.action.fcurves:
            for key in curve.keyframe_points:
                key.interpolation = "BEZIER"

scene.view_settings.view_transform = "Standard"
scene.view_settings.look = "Medium High Contrast"
scene.view_settings.exposure = 0
scene.view_settings.gamma = 1
scene.render.image_settings.color_mode = "RGB"
scene.render.ffmpeg.audio_codec = "AAC"
bpy.ops.render.render(animation=True)
'''


class BlenderReconstructionEngine:
    """Generate source-specified 3D reconstruction MP4s when Blender is installed."""

    def __init__(self, project_dir: Path, rights_ledger: AssetRightsLedger) -> None:
        self.project_dir = Path(project_dir)
        self.rights_ledger = rights_ledger
        self.blender_exe = shutil.which("blender")
        self.script_dir = self.project_dir / "assets" / "generated" / "blender_scripts"
        self.output_dir = self.project_dir / "assets" / "generated" / "reconstructions"
        self.script_dir.mkdir(parents=True, exist_ok=True)
        self.output_dir.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def validate_spec(spec: dict[str, Any]) -> None:
        if not isinstance(spec, dict):
            raise ValueError("A reconstruction spec object is required.")
        sources = spec.get("source_records")
        if not isinstance(sources, list) or not sources:
            raise ValueError("3D reconstruction requires at least one linked source record.")
        valid_sources = [
            item for item in sources
            if isinstance(item, dict)
            and str(item.get("id") or "").strip()
            and str(item.get("title") or "").strip()
            and str(item.get("url") or "").startswith(("https://", "http://"))
            and str(item.get("page_or_section") or "").strip()
        ]
        if not valid_sources:
            raise ValueError("3D reconstruction sources need an ID, title, URL, and page/section pinpoint.")
        source_ids = {str(item["id"]) for item in valid_sources}

        objects = spec.get("objects")
        if not isinstance(objects, list) or not objects or len(objects) > 80:
            raise ValueError("Reconstruction needs between 1 and 80 explicit scene objects.")
        for index, item in enumerate(objects):
            if not isinstance(item, dict):
                raise ValueError(f"Reconstruction object {index + 1} is malformed.")
            if item.get("kind") not in _ALLOWED_OBJECTS:
                raise ValueError(f"Reconstruction object {index + 1} has an unsupported primitive.")
            if item.get("material") not in _ALLOWED_MATERIALS:
                raise ValueError(f"Reconstruction object {index + 1} has an unsupported material.")
            for vector_key in ("location", "size"):
                vector = item.get(vector_key)
                if not isinstance(vector, (list, tuple)) or len(vector) != 3:
                    raise ValueError(f"Reconstruction object {index + 1} needs a three-value {vector_key} vector.")
                values = [float(value) for value in vector]
                if any(not math.isfinite(value) for value in values):
                    raise ValueError("Reconstruction object vectors must contain finite numbers.")
                if vector_key == "size" and any(value <= 0 or value > 100 for value in values):
                    raise ValueError("Reconstruction object dimensions must be greater than zero and at most 100 units.")
            if not str(item.get("name") or "").strip():
                raise ValueError(f"Reconstruction object {index + 1} needs a descriptive name.")
            if str(item.get("source_ref") or "") not in source_ids:
                raise ValueError(
                    f"Reconstruction object {index + 1} must point to a source record that documents its geometry/material."
                )

        duration = float(spec.get("duration_sec", 8))
        if not 3 <= duration <= 30:
            raise ValueError("3D reconstruction duration must be between 3 and 30 seconds.")
        if len(str(spec.get("title") or "")) > 160:
            raise ValueError("3D reconstruction title must be 160 characters or fewer.")

    def render(self, project_id: str, scene_id: str, spec: dict[str, Any]) -> Path:
        self.validate_spec(spec)
        if not self.blender_exe:
            raise RuntimeError("Blender is not installed; this 3D reconstruction remains a pending optional capability.")

        slug = re.sub(r"[^A-Za-z0-9_-]+", "_", scene_id)
        fingerprint = hashlib.sha256(
            json.dumps(spec, ensure_ascii=False, sort_keys=True).encode("utf-8")
        ).hexdigest()[:12]
        output = self.output_dir / f"{slug}_{fingerprint}.mp4"
        if output.is_file() and output.stat().st_size > 10000:
            return output

        spec_path = self.script_dir / f"{slug}_{fingerprint}.json"
        script_path = self.script_dir / "render_reconstruction.py"
        spec_path.write_text(json.dumps(spec, ensure_ascii=False, indent=2), encoding="utf-8")
        script_path.write_text(_BLENDER_SCRIPT, encoding="utf-8")
        command = [
            self.blender_exe,
            "--background",
            "--factory-startup",
            "--python",
            str(script_path),
            "--",
            str(spec_path),
            str(output),
        ]
        try:
            result = subprocess.run(
                command,
                check=True,
                capture_output=True,
                text=True,
                timeout=900,
            )
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError("Blender reconstruction exceeded the 15-minute CPU render limit.") from exc
        except subprocess.CalledProcessError as exc:
            details = (exc.stderr or exc.stdout or "")[-2000:]
            raise RuntimeError(f"Blender reconstruction failed: {details}") from exc

        if not output.is_file() or output.stat().st_size <= 10000:
            raise RuntimeError("Blender did not create a non-empty MP4 reconstruction.")
        source_titles = [
            str(item.get("title") or "").strip()
            for item in spec.get("source_records", [])
            if isinstance(item, dict) and item.get("title")
        ]
        source_urls = [
            str(item.get("url") or "").strip()
            for item in spec.get("source_records", [])
            if isinstance(item, dict) and item.get("url")
        ]
        self.rights_ledger.register_asset(
            project_id=project_id,
            asset_type="historical_3d_reconstruction",
            file_path=output,
            creator="Aevora Studio BlenderReconstructionEngine",
            licence="ORIGINAL_GENERATED",
            rights_status=RightsStatus.ORIGINAL_GENERATED,
            attribution=(
                "Original 3D reconstruction using the project's cited reconstruction specification: "
                + "; ".join(source_titles)
                + " | "
                + "; ".join(source_urls)
            ),
        )
        return output
