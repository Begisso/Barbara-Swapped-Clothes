"""Run Festivity's HoYoverse Setup Wizard (user's installed copy) headless on ONE character folder and save it.
Must run in Blender 5.1 (the wizard sets geometry-node inputs via modifier[...] which 5.2 no longer allows).
usage: blender51 -b --factory-startup --python stage_wizard.py -- <char_dir> <out.blend> <scratch_cache.json>
"""
import sys, os, json, traceback
sys.dont_write_bytecode = True                    # don't drop .pyc files into the user's addon folder
import bpy

argv = sys.argv[sys.argv.index("--") + 1:]
CHAR_DIR, OUT, CACHE = argv[0], argv[1], argv[2]
ADDONS = os.path.join(os.environ["APPDATA"], r"Blender Foundation\Blender\5.0\scripts\addons")
SHADER_DIR = r"<ART>\Genshin Shader Festivities\Blender-miHoYo-Shaders-main"
SHADER = os.path.join(SHADER_DIR, "HoYoverse - Genshin Impact v3.4.blend")
OUTLINES = os.path.join(SHADER_DIR, "HoYoverse - Genshin Impact Outlines v3.blend")


def p(*a):
    print("[stage]", *a, flush=True)


sys.path.insert(0, ADDONS)
import setup_wizard
from setup_wizard import import_order
import_order.BLENDER_ADDON_CONFIG_FILEPATH = CACHE   # isolate the wizard cache from the user's Blender config
with open(CACHE, 'w') as f:
    json.dump({"character_model_folder_file_path": CHAR_DIR,
               "genshin_impact_shader_file_path": SHADER,
               "genshin_impact_outlines_file_path": OUTLINES}, f)
setup_wizard.register()
wm = bpy.context.window_manager

# fresh, empty scene (factory startup has cube/camera/light)
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o, do_unlink=True)

G = dict(game_type='GENSHIN_IMPACT', invoker_type='none', next_step_idx=0)
ORIG_MATS = set()
MATDATA = {}


def import_model():
    before = set(bpy.data.materials.keys())
    r = bpy.ops.genshin.import_model('EXEC_DEFAULT', file_directory=CHAR_DIR, **G)
    ORIG_MATS.update(set(bpy.data.materials.keys()) - before)
    return r


def find_material_jsons():
    """JSON dir = <char>/Material(s) or the parent's (skins share it). Pick the files whose stem is one of the
    imported FBX material names, so a skin never gets the default outfit's data (both live in the same folder)."""
    cands = []
    d = CHAR_DIR
    for _ in range(2):
        for sub in ('Materials', 'Material'):
            if os.path.isdir(os.path.join(d, sub)):
                cands.append(os.path.join(d, sub))
        d = os.path.dirname(d)
    for md in cands:
        files = [f for f in os.listdir(md) if f.lower().endswith('.json')]
        exact = [f for f in files if os.path.splitext(f)[0] in ORIG_MATS]
        if exact:
            return md, sorted(exact)
    return (cands[0] if cands else None), []


def import_material_data():
    md, files = find_material_jsons()
    MATDATA.update(dir=md, files=files, orig_mats=sorted(ORIG_MATS))
    if not files:
        return 'SKIPPED (no matching material json)'
    return bpy.ops.genshin.import_material_data('EXEC_DEFAULT', filepath=os.path.join(md, files[0]),
                                                files=[{'name': f} for f in files], **G)


steps = [
    ('import_model', import_model),
    ('delete_empties', lambda: bpy.ops.genshin.delete_empties('EXEC_DEFAULT', **G)),
    ('import_materials', lambda: bpy.ops.genshin.import_materials('EXEC_DEFAULT', filepath=SHADER, file_directory=SHADER_DIR, **G)),
    ('replace_default_materials', lambda: bpy.ops.genshin.replace_default_materials('EXEC_DEFAULT', **G)),
    ('import_textures', lambda: bpy.ops.genshin.import_textures('EXEC_DEFAULT', file_directory=CHAR_DIR, **G)),
    ('import_outlines', lambda: bpy.ops.genshin.import_outlines('EXEC_DEFAULT', filepath=OUTLINES, file_directory=SHADER_DIR, **G)),
    ('setup_geometry_nodes', lambda: bpy.ops.genshin.setup_geometry_nodes('EXEC_DEFAULT', **G)),
    ('import_outline_lightmaps', lambda: bpy.ops.genshin.import_outline_lightmaps('EXEC_DEFAULT', file_directory=CHAR_DIR, **G)),
    ('import_material_data', import_material_data),
    # remaining steps in the order of the wizard's UI flow (GENSHIN_OT_setup_wizard_ui); rig/compositing skipped
    ('fix_transformations', lambda: bpy.ops.genshin.fix_transformations('EXEC_DEFAULT', **G)),
    ('setup_head_driver', lambda: bpy.ops.genshin.setup_head_driver('EXEC_DEFAULT', **G)),
    ('set_color_management_to_standard', lambda: bpy.ops.genshin.set_color_management_to_standard('EXEC_DEFAULT', **G)),
    ('delete_specific_objects', lambda: bpy.ops.genshin.delete_specific_objects('EXEC_DEFAULT', **G)),
    ('rename_shader_materials', lambda: bpy.ops.hoyoverse.rename_shader_materials('EXEC_DEFAULT', **G)),
    ('join_meshes_on_armature', lambda: bpy.ops.hoyoverse.join_meshes_on_armature('EXEC_DEFAULT', **G)),
]
status = {}
for name, fn in steps:
    try:
        r = fn()
        status[name] = str(r)
        p("STEP", name, r)
    except Exception as e:
        status[name] = 'ERROR: ' + str(e).splitlines()[0][:200]
        p("STEP", name, "ERROR", e)
        traceback.print_exc()

p("OBJECTS", [(o.name, o.type) for o in bpy.data.objects])
for o in bpy.data.objects:
    if o.type == 'MESH':
        p("  MESH", o.name, [s.material.name if s.material else None for s in o.material_slots],
          [(m.name, m.type) for m in o.modifiers])
bpy.ops.wm.save_as_mainfile(filepath=OUT)
status['material_data'] = MATDATA
with open(OUT + '.status.json', 'w') as f:
    json.dump(status, f, indent=1)
p("SAVED", OUT)
