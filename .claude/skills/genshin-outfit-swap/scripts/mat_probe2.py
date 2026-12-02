"""All image users (materials + node groups) in a staged file."""
import bpy
for m in bpy.data.materials:
    if m.node_tree and m.users:
        imgs = [(n.name, n.image.name if n.image else None) for n in m.node_tree.nodes if n.type == 'TEX_IMAGE']
        grps = [n.node_tree.name for n in m.node_tree.nodes if n.type == 'GROUP' and n.node_tree]
        print('MAT', m.name, imgs, 'groups', grps[:6], flush=True)
for g in bpy.data.node_groups:
    imgs = [(n.name, n.image.name if n.image else None) for n in g.nodes if n.type == 'TEX_IMAGE']
    if imgs:
        print('GRP', g.name, imgs, flush=True)
print('IMAGES', sorted(i.name for i in bpy.data.images), flush=True)
