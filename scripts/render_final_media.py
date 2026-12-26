"""Render four plates or a complete image sequence from the native timeline.

Use in a disposable background process. No edits are saved to the scene.
"""
import argparse
import hashlib
import json
from math import radians, cos, sin, pi
from pathlib import Path
import sys

import bpy
from mathutils import Matrix, Vector
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from png_privacy import strip_png

parser = argparse.ArgumentParser()
parser.add_argument("--mode", choices=("stills", "movie", "proof"), required=True)
parser.add_argument("--out", type=Path, required=True)
parser.add_argument("--device", choices=("OPTIX", "CPU"), default="OPTIX")
parser.add_argument("--plates-only", action="store_true", help="Skip motion samples in proof mode")
parser.add_argument("--affected-only", action="store_true",
                    help="Only render 01 and both halves of 04 after the plug repair")
args = parser.parse_args(sys.argv[sys.argv.index("--")+1:])
if args.plates_only and args.mode != "proof":
    parser.error("--plates-only applies to proofs")
if args.affected_only and args.mode != "stills":
    parser.error("--affected-only requires --mode stills")
out = (ROOT / args.out).resolve()
source = ROOT / "gt_studio_headphones.blend"
assert out.is_relative_to(ROOT / "work")
assert bpy.app.background and bpy.app.version == (4, 5, 18)
assert Path(bpy.data.filepath).resolve() == source
assert "--factory-startup" in sys.argv and "--disable-autoexec" in sys.argv
out.mkdir(parents=True, exist_ok=False)
raw = out / "rgba"
raw.mkdir()
scene = bpy.context.scene
camera = scene.camera
objects = scene.objects
assert scene.get("Revision") == "v002"
assert (scene.frame_start, scene.frame_end, scene.render.fps) == (1, 120, 24)
proof = args.mode == "proof"
width, height = (768, 432) if proof else (1920, 1080)
samples = {"proof": 6, "movie": 20, "stills": 48}[args.mode]
render = scene.render
render.engine = "CYCLES"
render.film_transparent = True
render.use_stamp = render.use_stamp_filename = False
render.use_persistent_data = True
render.image_settings.file_format = "PNG"
render.image_settings.color_mode = "RGBA"
render.image_settings.color_depth = "8"
render.image_settings.compression = 18
render.resolution_percentage = 100
render.pixel_aspect_x = render.pixel_aspect_y = 1
render.resolution_y = height
cycles = scene.cycles
cycles.samples = samples
cycles.use_denoising = True
cycles.denoiser = "OPENIMAGEDENOISE"
cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
cycles.use_adaptive_sampling = False
cycles.seed = 23292
cycles.use_animated_seed = False
cycles.max_bounces = 5
cycles.sample_clamp_indirect = 4
cycles.device = "CPU"
devices = ["CPU"]
if args.device == "OPTIX":
    pref = bpy.context.preferences.addons["cycles"].preferences
    pref.compute_device_type = "OPTIX"
    pref.refresh_devices()
    for d in pref.devices:
        d.use = d.type == "OPTIX"
    devices = [d.name for d in pref.devices if d.use]
    if not devices:
        raise RuntimeError("Missing OptiX device")
    cycles.device = "GPU"

# A broad key, soft warm bevel light and two narrow edge reflections.
scene.world.node_tree.nodes["Background"].inputs[1].default_value = .38
scene.view_settings.exposure = -.63
for i, gain in enumerate((1.16, .62, 1.28, .70, .92, 1.14)):
    lamp = objects[f"Softbox {i}"].data
    lamp.energy *= gain
    if i in (4, 5):
        lamp.size_y = .31
        lamp.size = .046

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

meta = dict(source_sha256=digest(source), frame_rate=24, mode=args.mode, size=[width, height],
            engine=render.engine, device=args.device, devices=devices, samples=samples,
            denoiser=cycles.denoiser, denoising_input=cycles.denoising_input_passes,
            exposure=scene.view_settings.exposure, shots=[], outputs={})
print("SETUP", json.dumps(meta), flush=True)
parts = [o for o in objects if o.type in {"MESH", "CURVE"} and not o.hide_render]
assert len(parts) == 288
camera.data.type = "PERSP"
camera.data.sensor_fit = "HORIZONTAL"
camera.data.sensor_width = 36
camera.data.dof.use_dof = False

def aim(point, direction, distance, roll):
    normal = Vector(direction).normalized()
    camera.location = Vector(point) + normal * distance
    camera.rotation_euler = (normal.to_track_quat("Z", "Y").to_matrix()
                             @ Matrix.Rotation(radians(roll), 3, "Z")).to_euler()
    bpy.context.view_layer.update()

def fit(distance, coverage):
    """Measure projected evaluated surfaces, including the entire cable."""
    view = camera.matrix_world.inverted()
    graph = bpy.context.evaluated_depsgraph_get()
    low, high = np.full(2, np.inf), np.full(2, -np.inf)
    for obj in parts:
        if obj.hide_render:
            continue
        ev = obj.evaluated_get(graph)
        mesh = ev.to_mesh()
        try:
            v = np.empty(3 * len(mesh.vertices), dtype=np.float32)
            mesh.vertices.foreach_get("co", v)
            m = np.array(view @ ev.matrix_world, dtype=np.float32)
            xyz = v.reshape(-1, 3) @ m[:3, :3].T + m[:3, 3]
            assert xyz[:, 2].max() < -camera.data.clip_start
            xy = -distance * xyz[:, :2] / xyz[:, 2:3]
            low = np.minimum(low, xy.min(axis=0))
            high = np.maximum(high, xy.max(axis=0))
        finally:
            ev.to_mesh_clear()
    w, h = high - low
    return np.array([max(w, h * width/height)/coverage, *((low + high)*.5)])

def lens(distance, span, x=0, y=0):
    camera.data.lens = 36 * distance / span
    camera.data.shift_x, camera.data.shift_y = x/span, y/span

def backdrop(w, h):
    """A fixed, softly lit slate sweep with subtle quantization dither."""
    y, x = np.mgrid[-1:1:complex(h), -1:1:complex(w)].astype(np.float32)
    halo = np.exp(-1.65*((x-.18)**2 + (.73*y+.18)**2))
    edge = np.exp(-3*((x+.83)**2 + (.68*y-.55)**2))
    color = np.array([10, 17, 25], np.float32)
    bg = color + halo[..., None]*np.array([58, 78, 80], np.float32)
    bg += edge[..., None]*np.array([42, 37, 34], np.float32)
    bg += np.random.default_rng(23292).uniform(-.75, .75, (h, w, 1)).astype(np.float32)
    return bg / 255

backgrounds = {}
def shoot(label, w, whole=False):
    render.resolution_x = w
    path = raw / (label + ".png")
    render.filepath = str(path)
    if "FINISHED" not in bpy.ops.render.render(write_still=True):
        raise RuntimeError("Render cancelled")
    strip_png(path)
    img = bpy.data.images.load(str(path), check_existing=False)
    try:
        assert tuple(img.size) == (w, height) and img.channels == 4
        buf = np.empty(w*height*4, np.float32)
        img.pixels.foreach_get(buf)
    finally:
        bpy.data.images.remove(img)
    rgba = buf.reshape(height, w, 4)
    alpha = rgba[:, :, 3:]
    y, x = np.where(alpha[:, :, 0] > 0)
    assert np.isfinite(buf).all() and len(x) > .03*w*height
    rect = list(map(int, (x.min(), height-1-y.max(), x.max(), height-1-y.min())))
    margin = min(rect[0], rect[1], w-1-rect[2], height-1-rect[3])
    if whole:
        assert margin >= height*.025, (label, rect)
    info = dict(label=label, frame=scene.frame_current, width=w, alpha_bounds=rect,
                margin_px=margin, whole=whole, visible_parts=sum(not o.hide_render for o in parts),
                lens_mm=camera.data.lens, camera_xyz=list(camera.location),
                camera_euler=list(camera.rotation_euler), shift=[camera.data.shift_x, camera.data.shift_y])
    meta["shots"].append(info)
    print("SHOT", label, "bounds", rect, "margin", margin, flush=True)
    if w not in backgrounds:
        backgrounds[w] = backdrop(w, height)
    return rgba[:, :, :3]*alpha + backgrounds[w]*(1-alpha)

def save(name, rgb):
    path = out / (name + ".png")
    assert rgb.shape == (height, width, 3) and rgb.std() > .035
    img = bpy.data.images.new(name, width=width, height=height, alpha=False, float_buffer=False)
    img.colorspace_settings.name = "sRGB"
    pixels = np.ones((height, width, 4), np.float32)
    pixels[:, :, :3] = rgb
    img.pixels.foreach_set(pixels.ravel())
    img.filepath_raw = str(path)
    img.file_format = "PNG"
    img.save()
    strip_png(path)
    bpy.data.images.remove(img)
    meta["outputs"][path.name] = digest(path)
    (out / "renders.json").write_text(json.dumps(meta, indent=2), encoding="utf8")

def movie_pose(frame):
    scene.frame_set(frame)
    t = .5 - .5*cos(pi*(frame-1)/119)
    az = radians(-42 + 59*t)
    el = radians(16 - 9*sin(pi*t))
    aim((0, 0, 0), (sin(az)*cos(el), -cos(az)*cos(el), sin(el)), .88, -10 + 13*t)

def sequence():
    # Smooth the measured camera offsets separately from the mechanical motion.
    keys = list(range(1, 121, 4)) + [120]
    values = []
    for frame in keys:
        movie_pose(frame)
        values.append(fit(.88, .875))
    kernel = np.exp(-.5*(np.arange(-10, 11)/4)**2)
    tracks = []
    for column in np.asarray(values).T:
        arr = np.interp(np.arange(1, 121), keys, column)
        tracks.append(np.convolve(np.pad(arr, 10, mode="edge"), kernel/kernel.sum(), mode="valid"))
    frames = (1, 19, 34, 45, 58, 70, 88, 103, 111, 120) if proof else range(1, 121)
    for frame in frames:
        movie_pose(frame)
        lens(.88, *(v[frame-1] for v in tracks))
        name = f"frame_{frame:04d}"
        save(name, shoot(name, width, True))

def plates():
    scene.frame_set(1)
    aim((0, 0, .01), (1.04, -1, .39), .66, -47)
    lens(.66, *fit(.66, .89))
    save("01_hero_three_quarter", shoot("hero", width, True))

    if not args.affected_only:
        scene.frame_set(34)
        for obj in parts:
            obj.hide_render = obj.name.startswith("L | ")
        hinge = objects["R | Fold"].matrix_world.translation
        aim(hinge + Vector((0, 0, .0175)), (1, -.82, .17), .223, 60)
        lens(.223, .116)
        save("03_fold_hinge_detail", shoot("hinge", width))

    scene.frame_set(1)
    for obj in parts:
        obj.hide_render = obj.name.startswith("R | ")
    left = objects["L | Capsule"].matrix_world
    aim(left @ Vector((.007, .014, -.043)), (-.80, -1, -.37), .21, -12)
    lens(.21, .070)
    a = shoot("anc_and_lead", width//2)
    scene.frame_set(12)
    for obj in parts:
        obj.hide_render = obj.name.startswith("L | ")
    right = objects["R | Capsule"].matrix_world
    aim(right @ Vector((.013, -.015, -.045)), (1, -.58, -.90), .216, 14)
    lens(.216, .077)
    b = shoot("volume_and_usb", width//2)
    pair = np.concatenate((a, b), axis=1)
    pair[:, width//2-1:width//2+1] = (.65, .51, .36)
    save("04_controls_cable_rear", pair)
    if args.affected_only:
        return

    # Isolate real components and separate them axially, only in this process.
    offsets = {"Diaphragm 40": -86, "Suspension": -61, "Coil former": -39,
               "Voice coil": -36, "Driver basket": 0, "Basket flange": 1,
               "Flux return": 41, "Magnet": 68, "Pole piece": 104, "Pole plate": 104}
    for obj in parts:
        suffix = obj.name.removeprefix("R | ")
        obj.hide_render = not (obj.name.startswith("R | ") and
                               (suffix in offsets or suffix.startswith(("Basket bolt", "Basket slot"))))
        if not obj.hide_render:
            obj.location.x += offsets.get(suffix, 0)*.001
    bpy.context.view_layer.update()
    aim(right.translation, right.to_3x3() @ Vector((-.59, -1, .26)), .51, -11)
    lens(.51, *fit(.51, .89))
    save("02_driver_cutaway_or_detail", shoot("driver", width, True))

if args.mode in {"movie", "proof"} and not args.plates_only:
    sequence()
if args.mode in {"stills", "proof"}:
    plates()
assert digest(source) == meta["source_sha256"]
print("DONE", args.mode, len(meta["outputs"]), "outputs", flush=True)
