"""Render a staged character with every material replaced by emission of its UV0 diffuse texture (raw mapping check).
usage: blender -b <stage.blend> --python render_flat.py -- <out.png>"""
import bpy, sys, math
from mathutils import Vector, Euler
OUT = sys.argv[sys.argv.index('--') + 1]
for m in bpy.data.materials:
    if not m.node_tree:
        continue
    img = None
    for n in m.node_tree.nodes:
        if n.type == 'TEX_IMAGE' and n.image and 'Diffuse' in n.image.name and n.name.endswith('UV0'):
            img = n.image
    if img is None:
        continue
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    t = nt.nodes.new('ShaderNodeTexImage'); t.image = img
    uv = nt.nodes.new('ShaderNodeUVMap'); uv.uv_map = 'UV0'
    e = nt.nodes.new('ShaderNodeEmission')
    o = nt.nodes.new('ShaderNodeOutputMaterial')
    nt.links.new(uv.outputs[0], t.inputs[0]); nt.links.new(t.outputs[0], e.inputs[0]); nt.links.new(e.outputs[0], o.inputs[0])
for o in bpy.data.objects:
    if o.type == 'MESH':
        for md in o.modifiers:
            if md.type == 'NODES' and 'Outline' in md.name:
                md.show_render = False
sc = bpy.context.scene
sc.render.resolution_x, sc.render.resolution_y = 600, 900
sc.view_settings.view_transform = 'Standard'
cd = bpy.data.cameras.new('c'); cd.type = 'ORTHO'; cd.ortho_scale = 1.9
cam = bpy.data.objects.new('c', cd); sc.collection.objects.link(cam); sc.camera = cam
cam.location = Vector((0, -3, 0.85)); cam.rotation_euler = Euler((math.radians(90), 0, 0))
sc.render.filepath = OUT
bpy.ops.render.render(write_still=True)
