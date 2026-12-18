import bpy
from mathutils import Vector
bpy.ops.wm.open_mainfile(filepath="leo-short/assets/family_ready.blend")
K=bpy.data.objects["Kid_rig"]; B=bpy.data.objects["Kid_body"]
print("rig loc", tuple(K.location), "rot", tuple(K.rotation_euler), "scale", tuple(K.scale))
ws=[B.matrix_world@Vector(c) for c in B.bound_box]
print("body z", min(w.z for w in ws), max(w.z for w in ws), "x", min(w.x for w in ws), max(w.x for w in ws), "y", min(w.y for w in ws), max(w.y for w in ws))
P=K.pose.bones
for n in ["head","eye.L","spine05","spine01","upperarm01.R","lowerarm02.R","wrist.R","finger2-1.R","finger2-3.R","finger1-1.R","foot.L","upperleg01.L","lowerarm01.R"]:
    b=P[n]; print(n, tuple(round(v,3) for v in (K.matrix_world@b.head)), tuple(round(v,3) for v in (K.matrix_world@b.tail)))
print("fingers L-R:", [b.name for b in P if b.name.startswith("finger") and b.name.endswith(".R")][:20])
print("Kid parts:", [o.name for o in bpy.data.objects if o.parent==K])
print("Lights", [(o.name,o.data.type,o.data.energy) for o in bpy.data.objects if o.type=="LIGHT"])
w=bpy.context.scene.world; print("world", w.name if w else None)
