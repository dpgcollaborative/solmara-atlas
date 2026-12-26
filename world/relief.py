"""Stage the exported Marindi GLB as an editable illustration of the market walk."""

import hashlib
import json
from pathlib import Path
from random import Random
import sys

import bmesh
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree


def material(name, rgb, glow=0):
    color = (*rgb, 1)
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = color
    node = mat.node_tree.nodes.get("Principled BSDF")
    node.inputs["Base Color"].default_value = color
    node.inputs["Roughness"].default_value = 0.72
    node.inputs["Emission Color"].default_value = color
    node.inputs["Emission Strength"].default_value = glow
    return mat


def place(name, data, position):
    obj = bpy.data.objects.new(name, data)
    scene.collection.objects.link(obj)
    obj.location = position
    return obj


def camera():
    target = Vector((-195, 4, 6))
    eye = target + Vector((-0.15, -1, 0.87)).normalized() * 2050
    data = bpy.data.cameras.new("Market overview")
    obj = place(data.name, data, eye)
    scene.camera = obj
    obj.rotation_euler = (target - eye).to_track_quat("-Z", "Y").to_euler()
    data.clip_end = 6500
    data.lens = 87
    data.dof.use_dof = True
    data.dof.aperture_fstop = 0.0045
    data.dof.focus_distance = 2120
    sun = bpy.data.lights.new("Morning", "SUN")
    sun.energy = 4.25
    sun.angle = 0.19
    sun.color = (1, 0.9, 0.76)
    place(sun.name, sun, (-360, 150, 500)).rotation_euler = (
        Vector((1, -0.38, -1.02)).to_track_quat("-Z", "Y").to_euler()
    )
    scene.world = bpy.data.worlds.new("Sky")
    scene.world.color = (0.92, 1.17, 1.45)
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.view_settings.exposure = 0.32
    for area in bpy.context.screen.areas:
        if area.type == "VIEW_3D":
            area.spaces.active.clip_end = 10000
            area.spaces.active.region_3d.view_perspective = "CAMERA"


def height(x, y):
    hit = relief.ray_cast((x, y, 300), (0, 0, -1))[0]
    if hit is None:
        raise ValueError(f"Outside the relief at {x}, {y}")
    return hit.z


def grove(points):
    """Use the player's tree positions. Keep the illustrative crowns in one mesh."""
    rng = Random(516)
    seed = bmesh.new()
    bmesh.ops.create_icosphere(seed, subdivisions=1, radius=1)
    seed.verts.index_update()
    shape = [v.co.copy() for v in seed.verts]
    faces = [[v.index for v in f.verts] for f in seed.faces]
    seed.free()
    colors = [
        (0.06, 0.18, 0.094),
        (0.17, 0.29, 0.09),
        (0.17, 0.34, 0.17),
        (0.37, 0.46, 0.095),
        (0.05, 0.23, 0.16),
        (0.23, 0.12, 0.06),
    ]
    verts, polys, paint = [], [], []

    def solid(position, size, tint):
        start = len(verts)
        for v in shape:
            verts.append(tuple(p + k * s for p, k, s in zip(position, v, size)))
        polys.extend(tuple(start + i for i in f) for f in faces)
        paint.extend([tint] * len(faces))

    for x, z, radius in points:
        y = -z
        if abs(x + 190) > 710 or abs(y) > 750:
            continue
        ground = height(x, y)
        h = radius * rng.uniform(12, 21)
        w = radius * rng.uniform(5.2, 8.6)
        color = rng.randrange(5)
        solid((x, y, ground + h * 0.29), (radius, radius, h * 0.48), 5)
        solid((x, y, ground + h * 0.74), (w, 0.9 * w, h * 0.45), color)
        solid(
            (x + w * 0.54, y + w * 0.23, ground + h * 0.62),
            (0.74 * w, 0.67 * w, h * 0.31),
            color,
        )
    mesh = bpy.data.meshes.new("Illustrative trees")
    mesh.from_pydata(verts, [], polys)
    mesh.polygons.foreach_set("use_smooth", [True] * len(paint))
    for i, tint in enumerate(colors):
        mesh.materials.append(material(f"Orchard {i + 1}", tint))
    mesh.polygons.foreach_set("material_index", paint)
    place(mesh.name, mesh, (0, 0, 0))


def facades():
    """A removable layer of illustrative glazing over the imported massing."""
    vertices, faces, tints = [], [], []
    glazing = material("Bottle glass", (0.017, 0.076, 0.083))
    trim = material("Stone sills", (0.89, 0.82, 0.6))
    for tile in manifest["tiles"]:
        if abs(tile["x"] + 195) > 750 or abs(tile["z"]) > 700:
            continue
        rows = record(tile)["buildings"]
        if not rows:
            continue
        obj = scene.objects["Tile " + tile["id"]]
        if json.loads(obj["ids"]) != [r["structureId"] for r in rows]:
            raise ValueError("The tile and GLB have different buildings")
        for b in rows:
            corners = [Vector((x, -z)) for x, z in b["ring"]]
            centre = sum(corners, Vector((0, 0))) / len(corners)
            high = max(height(*v) for v in corners)
            wall = b["height_m"]
            if b["form"] != "flat":
                wall -= min(2.4, wall * 0.28)
            floors = max(1, b["floors"])
            storey = wall / floors
            for a, c in zip(corners, corners[1:] + corners[:1]):
                edge = c - a
                if edge.length < 3:
                    continue
                normal = Vector((edge.y, -edge.x)).normalized()
                if normal.dot(centre - (a + c) * 0.5) > 0:
                    normal.negate()
                bays = max(1, int(edge.length / 3.5))
                for i in range(bays):
                    point = a + edge * ((i + 0.5) / bays) + normal * 0.045
                    if any(
                        (point - Vector((d["entrance"][0], -d["entrance"][1]))).length
                        < 1.6
                        for d in b["doors"]
                    ):
                        continue
                    span = edge.normalized() * 0.76
                    for j in range(floors):
                        foot = high + storey * (j + 0.26)
                        for k, bottom, top in (
                            (0, foot, foot + 0.51 * storey),
                            (1, foot - 0.17, foot),
                        ):
                            start = len(vertices)
                            vertices.extend(
                                [
                                    (*p, h)
                                    for p, h in [
                                        (point - span, bottom),
                                        (point + span, bottom),
                                        (point + span, top),
                                        (point - span, top),
                                    ]
                                ]
                            )
                            faces.append((start, start + 1, start + 2, start + 3))
                            tints.append(k)
    mesh = bpy.data.meshes.new("Illustrative glazing")
    mesh.from_pydata(vertices, [], faces)
    mesh.materials.append(glazing)
    mesh.materials.append(trim)
    mesh.polygons.foreach_set("material_index", tints)
    place(mesh.name, mesh, (0, 0, 0))


def line(name, vertices, width, finish):
    data = bpy.data.curves.new(name, "CURVE")
    data.dimensions = "3D"
    data.bevel_depth = width
    data.bevel_resolution = 4
    data.use_fill_caps = True
    spline = data.splines.new("POLY")
    spline.points.add(len(vertices) - 1)
    for v, point in zip(spline.points, vertices):
        v.co = (*point, 1)
    obj = place(name, data, (0, 0, 0))
    data.materials.append(finish)
    return obj


def station(name, point, caption, ink, enamel, brass, offset=0):
    top = point + Vector((0, 0, 36))
    rotation = scene.camera.rotation_euler
    ahead = rotation.to_matrix() @ Vector((0, 0, 1))
    up = rotation.to_matrix() @ Vector((0, 1, 0))
    across = rotation.to_matrix() @ Vector((1, 0, 0))
    top += across * offset + ahead * 18
    if offset:
        top -= up * 41
    marker = place(name, None, point)
    marker.empty_display_size = 3
    line(name + " stem", [point, top], 1, ink)
    bpy.ops.mesh.primitive_uv_sphere_add(
        segments=32, ring_count=16, radius=6, location=point
    )
    sphere = bpy.context.object
    sphere.name = name + " stud"
    sphere.data.materials.append(brass)
    for face in sphere.data.polygons:
        face.use_smooth = True
    bpy.ops.mesh.primitive_torus_add(major_radius=7, minor_radius=1.5, location=point)
    bpy.context.object.data.materials.append(ink)
    if not offset:
        top += up * 11
    plaque = bpy.data.curves.new(caption, "FONT")
    plaque.align_x, plaque.align_y = "CENTER", "CENTER"
    plaque.size = 16
    plaque.body = caption
    plaque.materials.append(enamel)
    label = place(caption, plaque, top + ahead * 2)
    label.rotation_euler = rotation
    bpy.context.view_layer.update()
    bpy.ops.mesh.primitive_cube_add(size=1, location=top)
    pad = bpy.context.object
    pad.name = name + " plaque"
    pad.dimensions = (label.dimensions.x + 21, 28, 3)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    pad.rotation_euler = rotation
    pad.data.materials.append(ink)
    bevel = pad.modifiers.new("Round edges", "BEVEL")
    bevel.width, bevel.segments = 1.4, 4
    pad.visible_shadow = label.visible_shadow = False


def journey(walk):
    points = [Vector((x, -z, height(x, -z) + 2.8)) for x, z in walk["points"]]
    ink = material("Ink", (0.004, 0.058, 0.055))
    brass = material("Amber", (1.0, 0.33, 0.005), 0.62)
    enamel = material("Enamel", (1.0, 0.95, 0.75), 0.78)
    base = line("Walk casing", points, 4.6, ink)
    base.location = scene.camera.rotation_euler.to_matrix() @ Vector((0, 0, -3.3))
    route = line("Market walk", points, 3.1, brass)
    route["metres"] = walk["metres"]
    route["minutes"] = walk["minutes"]
    route["season"] = walk["season"]
    # Reveal the curve by length along the polyline. The screen duration is
    # editorial. Leave the two weather estimates with the source network.
    scene.render.fps = 24
    scene.frame_start, scene.frame_end = 1, 289
    route.data.bevel_factor_mapping_end = "SPLINE"
    for frame, amount, label in ((25, 0, "Orchard Lane"), (265, 1, "Market Hall")):
        route.data.bevel_factor_end = amount
        route.data.keyframe_insert(data_path="bevel_factor_end", frame=frame)
        scene.timeline_markers.new(label, frame=frame)
    scene.frame_set(scene.frame_end)
    station("Orchard meeting point", points[0], "Orchard Lane", ink, enamel, brass)
    station("South entrance", points[-1], "Market Hall", ink, enamel, brass, -106)


def record(ref):
    raw = (root / ref["path"]).read_bytes()
    if hashlib.sha256(raw).hexdigest() != ref["digest"]:
        raise ValueError(f"Review the {ref['path']} digest")
    return json.loads(raw)


folder, source, table, blend, still, *options = sys.argv[sys.argv.index("--") + 1 :]
root = Path(folder)
if Path(blend).exists() or Path(still).exists():
    raise ValueError("Choose new destinations for the scene and still")
manifest = json.loads((root / "manifest.json").read_bytes())
index = json.loads(Path(table).read_bytes())
if (
    index["manifest"] != manifest["reference"]["sha"]
    or index["district"] != manifest["reference"]["district"]
):
    raise ValueError("Review the matched G2 location index")
network = record(manifest["network"])
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=str(Path(source).resolve()))
scene = bpy.context.scene
scene["district"] = index["district"]
scene["edition"] = index["version"]
terrain = scene.objects["Terrain"]
terrain.data.materials.clear()
terrain.data.materials.append(material("Sage paper", (0.51, 0.62, 0.374)))
water = scene.objects["River"]
water.data.materials.clear()
water.data.materials.append(material("Glazed river", (0.013, 0.27, 0.29)))
relief = BVHTree.FromObject(terrain, bpy.context.evaluated_depsgraph_get())
grove(index["illustrativeTrees"])
facades()
camera()
journey(network["journeys"]["walk"])
bpy.ops.object.select_all(action="DESELECT")
scene.render.engine = "CYCLES"
scene.cycles.samples = 8 if "--preview" in options else 36
scene.cycles.max_bounces = 3
scene.cycles.use_denoising = True
scene.render.resolution_x = 1920
scene.render.resolution_y = 1200
scene.render.resolution_percentage = 50 if "--preview" in options else 100
scene.render.filepath = "//" + Path(still).name
bpy.ops.wm.save_as_mainfile(filepath=str(Path(blend).resolve()), compress=True)
scene.render.filepath = str(Path(still).resolve())
bpy.ops.render.render(write_still=True)
