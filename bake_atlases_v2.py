"""V2 Blender atlas baker: pre-composites per-material 1024 PNGs (with proper
colors for metallics + decal overlays for tattoos), then runs Material Combiner
with crop=False so face/head texture is preserved.

Pipeline:
  1) Load mat_map_v2.json (full Poiyomi properties)
  2) For each (mesh, slot, material): build a 1024x1024 PNG representing the
     material's visual look:
       - If _MainTex: resize to 1024, use as base
       - Elif _Color: solid color image
       - Elif name matches Silver/Gold/metal: bright metallic color
       - Else: white default
       - If _DecalTex: alpha-overlay on top
  3) Save pre-composited PNGs to tmp dir
  4) Open FBX, delete unused meshes
  5) For each material slot: load matching pre-composited PNG into Blender mat
  6) Material Combiner with crop=False (preserves full textures)
  7) Export FBX
"""

import json
import os
import re
import sys
import traceback

USER_SITE = os.path.join(os.environ['APPDATA'], 'Python', 'Python311', 'site-packages')
if os.path.isdir(USER_SITE):
    sys.path.insert(0, USER_SITE)

import bpy
from PIL import Image

UNITY_PROJECT = r"D:\VRChatProjects\Ignis4"
FBX_PATH = os.path.join(UNITY_PROJECT, r"Assets\Ignis by Kirisa\FBX\Ignis Quest.fbx")
MAT_MAP_V2 = r"D:\Jarvis 5.0\memory\ignis4_atlas\mat_map_v2.json"
OUT_DIR = r"D:\Jarvis 5.0\memory\ignis4_atlas\v2"
TMP_TEX_DIR = os.path.join(OUT_DIR, "tmp_per_mat")

KEEP = {
    "Body", "Eyes", "Hairs - 3",
    "Acc - Anarchy Chain", "Acc - Arm Harness", "Acc - Braclets",
    "Acc - Earrings", "Acc - Harness", "Acc - Hip Chain",
    "Acc - Rings", "Acc - Top Horns",
    "Bottoms - Baggy Jeans", "Bottoms - Boxers",
    "Shoes - Converse", "Shoes - Socks",
    "Species - Dragon WIngs", "Tops - Fishnet",
}

os.makedirs(OUT_DIR, exist_ok=True)
os.makedirs(TMP_TEX_DIR, exist_ok=True)


def is_metallic_mat(name):
    n = (name or "").lower()
    return any(k in n for k in ["silver", "gold", "metal", "chrome", "steel"])


def color_to_rgb255(c):
    if c is None:
        return (255, 255, 255, 255)
    # sRGB conversion not applied — Unity stores linear, but for simplicity use linear-ish
    return (
        int(max(0, min(1, c[0])) * 255),
        int(max(0, min(1, c[1])) * 255),
        int(max(0, min(1, c[2])) * 255),
        int(max(0, min(1, c[3])) * 255) if len(c) > 3 else 255,
    )


def composite_material_to_png(slot_info, out_path, target_size=1024):
    """Create a 1024x1024 PNG representing this material's diffuse look."""
    mat_name = slot_info.get("mat_name", "?")
    main_tex = slot_info.get("main_tex")
    color = slot_info.get("color")
    decal_tex = slot_info.get("decal_tex")

    # Step 1: Build base image
    if main_tex and os.path.exists(main_tex):
        base = Image.open(main_tex).convert("RGBA")
        # Apply color tint if color != (1,1,1)
        if color and color != [1.0, 1.0, 1.0, 1.0]:
            tint = color_to_rgb255(color)
            if tint[:3] != (255, 255, 255):
                tinted = Image.new("RGBA", base.size, tint)
                # Multiply blend (approx)
                from PIL import ImageChops
                base = ImageChops.multiply(base, tinted)
        # Resize to target
        if base.size[0] > target_size or base.size[1] > target_size:
            base.thumbnail((target_size, target_size), Image.LANCZOS)
    else:
        # No texture — solid color
        if is_metallic_mat(mat_name):
            # Silver / metallic = bright silver
            n = (mat_name or "").lower()
            if "gold" in n:
                fill = (218, 165, 32, 255)
            elif "pearl" in n:
                fill = (235, 235, 230, 255)
            else:
                fill = (210, 210, 215, 255)  # silver
        elif color:
            fill = color_to_rgb255(color)
            # If pitch black, make it dark gray instead so it's visible
            if fill[:3] == (0, 0, 0):
                fill = (40, 40, 40, fill[3])
        else:
            fill = (255, 255, 255, 255)
        base = Image.new("RGBA", (target_size, target_size), fill)

    # Step 2: Overlay decal if present
    if decal_tex and os.path.exists(decal_tex):
        try:
            decal = Image.open(decal_tex).convert("RGBA")
            decal_resized = decal.resize(base.size, Image.LANCZOS)
            # Composite with alpha
            base = Image.alpha_composite(base, decal_resized)
        except Exception as e:
            print(f"  [DECAL ERR] {mat_name}: {e}")

    base.save(out_path)
    return out_path


print("[1] Load mat_map_v2.json")
with open(MAT_MAP_V2, encoding='utf-8') as fh:
    MAT_MAP = json.load(fh)

print("[2] Composite per-material textures")
composite_paths = {}  # (mesh, slot_index) -> png_path
for mesh_name, slots in MAT_MAP.items():
    if mesh_name not in KEEP:
        continue
    for i, s in enumerate(slots):
        if not s:
            continue
        out_filename = re.sub(r'[^\w.\-]', '_', f"{mesh_name}__slot{i}__{s.get('mat_name','?')}.png")
        out_png = os.path.join(TMP_TEX_DIR, out_filename)
        try:
            composite_material_to_png(s, out_png)
            composite_paths[(mesh_name, i)] = out_png
            print(f"  {mesh_name}[{i}] {s.get('mat_name')} -> {os.path.basename(out_png)}")
        except Exception as e:
            print(f"  [ERR] {mesh_name}[{i}]: {e}")

print(f"[3] Enable Material Combiner")
try:
    bpy.ops.preferences.addon_enable(module='material-combiner-addon-master')
    print("  enabled")
except Exception as e:
    print(f"  enable error: {e}")

print("[4] Clear scene")
for obj in list(bpy.data.objects):
    bpy.data.objects.remove(obj, do_unlink=True)
for mat in list(bpy.data.materials):
    bpy.data.materials.remove(mat)
for img in list(bpy.data.images):
    bpy.data.images.remove(img)
for mesh in list(bpy.data.meshes):
    bpy.data.meshes.remove(mesh)

print(f"[5] Import FBX: {FBX_PATH}")
bpy.ops.import_scene.fbx(filepath=FBX_PATH)

print("[6] Delete non-KEEP meshes")
for obj in list(bpy.data.objects):
    if obj.type == 'MESH' and obj.name not in KEEP:
        bpy.data.objects.remove(obj, do_unlink=True)

print("[7] Attach composited PNGs to each material slot")
hits = 0
for obj in [o for o in bpy.data.objects if o.type == 'MESH']:
    for i, slot in enumerate(obj.material_slots):
        mat = slot.material
        if mat is None:
            continue
        tex_path = composite_paths.get((obj.name, i))
        if not tex_path:
            print(f"  [SKIP] {obj.name}[{i}] no composite")
            continue
        mat.use_nodes = True
        nt = mat.node_tree
        nodes = nt.nodes
        bsdf = nodes.get("Principled BSDF") or nodes.new('ShaderNodeBsdfPrincipled')
        img_node = next((n for n in nodes if n.type == 'TEX_IMAGE' and n.label == 'DIFFUSE'), None)
        if img_node is None:
            img_node = nodes.new('ShaderNodeTexImage')
            img_node.label = 'DIFFUSE'
        try:
            img = bpy.data.images.load(tex_path, check_existing=False)
            img_node.image = img
            nt.links.new(img_node.outputs['Color'], bsdf.inputs['Base Color'])
            hits += 1
        except Exception as e:
            print(f"  [LOAD ERR] {mat.name}: {e}")
print(f"  textures attached: {hits}")

print("[8] Configure Material Combiner")
scn = bpy.context.scene
scn.smc_size = 'CUST'
scn.smc_size_width = 2048
scn.smc_size_height = 2048
scn.smc_crop = False  # KEY: don't crop — preserve full textures
scn.smc_include_extra_textures = False
save_path = OUT_DIR + os.sep
scn.smc_save_path = save_path

print("[9] Select all meshes + bake")
bpy.ops.object.select_all(action='DESELECT')
remaining = [o for o in bpy.data.objects if o.type == 'MESH']
for o in remaining:
    o.select_set(True)
bpy.context.view_layer.objects.active = remaining[0]
try:
    bpy.ops.smc.combiner(directory=save_path)
    print("[BAKE-OK]")
except Exception as e:
    print(f"[BAKE-FAIL] {e}")
    traceback.print_exc()

print("[10] Export FBX")
out_fbx = os.path.join(OUT_DIR, "Ignis_Quest_Optimized_v2.fbx")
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

print("=== DONE ===")
