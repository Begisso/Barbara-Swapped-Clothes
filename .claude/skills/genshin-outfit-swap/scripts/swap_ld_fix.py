"""Make each character collection of the swap file self-contained for Append: link the shared Light Direction
empty into every collection that holds a rig. usage: blender52 -b <swap.blend> --python swap_ld_fix.py"""
import bpy
ld = bpy.data.objects.get('Light Direction')
done = []
for c in bpy.data.collections:
    if ld and any(o.type == 'ARMATURE' for o in c.objects) and ld.name not in c.objects:
        c.objects.link(ld)
        done.append(c.name)
bpy.ops.wm.save_mainfile(compress=True)
print("LD_LINKED", done, flush=True)
