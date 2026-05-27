"""Blender atlas baker for Ignis4 Quest variant — v2.

Uses pre-extracted Unity scene material map (mat_map.json) to attach
correct textures to each material slot, then runs Material Combiner.

Pipeline:
  1) Add user site-packages so PIL is importable
  2) Enable Material Combiner addon (BEFORE scene reset to avoid unregister)
  3) Clear default scene by removing objects (keep addon properties intact)
  4) Import Ignis Quest.fbx
  5) Delete operator-unwanted meshes
  6) Read mat_map.json + load PNG textures into each material slot by index
  7) Run smc.combiner for body group (2048) + acc group (1024)
  8) Export combined FBX
"""

import json
import os
import sys
import traceback

USER_SITE = os.path.join(os.environ['APPDATA'], 'Python', 'Python311', 'site-packages')
if os.path.isdir(USER_SITE):
    sys.path.insert(0, USER_SITE)

import bpy

UNITY_PROJECT = r"D:\VRChatProjects\Ignis4"
FBX_PATH = os.path.join(UNITY_PROJECT, r"Assets\Ignis by Kirisa\FBX\Ignis Quest.fbx")
MAT_MAP_JSON = r"D:\Jarvis 5.0\memory\ignis4_atlas\mat_map.json"
OUT_DIR = r"D:\Jarvis 5.0\memory\ignis4_atlas"

KEEP = {
    "Body", "Eyes", "Hairs - 3",
    "Acc - Anarchy Chain", "Acc - Arm Harness", "Acc - Braclets",
    "Acc - Earrings", "Acc - Harness", "Acc - Hip Chain",
    "Acc - Rings", "Acc - Top Horns",
    "Bottoms - Baggy Jeans", "Bottoms - Boxers",
    "Shoes - Converse", "Shoes - Socks",
    "Species - Dragon WIngs", "Tops - Fishnet",
}
BODY_GROUP = {"Body", "Eyes"}

os.makedirs(OUT_DIR, exist_ok=True)

print("[Step 0] Enable Material Combiner addon")
try:
    bpy.ops.preferences.addon_enable(module='material-combiner-addon-master')
    print("  enabled")
except Exception as e:
    print(f"  enable error: {e}")

try:
    import PIL
    print(f"  PIL: {PIL.__version__}")
except Exception as e:
    print(f"  PIL ERROR: {e}")

# Verify the SMC properties are present on Scene
scn = bpy.context.scene
print(f"  scn.smc_size attr? {hasattr(scn, 'smc_size')}")

print("[Step 1] Clear default scene objects (preserve addon)")
for obj in list(bpy.data.objects):
    bpy.data.objects.remove(obj, do_unlink=True)
for col in list(bpy.data.collections):
    if col != bpy.context.scene.collection:
        bpy.data.collections.remove(col)
for mat in list(bpy.data.materials):
    bpy.data.materials.remove(mat)
for img in list(bpy.data.images):
    bpy.data.images.remove(img)
for mesh in list(bpy.data.meshes):
    bpy.data.meshes.remove(mesh)

print("[Step 2] Load mat_map.json")
with open(MAT_MAP_JSON, encoding='utf-8') as fh:
    MAT_MAP = json.load(fh)
print(f"  loaded {len(MAT_MAP)} mesh entries")

print(f"[Step 3] Import FBX: {FBX_PATH}")
bpy.ops.import_scene.fbx(filepath=FBX_PATH)
all_meshes = [o for o in bpy.data.objects if o.type == 'MESH']
print(f"  imported {len(all_meshes)} meshes")

print("[Step 4] Delete meshes NOT in operator KEEP list")
deleted = []
for obj in list(bpy.data.objects):
    if obj.type == 'MESH' and obj.name not in KEEP:
        deleted.append(obj.name)
        bpy.data.objects.remove(obj, do_unlink=True)
print(f"  deleted {len(deleted)}")
remaining = [o for o in bpy.data.objects if o.type == 'MESH']
print(f"  remaining {len(remaining)}: {[o.name for o in remaining]}")

print("[Step 5] Attach textures via mat_map.json index mapping")
hits = 0
misses = 0
for obj in remaining:
    map_entry = MAT_MAP.get(obj.name)
    if not map_entry:
        print(f"  [NO MAP] {obj.name}")
        continue
    for i, slot in enumerate(obj.material_slots):
        mat = slot.material
        if mat is None:
            continue
        if i >= len(map_entry):
            print(f"  [INDEX OUT] {obj.name}/{mat.name} slot {i} no map")
            misses += 1
            continue
        entry = map_entry[i]
        if not isinstance(entry, dict) or not entry.get("tex_path"):
            print(f"  [NO TEX] {obj.name}/{mat.name} slot {i}")
            misses += 1
            continue
        tex_path = entry["tex_path"]
        if not os.path.exists(tex_path):
            print(f"  [TEX MISSING] {tex_path}")
            misses += 1
            continue
        # Set up Principled BSDF + Image Texture
        mat.use_nodes = True
        nt = mat.node_tree
        nodes = nt.nodes
        bsdf = nodes.get("Principled BSDF") or nodes.new('ShaderNodeBsdfPrincipled')
        img_node = next((n for n in nodes if n.type == 'TEX_IMAGE' and n.label == 'DIFFUSE'), None)
        if img_node is None:
            img_node = nodes.new('ShaderNodeTexImage')
            img_node.label = 'DIFFUSE'
        try:
            img = bpy.data.images.load(tex_path, check_existing=True)
            img_node.image = img
            nt.links.new(img_node.outputs['Color'], bsdf.inputs['Base Color'])
            print(f"  [OK] {obj.name}/{mat.name} slot{i} -> {os.path.basename(tex_path)}")
            hits += 1
        except Exception as e:
            print(f"  [LOAD ERR] {mat.name}: {e}")
            misses += 1
print(f"  hits={hits} misses={misses}")


def bake_atlas(objs, atlas_size, out_subdir, label):
    if not objs:
        print(f"[BAKE-SKIP] no objects for {label}")
        return False
    bpy.ops.object.select_all(action='DESELECT')
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    print(f"[BAKE-START] {label} objs={[o.name for o in objs]}")
    scn = bpy.context.scene
    if not hasattr(scn, 'smc_size'):
        print("  ERROR: SMC properties not registered on Scene")
        return False
    scn.smc_size = 'CUST'
    scn.smc_size_width = atlas_size
    scn.smc_size_height = atlas_size
    scn.smc_crop = True
    scn.smc_include_extra_textures = False
    save_path = os.path.join(OUT_DIR, out_subdir) + os.sep
    os.makedirs(save_path, exist_ok=True)
    scn.smc_save_path = save_path
    try:
        bpy.ops.smc.combiner(directory=save_path)
        print(f"[BAKE-DONE] {label} -> {save_path}")
        return True
    except Exception as e:
        print(f"[BAKE-FAIL] {label}: {e}")
        traceback.print_exc()
        return False


print("[Step 6] Group meshes")
body_objs = [o for o in remaining if o.name in BODY_GROUP]
acc_objs = [o for o in remaining if o.name in KEEP and o.name not in BODY_GROUP]
print(f"  Body ({len(body_objs)}): {[o.name for o in body_objs]}")
print(f"  Acc ({len(acc_objs)}): {[o.name for o in acc_objs]}")

print("[Step 7] Bake body atlas")
body_ok = bake_atlas(body_objs, 2048, "body", "Body")

print("[Step 8] Bake acc atlas")
acc_ok = bake_atlas(acc_objs, 1024, "acc", "Accessories")

print("[Step 9] Export FBX")
out_fbx = os.path.join(OUT_DIR, "Ignis_Quest_Optimized.fbx")
bpy.ops.object.select_all(action='SELECT')
try:
    bpy.ops.export_scene.fbx(
        filepath=out_fbx,
        use_selection=False,
        apply_unit_scale=True,
        add_leaf_bones=False,
    )
    print(f"[FBX-OK] {out_fbx}")
except Exception as e:
    print(f"[FBX-FAIL] {e}")
    traceback.print_exc()

print(f"=== SUMMARY === body_ok={body_ok} acc_ok={acc_ok} hits={hits} misses={misses}")
