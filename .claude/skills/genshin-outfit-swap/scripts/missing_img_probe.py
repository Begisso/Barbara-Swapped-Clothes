import bpy, os
miss = [im for im in bpy.data.images if im.source == 'FILE' and not im.packed_file
        and not os.path.exists(bpy.path.abspath(im.filepath))]
print('MISSING', len(miss), [(im.name, im.filepath, im.users) for im in miss][:20], flush=True)
for im in miss:
    for m in bpy.data.materials:
        if m.node_tree:
            for n in m.node_tree.nodes:
                if n.type == 'TEX_IMAGE' and n.image == im:
                    links = [(l.to_node.name, l.to_socket.name) for o in n.outputs for l in o.links]
                    print('  used', im.name, 'mat', m.name, 'node', n.name, 'links', links, flush=True)
    for g in bpy.data.node_groups:
        for n in g.nodes:
            if n.type == 'TEX_IMAGE' and n.image == im:
                links = [(l.to_node.name, l.to_socket.name) for o in n.outputs for l in o.links]
                print('  used', im.name, 'group', g.name, 'node', n.name, 'links', links, flush=True)
