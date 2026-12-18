# Leo short: "What if you could hear everyone's thoughts?"  (14 shots, 24 fps, 9:16)
# Builds the bedroom + corridor procedurally (no Poly Haven needed), drives the pack's boy rig ("Kid_rig" = Leo)
# and renders any frames. Every frame is computed from time t, so any frame can be rendered on its own.
#
#   python -I leo_build.py -- <out_dir> <samples> <width> <frames>
#   frames: "sheet" (one frame per shot) | "a-b" (range) | "1,50,99" (list) | "all" | "none" (just save the .blend)
import bpy, bmesh, sys, os, math, json, random, subprocess, wave
import numpy as np
from mathutils import Vector, Matrix, Quaternion, Euler

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT = os.path.abspath(argv[0] if argv else "output/leo")
SAMPLES = int(argv[1]) if len(argv) > 1 else 24
WIDTH = int(argv[2]) if len(argv) > 2 else 540
FRAMES = argv[3] if len(argv) > 3 else "sheet"
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE); import doc_pose as D
X, Y, Z = D.X, D.Y, D.Z
os.makedirs(OUT, exist_ok=True)

FPS = 24
TIMING = json.load(open(os.path.join(ROOT, "timing", "timing.json")))
DUR = TIMING["duration"]; N = int(DUR * FPS)
def line_t(text, which="start"):
    for l in TIMING["lines"]:
        if l["text"] == text: return l[which]
    raise KeyError(text)
SH = {}
for l in TIMING["lines"]:
    a = SH.setdefault(l["shot"], [l["start"], l["end"]]); a[1] = max(a[1], l["end"])
SHOT_START = {k: v[0] for k, v in SH.items()}
SHOT_START[1] = 0.0
def shot_at(t):
    cur = 1
    for k in sorted(SHOT_START):
        if t >= SHOT_START[k] - 1e-6: cur = k
    s = SHOT_START[cur]; e = SHOT_START.get(cur + 1, DUR)
    return cur, min(1.0, max(0.0, (t - s) / (e - s))), t - s

def smooth(x): x = min(1, max(0, x)); return x * x * (3 - 2 * x)
def lerp(a, b, k): return a + (b - a) * k
def Rz(deg): return Matrix.Rotation(math.radians(deg), 3, Z)
def upd(): bpy.context.view_layer.update()

# ------------------------------------------------------------------ open the ready-made characters
bpy.ops.wm.open_mainfile(filepath=os.path.join(ROOT, "assets", "family_ready.blend"))
sc = bpy.context.scene
for n in ("Backdrop", "Fill", "Key", "Rim", "RimL"):
    o = bpy.data.objects.get(n)
    if o: bpy.data.objects.remove(o, do_unlink=True)
cam = bpy.data.objects["Cam"]; cd = cam.data
LEO = bpy.data.objects["Kid_rig"]; LEOB = bpy.data.objects["Kid_body"]
MOM = bpy.data.objects["Mom_rig"]; MOMB = bpy.data.objects["Mom_body"]
for o in (LEO, MOM, cam): o.animation_data_clear(); o.rotation_mode = "XYZ"
for o in bpy.data.objects:
    if o.type in ("MESH", "CURVE") and any(p and p.name in ("Mom_rig",) for p in (o.parent,)): pass
MOM_OBJS = [o for o in bpy.data.objects if o == MOM or o.parent == MOM or o.name.startswith("Mom_")]
LEO_OBJS = [o for o in bpy.data.objects if o == LEO or o.parent == LEO or o.name.startswith("Kid_")]

# ------------------------------------------------------------------ materials + primitives
def mat(name, rgb, rough=0.7, metal=0.0, emit=None, es=1.0, alpha=1.0, spec=0.5):
    m = bpy.data.materials.new(name); m.use_nodes = True; b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*rgb, 1); b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if emit: b.inputs["Emission Color"].default_value = (*emit, 1); b.inputs["Emission Strength"].default_value = es
    return m
def noise_bump(m, scale=40, strength=0.15):
    nt = m.node_tree; b = nt.nodes["Principled BSDF"]
    n = nt.nodes.new("ShaderNodeTexNoise"); n.inputs["Scale"].default_value = scale; n.inputs["Detail"].default_value = 8
    bp = nt.nodes.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = strength
    nt.links.new(n.outputs["Fac"], bp.inputs["Height"]); nt.links.new(bp.outputs["Normal"], b.inputs["Normal"])
def planks(name, c1, c2, scale=14):
    m = mat(name, c1, 0.45); nt = m.node_tree; b = nt.nodes["Principled BSDF"]
    tc = nt.nodes.new("ShaderNodeTexCoord"); wv = nt.nodes.new("ShaderNodeTexWave"); wv.wave_type = "BANDS"
    wv.inputs["Scale"].default_value = scale; wv.inputs["Distortion"].default_value = 6; wv.inputs["Detail"].default_value = 3
    wv.bands_direction = "X"
    ramp = nt.nodes.new("ShaderNodeMix"); ramp.data_type = "RGBA"
    ramp.inputs[6].default_value = (*c1, 1); ramp.inputs[7].default_value = (*c2, 1)
    nt.links.new(tc.outputs["Object"], wv.inputs["Vector"]); nt.links.new(wv.outputs["Fac"], ramp.inputs[0])
    nt.links.new(ramp.outputs[2], b.inputs["Base Color"]); return m
MATS = dict(
    wall=mat("wall", (0.30, 0.33, 0.38), 0.9), wall2=mat("wall2", (0.42, 0.44, 0.40), 0.9), ceil=mat("ceil", (0.55, 0.55, 0.57), 0.95),
    floor=planks("floor", (0.12, 0.075, 0.045), (0.20, 0.13, 0.08)), carpet=mat("carpet", (0.10, 0.12, 0.17), 0.95),
    bed=mat("bed", (0.07, 0.09, 0.18), 0.85), sheet=mat("sheet", (0.55, 0.57, 0.62), 0.85), blanket=mat("blanket", (0.14, 0.22, 0.38), 0.95),
    pillow=mat("pillow", (0.75, 0.76, 0.80), 0.9), wood=mat("wood", (0.15, 0.09, 0.05), 0.5), white=mat("white", (0.8, 0.8, 0.8), 0.5),
    metal=mat("metal", (0.75, 0.72, 0.65), 0.25, metal=1.0), dark=mat("dark", (0.02, 0.02, 0.025), 0.8),
    door1=mat("door1", (0.30, 0.17, 0.10), 0.5), door2=mat("door2", (0.12, 0.22, 0.20), 0.5), door3=mat("door3", (0.28, 0.08, 0.07), 0.5),
    door4=mat("door4", (0.22, 0.20, 0.12), 0.5), doormain=mat("doormain", (0.38, 0.30, 0.20), 0.45),
    clock=mat("clock", (0.0, 0.0, 0.0), 0.5, emit=(1.0, 0.08, 0.04), es=14.0),
    panel=mat("panel", (0.9, 1.0, 0.95), 0.5, emit=(0.85, 1.0, 0.92), es=6.0),
    slit=mat("slit", (1, 1, 1), 0.5, emit=(1.0, 0.8, 0.5), es=18.0),
    exitsign=mat("exitsign", (0, 0, 0), 0.5, emit=(0.1, 1.0, 0.3), es=9.0),
    sky=mat("sky", (0.01, 0.02, 0.05), 1.0, emit=(0.06, 0.10, 0.22), es=1.2),
    dust=mat("dust", (1, 1, 1), 0.5, emit=(0.8, 0.9, 1.0), es=3.0),
)
noise_bump(MATS["wall"], 90, 0.05); noise_bump(MATS["wall2"], 90, 0.05); noise_bump(MATS["blanket"], 160, 0.3)
def link(o): sc.collection.objects.link(o) if o.name not in sc.collection.objects else None; return o
def box(name, c, s, m, bevel=0.0):
    me = bpy.data.meshes.new(name); bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=Vector(s), verts=bm.verts); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); o.location = c; o.data.materials.append(m); sc.collection.objects.link(o)
    if bevel:
        bv = o.modifiers.new("bv", "BEVEL"); bv.width = bevel; bv.segments = 2
    for p in o.data.polygons: p.use_smooth = bool(bevel)
    return o
def cyl(name, c, r, h, m, axis="Z", seg=24):
    me = bpy.data.meshes.new(name); bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r, radius2=r, depth=h); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); o.location = c; o.data.materials.append(m); sc.collection.objects.link(o)
    if axis == "X": o.rotation_euler = (0, math.radians(90), 0)
    if axis == "Y": o.rotation_euler = (math.radians(90), 0, 0)
    for p in o.data.polygons: p.use_smooth = True
    return o
def sphere(name, c, r, m, scale=(1, 1, 1), seg=24):
    me = bpy.data.meshes.new(name); bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=seg // 2, radius=r)
    bm.to_mesh(me); bm.free(); o = bpy.data.objects.new(name, me); o.location = c; o.scale = scale
    o.data.materials.append(m); sc.collection.objects.link(o)
    for p in o.data.polygons: p.use_smooth = True
    return o
def area(name, loc, target, size, energy, col, shape="RECTANGLE", sy=None):
    d = bpy.data.lights.new(name, "AREA"); d.energy = energy; d.color = col; d.shape = shape; d.size = size
    if sy: d.size_y = sy
    o = bpy.data.objects.new(name, d); o.location = loc; sc.collection.objects.link(o)
    o.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler(); return o
def point(name, loc, energy, col, r=0.05):
    d = bpy.data.lights.new(name, "POINT"); d.energy = energy; d.color = col; d.shadow_soft_size = r
    o = bpy.data.objects.new(name, d); o.location = loc; sc.collection.objects.link(o); return o

# ------------------------------------------------------------------ BEDROOM (x -2..2, y -2..2, h 2.5)  corridor beyond y=-2 along -Y
H = 2.5; T = 0.1
box("floorA", (0, 0, -0.05), (4.2, 4.2, 0.1), MATS["floor"]); box("ceilA", (0, 0, H + 0.05), (4.2, 4.2, 0.1), MATS["ceil"])
box("wallBack", (0, 2.05, H / 2), (4.2, T, H), MATS["wall"]); box("wallLeft", (-2.05, 0, H / 2), (T, 4.2, H), MATS["wall"])
# right wall with a window y 0.2..1.5, z 0.95..2.0
WY0, WY1, WZ0, WZ1 = 0.2, 1.5, 0.95, 2.0
box("wallR_a", (2.05, (-2.1 + WY0) / 2, H / 2), (T, WY0 + 2.1, H), MATS["wall"]); box("wallR_b", (2.05, (WY1 + 2.1) / 2, H / 2), (T, 2.1 - WY1, H), MATS["wall"])
box("wallR_c", (2.05, (WY0 + WY1) / 2, WZ0 / 2), (T, WY1 - WY0, WZ0), MATS["wall"]); box("wallR_d", (2.05, (WY0 + WY1) / 2, (WZ1 + H) / 2), (T, WY1 - WY0, H - WZ1), MATS["wall"])
box("winsky", (3.0, 0.85, 1.5), (0.05, 3.0, 2.2), MATS["sky"])
for nm, c, s in (("wf1", (2.0, 0.85, 1.475), (0.05, 0.04, 1.05)), ("wf2", (2.0, 0.85, 1.475), (0.05, 1.3, 0.04)), ("wf3", (2.0, WY0, 1.475), (0.05, 0.05, 1.05)), ("wf4", (2.0, WY1, 1.475), (0.05, 0.05, 1.05))):
    box(nm, c, s, MATS["white"])
# front wall y=-2 with the door opening x 0.55..1.45, z 0..2.05
DX0, DX1, DZ = 0.55, 1.45, 2.05
box("wallF_a", ((-2.1 + DX0) / 2, -2.05, H / 2), (DX0 + 2.1, T, H), MATS["wall"]); box("wallF_b", ((DX1 + 2.1) / 2, -2.05, H / 2), (2.1 - DX1, T, H), MATS["wall"])
box("wallF_c", ((DX0 + DX1) / 2, -2.05, (DZ + H) / 2), (DX1 - DX0, T, H - DZ), MATS["wall"])
# bed
box("bedframe", (-1.1, 1.0, 0.18), (1.25, 2.05, 0.36), MATS["wood"], 0.01); box("mattress", (-1.1, 1.0, 0.395), (1.2, 2.0, 0.17), MATS["sheet"], 0.04)
box("headboard", (-1.1, 2.0, 0.75), (1.35, 0.08, 1.0), MATS["wood"], 0.015)
sphere("pillow", (-1.1, 1.65, 0.53), 0.3, MATS["pillow"], (1.0, 0.75, 0.32))
blanket = box("blanket", (-1.1, 0.78, 0.50), (1.16, 1.15, 0.2), MATS["blanket"], 0.06)
sub = blanket.modifiers.new("sub", "SUBSURF"); sub.levels = 2; sub.render_levels = 2
# nightstand + clock
box("nightstand", (-0.2, 1.75, 0.25), (0.42, 0.42, 0.5), MATS["wood"], 0.01)
box("clockbody", (-0.2, 1.75, 0.57), (0.2, 0.1, 0.12), MATS["dark"], 0.01)
bpy.ops.object.text_add(location=(-0.2, 1.695, 0.57), rotation=(math.radians(90), 0, 0))
ctext = bpy.context.active_object; ctext.data.body = "2:47"; ctext.data.size = 0.07; ctext.data.align_x = "CENTER"; ctext.data.align_y = "CENTER"
ctext.data.extrude = 0.004; ctext.data.materials.append(MATS["clock"]); ctext.name = "ClockText"
# furniture for set dressing: desk + chair + shelf + rug
box("rug", (0.2, 0.3, 0.008), (2.2, 1.6, 0.016), MATS["carpet"])
box("desk", (1.45, -1.2, 0.38), (1.0, 0.55, 0.76), MATS["wood"], 0.01); box("shelf", (-1.95, -0.6, 1.1), (0.25, 1.6, 0.04), MATS["wood"])
box("shelf2", (-1.95, -0.6, 1.5), (0.25, 1.6, 0.04), MATS["wood"])
rnd = random.Random(2)
for i in range(11):
    h = rnd.uniform(0.18, 0.27); box(f"book{i}", (-1.93, -1.25 + i * 0.1, 1.12 + h / 2), (0.16, 0.06, h), mat(f"bk{i}", (rnd.random() * 0.4, rnd.random() * 0.3, rnd.random() * 0.4), 0.7))
# bedroom lights: cold moonlight through the window, a faint spill from the clock
moon = area("Moon", (3.2, 0.85, 1.7), (-0.5, 0.7, 0.4), 1.3, 900, (0.55, 0.68, 1.0), sy=1.1)
clk = point("ClockGlow", (-0.2, 1.55, 0.6), 1.6, (1.0, 0.12, 0.05), 0.04)
fillA = area("RoomFill", (0.0, 0.0, 2.35), (0, 0, 0), 3.0, 55, (0.35, 0.42, 0.7))

# ------------------------------------------------------------------ DOOR (hinge x=0.55, swings into the corridor) + lever handle
hinge = bpy.data.objects.new("DoorHinge", None); hinge.location = (DX0, -2.0, 0); sc.collection.objects.link(hinge)
leaf = box("DoorLeaf", ((DX1 - DX0) / 2 - 0.005, 0, DZ / 2), (DX1 - DX0 - 0.01, 0.045, DZ - 0.01), MATS["doormain"], 0.008); leaf.parent = hinge
box("doorframeL", (DX0 - 0.02, -2.0, DZ / 2), (0.04, 0.14, DZ), MATS["white"]).name = "dfL"
box("doorframeR", (DX1 + 0.02, -2.0, DZ / 2), (0.04, 0.14, DZ), MATS["white"]).name = "dfR"
box("doorframeT", ((DX0 + DX1) / 2, -2.0, DZ + 0.02), (DX1 - DX0 + 0.08, 0.14, 0.04), MATS["white"]).name = "dfT"
HP = Vector((1.36, -1.96, 0.97))          # lever pivot (the rose), inside face of the door
rose = cyl("Rose", HP + Vector((0, -0.002, 0)), 0.03, 0.012, MATS["metal"], "Y"); rose.parent = hinge; rose.matrix_parent_inverse = Matrix.Translation(-hinge.location)
lever_pivot = bpy.data.objects.new("LeverPivot", None); lever_pivot.location = HP; sc.collection.objects.link(lever_pivot)
lever_pivot.parent = hinge; lever_pivot.matrix_parent_inverse = Matrix.Translation(-hinge.location)
LEVER_R = 0.0105; LEVER_L = 0.13
lv = cyl("Lever", (-LEVER_L / 2, 0.026, 0), LEVER_R, LEVER_L, MATS["metal"], "X"); lv.parent = lever_pivot
lv2 = cyl("LeverStem", (0, 0.013, 0), 0.008, 0.026, MATS["metal"], "Y"); lv2.parent = lever_pivot
LEVER_CENTER_LOCAL = Vector((-LEVER_L / 2, 0.026, 0))
# light leaking under the door from the corridor
slitlight = area("DoorSlit", (1.0, -2.0, 0.012), (1.0, 0.5, 0.0), 0.9, 40, (1.0, 0.8, 0.55), sy=0.02)
box("slitmesh", (1.0, -2.012, 0.006), (0.86, 0.012, 0.012), MATS["slit"])

# ------------------------------------------------------------------ CORRIDOR (x 0.05..1.95, y -2.05..-16)
CL = 16.0; CX0, CX1 = 0.05, 1.95
box("floorB", (1.0, -9.0, -0.05), (1.9, 14.2, 0.1), MATS["carpet"]); box("ceilB", (1.0, -9.0, H + 0.05), (1.9, 14.2, 0.1), MATS["ceil"])
box("wallBL", (CX0 - 0.05, -9.0, H / 2), (T, 14.2, H), MATS["wall2"]); box("wallBR", (CX1 + 0.05, -9.0, H / 2), (T, 14.2, H), MATS["wall2"])
box("wallEnd", (1.0, -CL - 0.05, H / 2), (2.1, T, H), MATS["wall2"])
box("exit", (1.0, -CL + 0.0, 2.2), (0.5, 0.03, 0.18), MATS["exitsign"])
DOORS = []
for i, (y, side, mk) in enumerate([(-4.5, "L", "door1"), (-6.3, "R", "door2"), (-8.0, "L", "door3"), (-9.8, "R", "door4"), (-11.5, "L", "door2"), (-13.3, "R", "door1")]):
    x = CX0 + 0.03 if side == "L" else CX1 - 0.03; sx = 1 if side == "L" else -1
    box(f"door{i}", (x, y, 1.0), (0.05, 0.92, 2.0), MATS[mk], 0.01)
    box(f"doorframe{i}", (x - sx * 0.005, y, 1.04), (0.03, 1.06, 2.08), MATS["white"])
    box(f"plaque{i}", (x + sx * 0.03, y - 0.28, 1.5), (0.01, 0.09, 0.06), MATS["metal"])
    sphere(f"knob{i}", (x + sx * 0.06, y + 0.35, 0.98), 0.03, MATS["metal"])
    box(f"doorslit{i}", (x + sx * 0.02, y, 0.006), (0.02, 0.84, 0.012), MATS["slit"])
    point(f"behind{i}", (x + sx * 0.12, y, 0.05), 14, (1.0, 0.75, 0.45), 0.03)
PANELS = []
for i, y in enumerate((-3.2, -6.0, -8.8, -11.6, -14.4)):
    box(f"panel{i}", (1.0, y, H - 0.01), (0.35, 1.0, 0.02), MATS["panel"])
    L = area(f"CorrL{i}", (1.0, y, H - 0.05), (1.0, y, 0), 1.0, 55, (0.8, 1.0, 0.9), sy=0.5); PANELS.append(L)
# ------------------------------------------------------------------ floating dust (ceiling shot)
DUST = []
dr = random.Random(5)
for i in range(28):
    s = sphere(f"dust{i}", (dr.uniform(-1.5, 1.5), dr.uniform(-1.5, 1.5), dr.uniform(2.0, 2.4)), 0.006, MATS["dust"], seg=8); DUST.append((s, dr.random() * 6.28, dr.uniform(0.02, 0.06)))
# pendant lamp for the ceiling shot
pend = bpy.data.objects.new("Pendant", None); pend.location = (0.0, 0.2, H); sc.collection.objects.link(pend)
cyl("cord", (0, 0, -0.2), 0.004, 0.4, MATS["dark"]).parent = pend
shade = sphere("shade", (0, 0, -0.45), 0.17, MATS["white"], (1, 1, 0.65)); shade.parent = pend

# ------------------------------------------------------------------ world + render
w = bpy.data.worlds["W"] if "W" in bpy.data.worlds else bpy.data.worlds.new("W"); sc.world = w; w.use_nodes = True
bg = w.node_tree.nodes["Background"]; bg.inputs["Color"].default_value = (0.004, 0.006, 0.014, 1); bg.inputs["Strength"].default_value = 1.0
r = sc.render; r.engine = "CYCLES"; sc.cycles.device = "CPU"; sc.cycles.samples = SAMPLES
sc.cycles.use_denoising = True; sc.cycles.max_bounces = 6; sc.cycles.diffuse_bounces = 3; sc.cycles.glossy_bounces = 3
sc.cycles.transmission_bounces = 4; sc.cycles.volume_bounces = 0; sc.cycles.sample_clamp_indirect = 8
r.resolution_x = WIDTH; r.resolution_y = int(WIDTH * 16 / 9) // 2 * 2; r.resolution_percentage = 100
r.use_persistent_data = True; r.fps = FPS; sc.frame_start = 1; sc.frame_end = N; r.use_motion_blur = False
try: sc.view_settings.view_transform = "AgX"; sc.view_settings.look = "AgX - Medium High Contrast"
except Exception: pass
sc.view_settings.exposure = 0.3
# fade-to-black card for shot 10 (hidden until needed)
blk = box("BlackCard", (0, 0, 0), (3, 3, 0.01), MATS["dark"]); blk.hide_render = True

# ------------------------------------------------------------------ talking audio loudness (only for Leo's whisper "Who's there?")
wavp = os.path.join(OUT, "_vo16k.wav")
if not os.path.exists(wavp):
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", os.path.join(ROOT, "audio", "vo_trimmed.mp3"), "-ac", "1", "-ar", "16000", wavp], check=True)
wv = wave.open(wavp); SR = wv.getframerate(); raw = np.frombuffer(wv.readframes(wv.getnframes()), np.int16).astype(np.float32) / 32768
LOUD = np.zeros(N + 2)
for f in range(N):
    a = raw[int(f / FPS * SR): int((f + 1) / FPS * SR)]; LOUD[f] = float(np.sqrt((a ** 2).mean())) if len(a) else 0
LOUD /= max(1e-4, np.percentile(LOUD, 95))

# ------------------------------------------------------------------ faces
def sym(**kw):
    out = {}
    for k, v in kw.items():
        if k.endswith("_"): out[k[:-1] + "Left"] = v; out[k[:-1] + "Right"] = v
        else: out[k] = v
    return out
EXPR = {
    "neutral": sym(mouthSmile_=0.12), "sleepy": sym(eyeBlink_=0.0, browDown_=0.1, mouthSmile_=0.05),
    "shock": sym(eyeWide_=0.9, browInnerUp=0.9, browOuterUp_=0.8, jawOpen=0.55, mouthFunnel=0.25),
    "uneasy": sym(eyeWide_=0.5, browInnerUp=0.8, mouthFrown_=0.25, mouthPress_=0.25, jawOpen=0.06),
    "panic": sym(eyeWide_=0.8, browInnerUp=1.0, mouthStretch_=0.6, mouthFrown_=0.4, jawOpen=0.2, mouthLowerDown_=0.4),
    "pain": sym(eyeSquint_=0.8, browDown_=0.45, browInnerUp=0.7, mouthStretch_=0.5, mouthFrown_=0.6, noseSneer_=0.4, jawOpen=0.1),
    "relieved": sym(mouthSmile_=0.45, browInnerUp=0.35, cheekSquint_=0.2, eyeSquint_=0.1),
    "smile": sym(mouthSmile_=1.0, cheekSquint_=0.7, eyeSquint_=0.45, mouthDimple_=0.5, jawOpen=0.12),
}
BOOST = 1.6
for o in bpy.data.objects:
    if "teeth" in o.name.lower():
        for sl in o.material_slots:
            m = sl.material
            if m and m.node_tree:
                for n in m.node_tree.nodes:
                    if n.type == "BSDF_PRINCIPLED":
                        for l in list(n.inputs["Base Color"].links): m.node_tree.links.remove(l)
                        tx = next((x for x in m.node_tree.nodes if x.type == "TEX_IMAGE"), None)
                        if tx: m.node_tree.links.new(tx.outputs["Color"], n.inputs["Base Color"])
                        n.inputs["Roughness"].default_value = 0.28; n.inputs["Coat Weight"].default_value = 0.3; n.inputs["Subsurface Weight"].default_value = 0.15
EXKEYS = {b: [k for k in b.data.shape_keys.key_blocks if k.name.startswith("!ex-")] for b in (LEOB, MOMB)}
RIG_OF = {LEOB: LEO, MOMB: MOM}
def blink_val(t, seed):
    rnd = random.Random(seed); b = 0.7
    while b < DUR + 1:
        d = (t - b) * FPS
        if 0 <= d <= 8: return [0, 0.35, 0.8, 1, 1, 0.8, 0.5, 0.2, 0][int(d)]
        b += rnd.uniform(2.0, 3.6)
    return 0.0
def set_face(body, t, e1, e2=None, k=0.0, talk=0.0, blink=None):
    a = EXPR[e1]; b = EXPR[e2] if e2 else a; jaw = 0.0
    for kb in EXKEYS[body]:
        u = kb.name[4:]; v = lerp(a.get(u, 0.0), b.get(u, 0.0), k) * BOOST
        if u == "jawOpen": jaw = min(1.0, v + talk * 0.35); v = jaw * 0.25
        if u == "mouthFunnel": v += talk * 0.15
        if u.startswith("eyeBlink"): v = max(v, blink if blink is not None else blink_val(t, 3 if body is MOMB else 8))
        kb.value = min(1.0, v)
    arm = RIG_OF[body]; jb = arm.pose.bones["jaw"]; jb.matrix_basis.identity(); upd()
    hb = arm.pose.bones["head"]; left = (arm.matrix_world.to_3x3() @ hb.matrix.to_3x3() @ Vector((1, 0, 0))).normalized()
    D.rot_world(arm, jb, left, 17.0 * jaw)
for o in LEO_OBJS + MOM_OBJS:
    if o.name.endswith(("TearL", "TearR", "LidL", "LidR")) : o.hide_render = True

# ------------------------------------------------------------------ legs: IK with knee poles (from the pack's director, generalised)
RIG = {}
for arm in (LEO, MOM):
    arm.location = (0, 0, 0); arm.rotation_euler = (0, 0, 0)
    for pb in arm.pose.bones:
        pb.matrix_basis.identity()
        for c in list(pb.constraints): pb.constraints.remove(c)
    upd(); P = arm.pose.bones; feet = {}
    for s in ("L", "R"):
        a = P["lowerleg02." + s].tail
        feet[s] = (abs(a.x), a.y, a.z, (arm.matrix_world @ P["foot." + s].matrix).to_3x3().normalized())
    hip = (P["upperleg01.L"].head + P["upperleg01.R"].head) / 2
    thigh = (P["upperleg01.L"].head - P["lowerleg01.L"].head).length; shin = (P["lowerleg01.L"].head - P["lowerleg02.L"].tail).length
    tg, rt, pl = {}, {}, {}
    for s in ("L", "R"):
        for dct, nm in ((tg, "IK"), (rt, "FR"), (pl, "POLE")):
            e = bpy.data.objects.new(f"{arm.name}_{nm}_{s}", None); sc.collection.objects.link(e); dct[s] = e
        c = P["lowerleg02." + s].constraints.new("IK"); c.target = tg[s]; c.chain_count = 4; c.use_stretch = False; c.use_tail = True; c.pole_target = pl[s]
        cr = P["foot." + s].constraints.new("COPY_ROTATION"); cr.target = rt[s]; cr.owner_space = "WORLD"; cr.target_space = "WORLD"
    RIG[arm] = dict(feet=feet, hip=hip.copy(), thigh=thigh, shin=shin, tg=tg, rt=rt, pl=pl)
def set_poles(arm, loc, yaw):
    R = RIG[arm]
    for s, sx in (("L", 1), ("R", -1)):
        R["pl"][s].location = Vector(loc) + Rz(yaw) @ Vector((sx * 0.14, -1.2, R["hip"].z * 0.5))
for arm in (LEO, MOM):
    R = RIG[arm]; arm.location = (0, 0, -R["thigh"] * 0.8); set_poles(arm, (0, 0, 0), 0)
    for s, sx in (("L", 1), ("R", -1)):
        fx, fy, fz, frest = R["feet"][s]; R["tg"][s].location = (sx * fx, fy, fz); R["rt"][s].rotation_euler = frest.to_euler()
    for s in ("L", "R"):
        c = arm.pose.bones["lowerleg02." + s].constraints[0]; best = None
        for a in range(-180, 180, 10):
            c.pole_angle = math.radians(a); upd()
            k = arm.matrix_world @ arm.pose.bones["lowerleg01." + s].head; h = arm.matrix_world @ arm.pose.bones["upperleg01." + s].head
            score = k.y + 2 * abs(k.x - h.x)
            if best is None or score < best[0]: best = (score, a)
        c.pole_angle = math.radians(best[1])
    arm.location = (0, 0, 0)
KS = RIG[LEO]["hip"].z / 0.92
def feet_to(arm, targets, yaw, loc):
    """targets {'L': (world ankle pos, pitch_deg), 'R': ...}"""
    R = RIG[arm]
    for s in ("L", "R"):
        p, pitch = targets[s]; fx, fy, fz, frest = R["feet"][s]
        R["tg"][s].location = p
        R["rt"][s].rotation_euler = (Rz(yaw) @ Matrix.Rotation(math.radians(pitch), 3, X) @ frest).to_euler()
    set_poles(arm, Vector((loc.x, loc.y, 0)), yaw)
def stand(arm, loc, yaw, z=-0.012):
    loc = Vector((loc[0], loc[1], 0)); R = RIG[arm]; arm.location = (loc.x, loc.y, z); arm.rotation_euler = (0, 0, math.radians(yaw))
    tg = {}
    for s, sx in (("L", 1), ("R", -1)):
        fx, fy, fz, frest = R["feet"][s]; tg[s] = (Vector(loc) + Rz(yaw) @ Vector((sx * fx, fy, 0)) + Vector((0, 0, fz)), 0)
    feet_to(arm, tg, yaw, loc)
def gait(arm, pos, yaw, phase, half, duty, lift, bob):
    pos = Vector((pos[0], pos[1], 0)); R = RIG[arm]; tg = {}
    for s, sx in (("L", 1), ("R", -1)):
        ph = (phase + (0.0 if s == "L" else 0.5)) % 1.0; fx, fy, fz, frest = R["feet"][s]
        if ph < duty: k = ph / duty; xo = half - 2 * half * k; lz = 0.0; pitch = -12 * (1 - k) * 0 + 18 * (k - 0.5) * 0
        else: k = (ph - duty) / (1 - duty); xo = -half + 2 * half * smooth(k); lz = lift * math.sin(math.pi * k); pitch = 25 * math.sin(math.pi * k) * (1 - k)
        p = Vector(pos) + Rz(yaw) @ Vector((sx * fx, fy - xo, 0)); tg[s] = (Vector((p.x, p.y, fz + lz)), -pitch)
    arm.location = (pos.x, pos.y, -0.012 - bob * abs(math.sin(2 * math.pi * phase))); arm.rotation_euler = (0, 0, math.radians(yaw))
    feet_to(arm, tg, yaw, pos)
def sit(arm, hip_w, yaw, ankle_fwd, ankle_z, spread=0.07, pitch=-10):
    """hips at world hip_w; ankles `ankle_fwd` metres in front (along facing) at height ankle_z"""
    R = RIG[arm]; hr = R["hip"]; off = Rz(yaw) @ Vector((hr.x, hr.y, 0))
    arm.location = (hip_w.x - off.x, hip_w.y - off.y, hip_w.z - hr.z); arm.rotation_euler = (0, 0, math.radians(yaw))
    tg = {}
    for s, sx in (("L", 1), ("R", -1)):
        p = Vector((hip_w.x, hip_w.y, 0)) + Rz(yaw) @ Vector((sx * spread, -ankle_fwd, 0)); tg[s] = (Vector((p.x, p.y, ankle_z)), pitch)
    feet_to(arm, tg, yaw, Vector((arm.location.x, arm.location.y, 0)))

# ------------------------------------------------------------------ arms/body helpers (from the pack)
POSE = [f"{b}.{s}" for b in ("shoulder01", "upperarm01", "upperarm02", "lowerarm01", "lowerarm02", "wrist") for s in ("L", "R")] + \
       ["spine05", "spine04", "spine03", "spine01", "neck01", "neck02", "head", "jaw"] + \
       [f"finger{f_}-{j}.{s}" for f_ in "12345" for j in (1, 2, 3) for s in ("L", "R")] + [f"metacarpal{m}.{s}" for m in "1234" for s in ("L", "R")]
def reset_pose(arm):
    for n in POSE:
        pb = arm.pose.bones.get(n)
        if pb: pb.matrix_basis.identity()
def wp(arm, v): return arm.matrix_world @ v
def reach(arm, sd, Wt, pole):
    P = arm.pose.bones; u1, u2, l1, l2 = (P[f"{b}.{sd}"] for b in ("upperarm01", "upperarm02", "lowerarm01", "lowerarm02"))
    upd(); a = u1.length + u2.length; b = l1.length + l2.length
    S = wp(arm, u1.head); u = Wt - S; d = min(u.length, a + b - 0.003); dn = u.normalized()
    x = (a * a - b * b + d * d) / (2 * d); h = math.sqrt(max(0.0, a * a - x * x))
    pl = (pole - dn * pole.dot(dn)).normalized(); E = S + dn * x + pl * h
    D.aim(arm, u1, E - S); D.aim(arm, u2, E - S); upd(); D.aim(arm, l1, Wt - wp(arm, l1.head))
    for _ in range(3):
        for bone, chain in ((u1, (u1, u2)), (l1, (l1,))):
            upd(); o = wp(arm, bone.head); wr = wp(arm, l2.tail); q = (wr - o).rotation_difference(Wt - o)
            for bb in chain:
                upd(); M = arm.matrix_world @ bb.matrix
                bb.matrix = arm.matrix_world.inverted() @ Matrix.Translation(o) @ q.to_matrix().to_4x4() @ Matrix.Translation(-o) @ M
    upd()
    return (wp(arm, l2.tail) - Wt).length
def frame_of(arm):
    yaw = arm.rotation_euler.z; return Vector((math.sin(yaw), -math.cos(yaw), 0)), Vector((math.cos(yaw), math.sin(yaw), 0))
def chest(arm): upd(); return wp(arm, arm.pose.bones["spine01"].head)
def lean(arm, deg):
    fwd, left = frame_of(arm)
    D.rot_world(arm, arm.pose.bones["spine03"], left, deg * 0.6); D.rot_world(arm, arm.pose.bones["spine05"], left, deg * 0.4)
def head_turn(arm, yaw_deg, pitch_deg=0.0):
    fwd, left = frame_of(arm)
    if yaw_deg: D.rot_world(arm, arm.pose.bones["neck01"], Z, yaw_deg * 0.5); D.rot_world(arm, arm.pose.bones["head"], Z, yaw_deg * 0.5)
    if pitch_deg: D.rot_world(arm, arm.pose.bones["head"], left, pitch_deg)
def eye_mid(arm):
    upd(); P = arm.pose.bones; return (wp(arm, P["eye.L"].head) + wp(arm, P["eye.R"].head)) / 2
def head_pos(arm): upd(); return wp(arm, arm.pose.bones["head"].head)
def curl(arm, sd, amounts):
    """amounts: per finger 1..5 -> (a1,a2,a3) degrees (curl around the hand's own X axis, as in doc_pose.relaxed_hands)"""
    for f, angs in amounts.items():
        for j, a in zip((1, 2, 3), angs):
            pb = arm.pose.bones.get(f"finger{f}-{j}.{sd}")
            if pb: pb.rotation_mode = "XYZ"; pb.rotation_euler = (math.radians(a), 0, 0)
OPEN = {"1": (0, 4, 2), "2": (4, 6, 4), "3": (4, 7, 4), "4": (5, 8, 5), "5": (6, 9, 6)}
GRIP = {"1": (-6, 22, 18), "2": (62, 84, 48), "3": (66, 88, 50), "4": (68, 88, 52), "5": (66, 84, 50)}
GRIP_P = dict(off=Vector((0.0731, 0.0474, 0.0206)), rx=-80.1, ry=8.1, rz=-23.7, cs=0.85, pole=Vector((0.3, 0.6, 0.5)))
COVER = {"1": (5, 8, 5), "2": (10, 12, 8), "3": (12, 14, 8), "4": (14, 16, 10), "5": (16, 18, 10)}

# ------------------------------------------------------------------ camera
def set_cam(loc, tgt, lens, focus=None, fstop=2.8, roll=0.0):
    cam.location = loc; q = (Vector(tgt) - Vector(loc)).to_track_quat("-Z", "Y"); e = q.to_euler()
    if roll: e = (q @ Quaternion((0, 0, -1), math.radians(roll))).to_euler()
    cam.rotation_euler = e; cd.lens = lens; cd.sensor_fit = "AUTO"
    cd.dof.use_dof = True; cd.dof.focus_distance = max(0.05, (Vector(focus if focus is not None else tgt) - Vector(loc)).length); cd.dof.aperture_fstop = fstop

# ------------------------------------------------------------------ timeline landmarks (from timing.json)
T_EARS = line_t("Leo covers his ears."); T_RUN = line_t("He runs into the hallway.")
T_BUT = line_t("But his head is not."); T_THINK = line_t("It thinks:"); T_HANDLE = line_t("The handle slowly turns.")
T_WHISPER = line_t("He whispers:"); T_WHO = line_t("Who's there?"); T_WHO_E = line_t("Who's there?", "end"); T_RIGHT = line_t("Right outside his door.")
T_SMILE = line_t("And the voice smiles:"); T_FINALLY = line_t("Finally.")
T_SILENT = line_t("The apartment is silent.")
BED_HIP = Vector((-1.1, 1.50, 0.42 + 0.085)); DOOR_STAND = Vector((1.22, -1.60, 0))
SIT_EDGE = Vector((-0.62, 0.95, 0.42 + 0.085))

# ------------------------------------------------------------------ the director: one function = one frame
def state(f):
    t = (f - 1) / FPS; shot, u, ts = shot_at(t)
    reset_pose(LEO); reset_pose(MOM)
    for o in MOM_OBJS: o.hide_render = True
    for o in LEO_OBJS: o.hide_render = False
    for o in LEO_OBJS + MOM_OBJS:
        if o.name.endswith(("TearL", "TearR", "LidL", "LidR")): o.hide_render = True
    blk.hide_render = True
    breathe = math.sin(2 * math.pi * t / 3.2); face = ("neutral", None, 0.0); talk = 0.0; blink = None
    door_ang = 0.0; lever = 0.0; lights = 1.0
    # --- default lights: corridor lamps with horror flicker windows
    flick = 1.0
    if shot in (7, 8): flick = 0.55 + 0.45 * (1 if math.sin(t * 17) + math.sin(t * 29.3) > -0.9 else 0.08)
    if shot == 9: flick = 1.0 if math.sin(t * 40) > -0.1 else 0.05
    for L in PANELS: L.data.energy = 55 * flick
    moon.data.energy = 900 * (0.0 if shot == 14 and ts > 0.2 else 1.0)
    fillA.data.energy = 55
    LEO.location = (0, 0, 0); LEO.rotation_euler = (0, 0, 0)
    campos = None
    # ================= SHOT 1: close-up, lying in bed, eyes snap open
    if shot == 1:
        LEO.rotation_euler = (math.radians(-90), 0, 0)     # lying on his back, head toward the headboard (+Y)
        LEO.location = (-1.1, 0.5, 0.40 + 0.115)
        for s in ("L", "R"):
            for n_ in ("L", "R"): pass
        D.relaxed_hands(LEO)
        for tg_ in RIG[LEO]["tg"].values(): pass
        # legs: straight (IK targets at the rest feet, rotated with the rig)
        R = RIG[LEO]; tg = {}
        for s, sx in (("L", 1), ("R", -1)):
            fx, fy, fz, fr = R["feet"][s]; p = LEO.matrix_world @ Vector((sx * fx, fy, fz)); tg[s] = (p, 0)
        for s in ("L", "R"): R["tg"][s].location = tg[s][0]
        head_turn(LEO, 8 * math.sin(t * 0.6), 0)
        close = smooth((ts - 0.9) * 6)                                         # eyes closed until ~0.9 s, then snap open
        blink = 1.0 - close; face = ("neutral", "uneasy", smooth((ts - 1.2) * 1.2))
        hp = eye_mid(LEO)
        set_cam(hp + Vector((0.06, -0.8 + 0.12 * u, 0.5)), hp + Vector((0, 0.0, -0.02)), 50, hp, 2.2)
        campos = True
    # ================= SHOT 2: wide, sitting up in bed, hand to head
    elif shot == 2:
        sit(LEO, BED_HIP, 180.0, 0.68, 0.50, pitch=-5)
        k = smooth((t - (T_BUT - 0.4)) * 2.4)
        lean(LEO, -4 + 3 * breathe); D.relaxed_hands(LEO); D.pose_arms(LEO, yaw_deg=180.0, elbow=14)
        fwd, left = frame_of(LEO); hd = eye_mid(LEO)
        if k > 0:
            # right hand to the temple/forehead: palm on the head, fingers open
            tgt = hd + left * (-0.09) + fwd * (-0.015) + Vector((0, 0, 0.035))
            cur = wp(LEO, LEO.pose.bones["lowerarm02.R"].tail); Wt = cur.lerp(tgt - fwd * 0.0, k)
            reach(LEO, "R", Wt, -fwd * 0.3 - left * 0.6 + Vector((0, 0, -0.6))); curl(LEO, "R", OPEN)
        face = ("neutral", "uneasy", smooth((t - (T_SILENT - 0.3)) * 1.1)); face = (face[0], face[1], face[2]) if k <= 0 else ("uneasy", "pain", k)
        hp = hd
        set_cam(Vector((0.9 - 0.25 * u, -1.85, 1.5)), Vector((-1.0, 1.1, 0.78)), 24, hp, 3.5)
        campos = True
    # ================= SHOT 3-5: the neighbours (wall / ceiling / floor), Leo's room reacting
    elif shot == 3:
        sit(LEO, BED_HIP, 180.0, 0.68, 0.50, pitch=-5)
        D.relaxed_hands(LEO); D.pose_arms(LEO, yaw_deg=180.0, elbow=14); head_turn(LEO, -30, 0); face = ("uneasy",)
        wallp = Vector((-1.95, -0.2 - 0.9 * u, 1.25))
        set_cam(Vector((-1.2, 0.6 - 0.9 * u, 1.35)), wallp, 38, wallp, 2.2)
        fillA.data.energy = 25; moon.data.energy = 500
        campos = True
    elif shot == 4:
        sit(LEO, BED_HIP, 180.0, 0.68, 0.50, pitch=-5)
        D.relaxed_hands(LEO); D.pose_arms(LEO, yaw_deg=180.0, elbow=14); head_turn(LEO, 0, -25); face = ("uneasy",)
        pend.rotation_euler = (0.05 * math.sin(t * 1.3), 0.04 * math.cos(t * 1.1), 0)
        set_cam(Vector((-0.2 + 0.15 * u, -0.6, 1.2)), Vector((0.0, 0.25, 2.2)), 28, Vector((0, 0.2, 2.0)), 2.0)
        campos = True
    elif shot == 5:
        stand(LEO, Vector((-0.1, -1.0)), 180.0)
        D.relaxed_hands(LEO); D.pose_arms(LEO, yaw_deg=180.0, elbow=14); head_turn(LEO, 0, 18); face = ("uneasy",)
        set_cam(Vector((1.3 - 0.35 * u, -0.1, 0.07)), Vector((1.0, -1.98, 0.02)), 32, Vector((1.0, -1.98, 0.02)), 2.0)
        slitlight.data.energy = 40 * (0.6 + 0.4 * math.sin(t * 7.0)); campos = True
    # ================= SHOT 6: on the bed edge, hands over ears
    elif shot == 6:
        sit(LEO, SIT_EDGE, 90.0, 0.30, 0.055, pitch=0)
        lean(LEO, 6); D.relaxed_hands(LEO); D.pose_arms(LEO, yaw_deg=90.0)
        sh = 3.0 * math.sin(t * 9); head_turn(LEO, sh, 4)
        fwd, left = frame_of(LEO); hd = eye_mid(LEO); upd()
        for sd, sx in (("L", 1), ("R", -1)):
            Wt = hd + left * (sx * 0.095) + fwd * (-0.075) + Vector((0, 0, -0.065))
            reach(LEO, sd, Wt, -fwd * 0.2 + left * sx * 0.9 + Vector((0, 0, -0.5)))
            D.rot_world(LEO, LEO.pose.bones[f"wrist.{sd}"], fwd, sx * -35)
            curl(LEO, sd, COVER)
        face = ("uneasy", "pain", smooth(u * 2)); talk = 0
        hp = eye_mid(LEO)
        set_cam(hp + Vector((1.15 - 0.3 * u, -0.45, -0.1)), hp + Vector((0, 0, -0.04)), 45, hp, 2.0)
        campos = True
    # ================= SHOT 7: runs through the door into the corridor (camera behind)
    elif shot == 7:
        door_ang = -92.0
        RUN_T, DUTY, HALF = 0.56, 0.38, 0.30 * KS; V = 2 * HALF / (DUTY * RUN_T)
        pos = Vector((1.0, -1.35 - V * ts, 0)); phase = (ts / RUN_T) % 1.0
        gait(LEO, pos, 0.0, phase, HALF, DUTY, 0.17, 0.05)
        D.relaxed_hands(LEO); sw = 48 * math.sin(2 * math.pi * phase)
        D.pose_arms(LEO, yaw_deg=0.0, swing_L=sw, swing_R=-sw, elbow=70, shoulder_drop=6); lean(LEO, 14)
        face = ("panic",); head_turn(LEO, 6 * math.sin(2 * math.pi * phase), 0)
        hp = head_pos(LEO)
        set_cam(Vector((1.0, hp.y + 1.9 - 0.2 * u, 1.45)), hp + Vector((0, 0, -0.05)), 30, hp, 2.8)
        campos = True
    # ================= SHOT 8: corridor, stumbling past the doors, hands over ears
    elif shot == 8:
        door_ang = -92.0
        WALK_T, DUTY, HALF = 1.15, 0.62, 0.17 * KS; V = 2 * HALF / (DUTY * WALK_T)
        y0 = -5.2; pos = Vector((1.0 + 0.12 * math.sin(ts * 1.4), y0 - V * ts, 0)); phase = (ts / WALK_T) % 1.0
        gait(LEO, pos, 0.0, phase, HALF, DUTY, 0.07, 0.02)
        D.relaxed_hands(LEO); D.pose_arms(LEO, yaw_deg=0.0, shoulder_drop=8); lean(LEO, 5)
        head_turn(LEO, 25 * math.sin(ts * 2.1), 0)
        fwd, left = frame_of(LEO); hd = eye_mid(LEO)
        for sd, sx in (("L", 1), ("R", -1)):
            Wt = hd + left * (sx * 0.095) + fwd * (-0.075) + Vector((0, 0, -0.065))
            reach(LEO, sd, Wt, -fwd * 0.2 + left * sx * 0.9 + Vector((0, 0, -0.5)))
            D.rot_world(LEO, LEO.pose.bones[f"wrist.{sd}"], fwd, sx * -35); curl(LEO, sd, COVER)
        face = ("panic", "pain", 0.5 + 0.5 * math.sin(ts * 2.5)); hp = head_pos(LEO)
        set_cam(Vector((1.0 - 0.25 * u, hp.y + 2.3 - 1.0 * smooth(u), 1.25)), hp + Vector((0, -0.6, 0.0)), 28, hp, 2.8, roll=3 * math.sin(ts))
        campos = True
    # ================= SHOT 9: face close-up, voices overlapping, lights strobing
    elif shot == 9:
        door_ang = -92.0
        stand(LEO, Vector((1.0, -10.4)), 90.0 - 8)
        D.relaxed_hands(LEO); D.pose_arms(LEO, yaw_deg=82.0, shoulder_drop=8); lean(LEO, 4)
        head_turn(LEO, 10 * math.sin(ts * 5.0), -4)
        fwd, left = frame_of(LEO); hd = eye_mid(LEO)
        for sd, sx in (("L", 1), ("R", -1)):
            Wt = hd + left * (sx * 0.095) + fwd * (-0.075) + Vector((0, 0, -0.065))
            reach(LEO, sd, Wt, -fwd * 0.2 + left * sx * 0.9 + Vector((0, 0, -0.5)))
            D.rot_world(LEO, LEO.pose.bones[f"wrist.{sd}"], fwd, sx * -35); curl(LEO, sd, COVER)
        face = ("pain", "panic", 0.5 + 0.5 * math.sin(ts * 6)); hp = eye_mid(LEO)
        set_cam(hp + fwd * (0.95 - 0.4 * smooth(u)) + left * 0.05 + Vector((0, 0, -0.02)), hp + Vector((0, 0, -0.03)), 45, hp, 2.0)
        campos = True
    # ================= SHOT 10: silence, black
    elif shot == 10:
        blk.hide_render = False; set_cam(Vector((0, 0, 3)), Vector((0, 0, 0)), 50); blk.location = (0, 0, 2.5); blk.scale = (1, 1, 1)
        stand(LEO, Vector((5, 5)), 0.0); campos = True
    # ================= SHOT 11: back inside, facing the door, breathing out
    elif shot == 11:
        stand(LEO, Vector((1.22, -0.78 + 0.82 * smooth(ts / 4.1))), 0.0)
        D.relaxed_hands(LEO); lean(LEO, 1.5 * breathe); D.pose_arms(LEO, yaw_deg=0.0, elbow=14 + 3 * breathe, shoulder_drop=8 + 4 * smooth(ts * 0.6))
        head_turn(LEO, 0, -3 + 2 * breathe); face = ("pain", "relieved", smooth(ts * 0.8))
        hd = eye_mid(LEO)
        set_cam(Vector((hd.x + 0.12, hd.y - 0.95 + 0.12 * u, hd.z - 0.02)), hd + Vector((0, 0, -0.02)), 45, hd, 2.0)
        campos = True
    # ================= SHOT 12/13/14: the door handle
    elif shot in (12, 13, 14):
        stand(LEO, DOOR_STAND, 0.0)
        D.relaxed_hands(LEO); lean(LEO, 2 * breathe * 0.5 - 1); D.pose_arms(LEO, yaw_deg=0.0, elbow=14, shoulder_drop=8)
        fwd, left = frame_of(LEO); hd = eye_mid(LEO)
        grab = smooth((t - (T_RIGHT - 0.7)) * 1.6)                               # hand goes to the lever
        lever_world = HP + Vector((-LEVER_L * 0.5, 0.036, 0))                     # centre of the lever bar (inside face of the door)
        turn_k = smooth((t - T_HANDLE) * 2.2) * (1.0 if shot != 14 else 1.0)
        lever = -34.0 * turn_k if shot >= 13 else 0.0
        lp = HP + Vector((-LEVER_L * 0.5 * math.cos(math.radians(lever)), 0.036, LEVER_L * 0.5 * math.sin(math.radians(lever))))
        palm_t = lp + Vector((0.0, 0.058, 0.0)) * 0 + Vector((0, 0.045, 0.012))
        if shot == 12 and grab <= 0: grab = 0.0
        if grab > 0 or shot >= 13:
            cur = wp(LEO, LEO.pose.bones["lowerarm02.L"].tail)
            amt = max(grab, 1.0 if shot >= 13 else 0)
            Wt = cur.lerp(lp + GRIP_P["off"], amt)
            reach(LEO, "L", Wt, GRIP_P["pole"])
            wb_ = LEO.pose.bones["wrist.L"]
            D.rot_world(LEO, wb_, X, GRIP_P["rx"] * amt); D.rot_world(LEO, wb_, Y, GRIP_P["ry"] * amt); D.rot_world(LEO, wb_, Z, GRIP_P["rz"] * amt)
            curl(LEO, "L", {f_: tuple(lerp(OPEN[f_][j], GRIP[f_][j] * GRIP_P["cs"], amt) for j in range(3)) for f_ in OPEN})
        face = ("relieved", "shock", smooth((t - T_THINK) * 1.4)) if shot == 12 else ("shock", "uneasy", 0.5)
        if shot == 13:
            face = ("shock", "uneasy", 0.5)
            if T_WHO <= t <= T_WHO_E + 0.15: talk = min(1.0, LOUD[f - 1] * 1.0)
        door_ang = 0.0
        if shot == 14:
            k = smooth((t - (T_SMILE - 1.9)) / 2.8); door_ang = -100.0 * k; face = ("uneasy", "shock", 0.6)
            for o in MOM_OBJS: o.hide_render = False
            stand(MOM, Vector((1.0, -3.55)), 0.0 + 180.0, -0.012); upd(); D.relaxed_hands(MOM); D.pose_arms(MOM, yaw_deg=180.0, elbow=14)
            set_face(MOMB, t, "neutral", "smile", smooth((t - T_SMILE) * 1.0))
            for o in MOM_OBJS:
                if o.name.endswith(("TearL", "TearR", "LidL", "LidR")): o.hide_render = True
            corr = bpy.data.objects.get("SmileSpot")
            for L in PANELS: L.data.energy = 0.0
            moon.data.energy = 120
            fillA.data.energy = 6
            slitlight.data.energy = 8
        # cameras
        if shot == 12:
            cam_t = lever_world
            set_cam(lever_world + Vector((0.38 - 0.12 * u, 0.5 - 0.14 * u, 0.06)), lever_world + Vector((0, 0, 0.01)), 50, lever_world, 5.0)
        elif shot == 13:
            set_cam(lever_world + Vector((0.45 - 0.1 * u, 0.62 - 0.06 * u, 0.1)), lever_world + Vector((0.05 - 0.04 * u, 0.03, 0.02)), 55, lever_world, 5.0)
        else:
            cam.location = Vector((1.38, -1.25 + 0.05 * u, 1.0)); cam.rotation_euler = (Vector((1.0, -3.6, 1.2)) - cam.location).to_track_quat("-Z", "Y").to_euler()
            cd.lens = 35 + 15 * u; cd.dof.use_dof = True; cd.dof.focus_distance = 2.6; cd.dof.aperture_fstop = 2.0
        campos = True
    # ---- common: face, door, lever, dust
    if shot not in (14,) or True:
        if shot != 14: set_face(LEOB, t, face[0], face[1] if len(face) > 1 else None, face[2] if len(face) > 2 else 0.0, talk, blink)
        else: set_face(LEOB, t, face[0], face[1], face[2], 0.0, blink)
    if shot == 14: pass
    hinge.rotation_euler = (0, 0, math.radians(door_ang)); lever_pivot.rotation_euler = (0, math.radians(lever), 0)
    for s_, ph_, sp in DUST:
        s_.location = (s_.location.x + 0.0, s_.location.y, 2.0 + 0.35 * (0.5 + 0.5 * math.sin(t * sp * 3 + ph_)))
        s_.hide_render = shot != 4
    sc.frame_set(f); upd()

def render_frame(f, path):
    if f and (f - 1) / FPS >= SHOT_START[10] and shot_at((f - 1) / FPS)[0] == 10:
        pass
    state(f); r.filepath = path; bpy.ops.render.render(write_still=True)

# ------------------------------------------------------------------ run
if FRAMES == "none": sel = []
elif FRAMES == "sheet":
    sel = []
    for k in sorted(SH): sel.append(int(((SHOT_START[k] if k != 1 else 0.0) + (SH[k][1] - SHOT_START[k]) * (0.55 if k not in (1,) else 0.8)) * FPS) + 1)
elif FRAMES == "all": sel = list(range(1, N + 1))
else:
    sel = []
    for part in FRAMES.split(","):
        if "-" in part: a_, b_ = map(int, part.split("-")); sel += range(a_, b_ + 1)
        elif part: sel.append(int(part))
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "leo_scene.blend"))
import time
for f in sel:
    p = os.path.join(OUT, f"f_{f:04d}.png")
    if os.path.exists(p): continue
    t0 = time.time(); render_frame(f, p); print(f"FRAME {f} shot {shot_at((f - 1) / FPS)[0]} {time.time() - t0:.1f}s", flush=True)
