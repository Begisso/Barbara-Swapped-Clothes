import bpy, sys

def p(*a):
    print(*a, flush=True)

sc = bpy.context.scene
p("=== FILE", bpy.data.filepath)
p("Scenes:", [s.name for s in bpy.data.scenes])
p("Scene", sc.name, "frames", sc.frame_start, sc.frame_end, "fps", sc.render.fps, sc.render.fps_base,
  "res", sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage, "engine", sc.render.engine)
p("Active camera:", sc.camera.name if sc.camera else None)
p("Rigid body world:", bool(sc.rigidbody_world))
p("Collections:", [(c.name, [o.name for o in c.objects]) for c in bpy.data.collections])
p()
for o in bpy.data.objects:
    p("OBJ", repr(o.name), o.type, "parent=", o.parent.name if o.parent else None,
      "ptype=", o.parent_type, "pbone=", o.parent_bone,
      "loc=", tuple(round(v, 3) for v in o.location), "rot=", tuple(round(v, 3) for v in o.rotation_euler),
      "scale=", tuple(round(v, 3) for v in o.scale), "dims=", tuple(round(v, 3) for v in o.dimensions),
      "hide_render=", o.hide_render, "hide_vp=", o.hide_viewport)
    if o.animation_data:
        ad = o.animation_data
        p("   anim action:", ad.action.name if ad.action else None, "nla tracks:", [t.name for t in ad.nla_tracks])
    for m in o.modifiers:
        extra = ""
        if m.type == 'ARMATURE':
            extra = f"object={m.object.name if m.object else None}"
        p("   MOD", m.name, m.type, extra)
    for c in o.constraints:
        p("   CON", c.name, c.type)
    if o.type == 'MESH':
        me = o.data
        p("   verts", len(me.vertices), "polys", len(me.polygons), "vgroups", len(o.vertex_groups),
          "mats", [ms.material.name if ms.material else None for ms in o.material_slots])
        if me.shape_keys:
            kb = me.shape_keys.key_blocks
            p("   SHAPEKEYS (%d):" % len(kb), [k.name for k in kb])
            if me.shape_keys.animation_data:
                p("   shapekey anim:", me.shape_keys.animation_data.action)
        if len(o.vertex_groups) < 400:
            p("   VGROUPS:", [g.name for g in o.vertex_groups])
    if o.type == 'CAMERA':
        cam = o.data
        p("   CAM lens", cam.lens, "sensor", cam.sensor_width, cam.sensor_fit, "type", cam.type, "clip", cam.clip_start, cam.clip_end)
    if o.type == 'ARMATURE':
        arm = o.data
        p("   BONES (%d)" % len(arm.bones))
        for b in arm.bones:
            pb = o.pose.bones[b.name]
            cons = [(c.type, c.name) for c in pb.constraints]
            p("     B", repr(b.name), "parent=", b.parent.name if b.parent else None,
              "head=", tuple(round(v, 3) for v in b.head_local), "tail=", tuple(round(v, 3) for v in b.tail_local),
              "rotmode=", pb.rotation_mode, "deform=", b.use_deform, "cons=", cons if cons else "")
        # custom props
        for k in o.keys():
            p("   prop", k)
p()
p("Actions:", [(a.name, tuple(a.frame_range)) for a in bpy.data.actions])
p("Materials:", [m.name for m in bpy.data.materials])
p("Images:", [(i.name, i.filepath) for i in bpy.data.images])
p("Texts:", [t.name for t in bpy.data.texts])
p("Node groups:", [n.name for n in bpy.data.node_groups])
p("Worlds:", [w.name for w in bpy.data.worlds])
p("Libraries:", [l.filepath for l in bpy.data.libraries])
p("Addons enabled:", [a.module for a in bpy.context.preferences.addons])
