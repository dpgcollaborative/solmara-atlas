"""Build a portable, tiled Marindi massing model from world/export.mjs output."""

import hashlib
import json
from math import ceil, cos, dist, sin
from pathlib import Path
import sys

import bpy


class Batch:
    """One colour mesh per batch. A vertex index into the batch IDs survives glTF."""

    def __init__(self):
        self.ids, self.vertices, self.faces, self.colors, self.owners = (
            [],
            [],
            [],
            [],
            [],
        )

    def face(self, color, points):
        n = len(self.vertices)
        self.faces.append(range(n, n + len(points)))
        # East, south, height to Blender east, north, up. Export restores Y up.
        self.vertices.extend((x, -z, h) for x, z, h in points)
        self.owners.extend([len(self.ids) - 1] * len(points))
        self.colors.extend([color] * len(points))

    def finish(self, name):
        if not self.faces:
            return
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(self.vertices, [], self.faces)
        owner = mesh.attributes.new("_OWNER", "FLOAT", "POINT")
        owner.data.foreach_set("value", self.owners)
        colors = mesh.color_attributes.new(
            name="Color", type="BYTE_COLOR", domain="POINT"
        )
        palette = {
            c: tuple(v / 255 for v in bytes.fromhex(c.lstrip("#"))) + (1.0,)
            for c in set(self.colors)
        }
        colors.data.foreach_set(
            "color_srgb", [v for c in self.colors for v in palette[c]]
        )
        mesh.materials.append(material)
        obj = bpy.data.objects.new(name, mesh)
        obj["ids"] = json.dumps(self.ids, separators=(",", ":"))
        bpy.context.scene.collection.objects.link(obj)


def grade(x, z):
    """Sample the relative terrain grid at the registered position in metres."""
    cols = grid["cols"]
    u = min(cols - 1, max(0, (x - grid["x"]) / grid["step"]))
    v = min(grid["rows"] - 1, max(0, (z - grid["z"]) / grid["step"]))
    i, j = min(cols - 2, int(u)), min(grid["rows"] - 2, int(v))
    k, h = j * cols + i, grid["heights"]
    a = h[k] + (u - i) * (h[k + 1] - h[k])
    b = h[k + cols] + (u - i) * (h[k + cols + 1] - h[k + cols])
    return a + (v - j) * (b - a)


def landscape():
    # Keep the source samples and add cross sections for the cut banks.
    river = sorted(network["river"])
    xs = {grid["x"] + i * grid["step"] / 2 for i in range(2 * grid["cols"] - 1)}
    xs.update(x for x, _ in river)
    zs = {grid["z"] + j * grid["step"] / 2 for j in range(2 * grid["rows"] - 1)}
    land, water = Batch(), Batch()
    land.ids.append("terrain")
    water.ids.append("river")
    previous, edge = [], []
    for x in sorted(xs):
        mid = river[-1][1]
        for (u, v), (a, b) in zip(river, river[1:]):
            if x <= a:
                mid = v + (b - v) * max(0, x - u) / (a - u)
                break
        level = grade(x, mid) - 3.2
        # Station order runs upstream in Marindi. Preserve the land samples
        # but flatten centimetre-scale reversals of the water surface.
        if edge:
            level = max(level, edge[0][2])
        bank = [(x, mid + d, level) for d in (-14, 14)]
        if edge:
            water.face("3c9396", [edge[1], bank[1], bank[0], edge[0]])
        section = []
        for z in sorted(zs | {mid + d for d in (-23, -14, 14, 23)}):
            d = abs(z - mid)
            t = min(1, max(0, (d - 14) / 9))
            h = (level - 0.4) * (1 - t) + grade(x, z) * t
            section.append((x, z, h))
        # Join the two sorted columns, retaining every original grid vertex.
        i = j = 0
        while previous and (i < len(previous) - 1 or j < len(section) - 1):
            tri = [previous[i], section[j]]
            if j == len(section) - 1 or (
                i < len(previous) - 1 and previous[i + 1][1] < section[j + 1][1]
            ):
                i += 1
                tri.append(previous[i])
            else:
                j += 1
                tri.append(section[j])
            land.face("88a965", tri[::-1])
        previous, edge = section, bank
    land.finish("Terrain")
    water.finish("River")


def strip(batch, start, end, width, offset, color, depth=0):
    length = dist(start, end)
    if not length:
        return
    x, z = start
    dx, dz = (end[0] - x) / length, (end[1] - z) / length
    steps = ceil(length / 5)
    previous = []
    for i in range(steps + 1):
        section = []
        for w in (-width / 2, width / 2):
            u, v = (
                x + dx * length * i / steps + dz * w,
                z + dz * length * i / steps - dx * w,
            )
            section.append((u, v, grade(u, v) + offset))
        if previous:
            top = [previous[0], section[0], section[1], previous[1]]
            batch.face(color, top)
            if depth:
                for a, b in ((top[0], top[1]), (top[2], top[3])):
                    batch.face(
                        "8e8a7b", [(*a[:2], a[2] - depth), (*b[:2], b[2] - depth), b, a]
                    )
        previous = section


def streets():
    roads, bridges = Batch(), Batch()
    for r in network["roads"]:
        roads.ids.append(r["id"])
        paved = r["width"] > 3
        for a, b in zip(r["points"], r["points"][1:]):
            strip(
                roads,
                a,
                b,
                r["width"],
                0.14 if paved else 0.09,
                "606667" if paved else "d6bc8e",
            )
    for b in network["bridges"]:
        bridges.ids.append(b["id"])
        dx, dz = sin(b["yaw"]), cos(b["yaw"])

        def span(s, w):
            return b["x"] + dx * s + dz * w, b["z"] + dz * s - dx * w

        half = 26 / abs(dz)
        width = b["width"] + 3
        strip(bridges, span(-half, 0), span(half, 0), width, 0.28, "92958d", 0.85)
        for side in (-1, 1):
            w = side * (width / 2 - 0.16)
            strip(bridges, span(-half, w), span(half, w), 0.3, 1.3, "245b58", 1.08)
    roads.finish("Roads")
    bridges.finish("Bridges")


def structure(batch, b):
    ring = b["ring"]
    batch.ids.append(b["structureId"])
    grades = [grade(*p) for p in ring]
    top = max(grades) + b["height_m"]
    eave = top if b["form"] == "flat" else top - min(2.4, 0.28 * b["height_m"])
    roof = {
        "metal": "849499",
        "tile": "b85d45",
        "concrete": "d9ceb9",
        "thatch": "a38146",
    }[b["roof"]]
    rim = [(*p, eave) for p in ring]
    bottom = min(grades) - 0.35
    for a, c in zip(rim, rim[1:] + rim[:1]):
        batch.face(b["finish"], [(*a[:2], bottom), (*c[:2], bottom), c, a])
    if eave == top:
        batch.face(roof, rim)
    elif len(ring) == 4:
        # Run the ridge parallel to the longest wall and inset it for hips.
        i = max(range(4), key=lambda j: dist(ring[j], ring[(j + 1) % 4]))
        a, c, d, e = rim[i:] + rim[:i]
        inset = 0.22 if b["form"] == "hip" else 0

        def ridge(t):
            return tuple(
                ((a[k] + e[k]) * (1 - t) + (c[k] + d[k]) * t) / 2 for k in (0, 1)
            ) + (top,)

        p, q = ridge(inset), ridge(1 - inset)
        batch.face(roof, [a, c, q, p])
        batch.face(roof, [d, e, p, q])
        for v in ([e, a, p], [c, d, q]):
            batch.face(roof if inset else b["finish"], v)
    else:
        # Irregular pitched plans use a single crown inside the footprint.
        crown = tuple(sum(p[k] for p in ring) / len(ring) for k in (0, 1)) + (top,)
        for a, c in zip(rim, rim[1:] + rim[:1]):
            batch.face(roof, [a, c, crown])


def read(record):
    path = (root / record["path"]).resolve()
    if not path.is_relative_to(root):
        raise ValueError("Resource outside export")
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != record["digest"]:
        raise ValueError(f"Digest mismatch for {path.name}")
    return json.loads(data)


source, destination = sys.argv[sys.argv.index("--") + 1 :]
root = Path(source).resolve()
out = Path(destination).resolve()
if out.exists() or out.suffix.lower() != ".glb":
    raise ValueError("Choose a fresh .glb destination")
manifest = json.loads((root / "manifest.json").read_bytes())
if (
    manifest["schema"] != 1
    or manifest["units"] != "m"
    or manifest["axis"] != "X east, Y up, Z south"
):
    raise ValueError("Expected metre-scale world schema 1 with Y up")
grid = read(manifest["terrain"])
network = read(manifest["network"])
bpy.ops.wm.read_factory_settings(use_empty=True)
material = bpy.data.materials.new("Marindi")
material.diffuse_color = (1, 1, 1, 1)
material.roughness = 0.9
landscape()
streets()
for tile in manifest["tiles"]:
    batch = Batch()
    for building in read(tile)["buildings"]:
        structure(batch, building)
    batch.finish("Tile " + tile["id"])
result = bpy.ops.export_scene.gltf(
    filepath=str(out),
    export_format="GLB",
    export_yup=True,
    export_extras=True,
    export_attributes=True,
    export_vertex_color="ACTIVE",
)
if "FINISHED" not in result:
    raise RuntimeError("GLB export failed")
