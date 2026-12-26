"""Check a reopened Blender file against the original portable data."""

from collections import Counter
import json
from math import dist
from pathlib import Path
import sys

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

root, lookup = map(Path, sys.argv[sys.argv.index("--") + 1 :])
scene = bpy.context.scene
objects = scene.objects
manifest = json.loads((root / "manifest.json").read_bytes())
index = json.loads(lookup.read_bytes())
network = json.loads((root / "network.json").read_bytes())
assert index["manifest"] == manifest["reference"]["sha"]
assert scene["district"] == index["district"]
assert len(index["doors"]) == 8449
assert Counter(d["approach"] for d in index["doors"].values()) == {
    "clear": 8395,
    "water": 18,
    "outside": 36,
}
owned = {}
for tile in manifest["tiles"]:
    records = json.loads((root / tile["path"]).read_bytes())["buildings"]
    if not records:
        continue
    obj = objects["Tile " + tile["id"]]
    ids = json.loads(obj["ids"])
    assert ids == [row["structureId"] for row in records]
    assert "_OWNER" in obj.data.attributes
    for building in records:
        for door in building["doors"]:
            if max(map(abs, door["entrance"])) <= manifest["bounds"][2]:
                d = index["doors"][door["doorId"]]
                assert d["tile"] == tile["id"]
                assert d["entrance"] == door["entrance"]
                assert d["structureId"] == building["structureId"]
                assert door["doorId"] not in owned
                owned[door["doorId"]] = d
assert owned == index["doors"]
for name in ("Roads", "Bridges"):
    assert json.loads(objects[name]["ids"]) == [r["id"] for r in network[name.lower()]]
walk = network["journeys"]["walk"]
vertices = objects["Market walk"].data.splines[0].points
assert len(vertices) == len(walk["points"])
for vertex, (x, z) in zip(vertices, walk["points"]):
    assert dist(vertex.co[:2], (x, -z)) < 0.001
    screen = world_to_camera_view(scene, scene.camera, vertex.co.to_3d())
    assert screen.z > 0 and min(screen.x, screen.y, 1 - screen.x, 1 - screen.y) > 0.05
assert objects["Orchard meeting point"].location.xy == vertices[0].co.xy
assert objects["South entrance"].location.xy == vertices[-1].co.xy
for name in ("Market Hall", "Orchard Lane"):
    label = objects[name]
    bounds = [
        world_to_camera_view(scene, scene.camera, label.matrix_world @ v)
        for v in map(Vector, label.bound_box)
    ]
    left, right = min(v.x for v in bounds), max(v.x for v in bounds)
    bottom, top = min(v.y for v in bounds), max(v.y for v in bounds)
    assert 0.02 < left < right < 0.98 and 0.02 < bottom < top < 0.98
    for a, b in zip(vertices, list(vertices)[1:]):
        for i in range(41):
            position = a.co.to_3d().lerp(b.co.to_3d(), i / 40)
            p = world_to_camera_view(scene, scene.camera, position)
            assert not (
                left - 0.012 < p.x < right + 0.012
                and bottom - 0.018 < p.y < top + 0.018
            ), name + " obscures the walk"
assert scene.camera.data.clip_end > scene.camera.location.length
assert scene.frame_end == scene.frame_current == 289
route = objects["Market walk"]
assert abs(route["metres"] - walk["metres"]) < 0.001
assert route.data.bevel_factor_mapping_end == "SPLINE"
assert scene.render.fps == 24
previous = 0
for frame in range(1, 290, 12):
    scene.frame_set(frame)
    amount = route.data.bevel_factor_end
    assert previous <= amount <= 1
    if frame <= 25:
        assert amount == 0
    elif frame == 145:
        assert abs(amount - 0.5) < 0.001
    elif frame >= 265:
        assert amount == 1
    previous = amount
assert not any(img.filepath and not img.packed_file for img in bpy.data.images)
print(
    "Reopened model verified",
    len(owned),
    "doors,",
    len(vertices),
    "walk stations and two endpoints",
)
