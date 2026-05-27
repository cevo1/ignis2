"""Per-mesh avatar audit: triangles, verts, blendshapes, materials, bones,
PhysBone affected transforms, texture VRAM estimate.

Sources:
  - Original Ignis Quest.fbx via Blender Python (mesh data)
  - Unity scene YAML (SMR bones list, PhysBone components)
  - mat_map_v2.json (per-material textures)
  - Texture files on disk (VRAM estimate)
"""

import json
import os
import re
import sys

USER_SITE = os.path.join(os.environ['APPDATA'], 'Python', 'Python311', 'site-packages')
sys.path.insert(0, USER_SITE)

UNITY_PROJECT = r"D:\VRChatProjects\Ignis4"
SCENE_PATH = os.path.join(UNITY_PROJECT, r"Assets\OPEN ME!!!.unity")
HIERARCHY_DUMP = r"D:\Jarvis 5.0\memory\ignis4_hierarchy_dump.txt"
MAT_MAP_V2 = r"D:\Jarvis 5.0\memory\ignis4_atlas\mat_map_v2.json"
OUT_PATH = r"D:\Jarvis 5.0\memory\ignis4_atlas\avatar_audit.txt"

KEEP_MESHES = [
    "Body", "Eyes", "Hairs - 3",
    "Acc - Anarchy Chain", "Acc - Arm Harness", "Acc - Braclets",
    "Acc - Earrings", "Acc - Harness", "Acc - Hip Chain",
    "Acc - Rings", "Acc - Top Horns",
    "Bottoms - Baggy Jeans", "Bottoms - Boxers",
    "Shoes - Converse", "Shoes - Socks",
    "Species - Dragon WIngs", "Tops - Fishnet",
]


# Mesh data extracted from prior Blender FBX dump (verts, tris, blendshapes, mats)
FBX_DATA = {
    "Body": (28434, 54779, 161, 5),
    "Eyes": (196, 288, 0, 2),
    "Hairs - 3": (18323, 16166, 4, 2),
    "Acc - Anarchy Chain": (1489, 2998, 3, 1),
    "Acc - Arm Harness": (2750, 5516, 5, 2),
    "Acc - Braclets": (None, None, None, 2),  # not in FBX dump shown
    "Acc - Earrings": (2052, 4104, 0, 2),
    "Acc - Harness": (2937, 5612, 9, 2),
    "Acc - Hip Chain": (None, None, None, 1),  # FBX had "Hip Belt"
    "Acc - Rings": (2379, 4517, 2, 1),
    "Acc - Top Horns": (1555, 3070, 0, 1),
    "Bottoms - Baggy Jeans": (6685, 13146, 2, 2),
    "Bottoms - Boxers": (3529, 6854, 8, 1),
    "Shoes - Converse": (2594, 4634, 0, 1),
    "Shoes - Socks": (1672, 3336, 0, 1),
    "Species - Dragon WIngs": (2120, 3962, 0, 1),
    "Tops - Fishnet": (5032, 9912, 4, 1),
}


def parse_scene_smrs_and_physbones(scene_path):
    """Extract per-SMR bone count + PhysBone components."""
    with open(scene_path, encoding='utf-8', errors='ignore') as fh:
        lines = fh.readlines()

    go_id_to_name = {}
    go_id_to_parent_name = {}
    transform_to_go = {}  # transform fileID -> gameobject fileID
    smr_data = []  # list of (go_id, bone_count, blendshape_count, materials)
    physbones = []  # list of (go_id, root_transform_ref)

    i = 0
    while i < len(lines):
        line = lines[i]

        m_go = re.match(r"--- !u!1 &(\d+)", line)
        if m_go:
            go_id = m_go.group(1)
            i += 1
            name = None
            while i < len(lines) and not lines[i].startswith('--- '):
                m_name = re.match(r"\s*m_Name:\s*(.+?)\s*$", lines[i])
                if m_name:
                    name = m_name.group(1).strip().strip("'\"")
                i += 1
            if name:
                go_id_to_name[go_id] = name
            continue

        # Transform → GameObject
        m_tr = re.match(r"--- !u!4 &(\d+)", line)
        if m_tr:
            tr_id = m_tr.group(1)
            i += 1
            while i < len(lines) and not lines[i].startswith('--- '):
                m_go_ref = re.match(r"\s*m_GameObject:\s*\{fileID:\s*(\d+)\}", lines[i])
                if m_go_ref:
                    transform_to_go[tr_id] = m_go_ref.group(1)
                    break
                i += 1
            continue

        # SkinnedMeshRenderer
        m_smr = re.match(r"--- !u!137 &(\d+)", line)
        if m_smr:
            i += 1
            ref_go_id = None
            bone_count = 0
            blend_count = 0
            mat_count = 0
            in_bones = False
            in_blend = False
            in_mats = False
            while i < len(lines) and not lines[i].startswith('--- '):
                m_gameobject = re.match(r"\s*m_GameObject:\s*\{fileID:\s*(\d+)\}", lines[i])
                if m_gameobject and ref_go_id is None:
                    ref_go_id = m_gameobject.group(1)

                if re.match(r"\s*m_Bones:\s*$", lines[i]):
                    in_bones = True
                    in_blend = False
                    in_mats = False
                    i += 1
                    while i < len(lines) and lines[i].lstrip().startswith('- '):
                        bone_count += 1
                        i += 1
                    in_bones = False
                    continue
                if re.match(r"\s*m_BlendShapeWeights:\s*$", lines[i]):
                    in_blend = True
                    in_bones = False
                    in_mats = False
                    i += 1
                    while i < len(lines) and lines[i].lstrip().startswith('- '):
                        blend_count += 1
                        i += 1
                    in_blend = False
                    continue
                if re.match(r"\s*m_Materials:\s*$", lines[i]):
                    in_mats = True
                    in_bones = False
                    in_blend = False
                    i += 1
                    while i < len(lines) and lines[i].lstrip().startswith('- '):
                        mat_count += 1
                        i += 1
                    in_mats = False
                    continue
                i += 1
            smr_data.append((ref_go_id, bone_count, blend_count, mat_count))
            continue

        # VRCPhysBone (MonoBehaviour) - we'll identify them via script GUID
        # For simplicity: count any MonoBehaviour and we'll filter by class match later
        # Just use grep separately.

        i += 1

    return go_id_to_name, transform_to_go, smr_data


def count_bone_chains_for_mesh(mesh_name, hierarchy_text):
    """For known mesh names, count bones under their associated armature subtree."""
    # Map mesh → list of bone chain root names in armature
    chain_map = {
        "Species - Dragon WIngs": ["Wing Root"],
        "Hairs - 3": [f"Back_Hair_{i}" for i in range(1, 10)],
        # Most other meshes use the main skeleton (no dedicated dynamic chains)
    }
    if mesh_name not in chain_map:
        return 0
    total = 0
    for chain_root in chain_map[mesh_name]:
        # Count lines where path contains "/Chain_Root" and is a Transform component
        pattern = re.compile(rf"\b{re.escape(chain_root)}\b")
        for line in hierarchy_text.splitlines():
            if pattern.search(line) and "| Transform" in line:
                total += 1
    return total


def count_physbones_for_mesh(mesh_name, hierarchy_text):
    chain_map = {
        "Species - Dragon WIngs": ["Wing Root"],
        "Hairs - 3": [f"Back_Hair_{i}" for i in range(1, 10)],
    }
    if mesh_name not in chain_map:
        return 0
    total = 0
    for chain_root in chain_map[mesh_name]:
        pattern = re.compile(rf"\b{re.escape(chain_root)}\b")
        for line in hierarchy_text.splitlines():
            if pattern.search(line) and "VRCPhysBone" in line:
                total += 1
    return total


def estimate_texture_vram(mesh_name, mat_map):
    """Estimate texture VRAM in bytes for this mesh's materials.

    Assumes textures are 2048x2048 ASTC (≈2.7 MB each compressed) by default.
    For materials without _MainTex: 0 VRAM (just _Color).
    """
    if mesh_name not in mat_map:
        return 0
    bytes_total = 0
    seen_textures = set()
    for slot in mat_map[mesh_name]:
        if not slot:
            continue
        for tex_key in ['main_tex', 'decal_tex', 'emission_tex', 'spec_tex', 'matcap_tex']:
            tex_path = slot.get(tex_key)
            if tex_path and os.path.exists(tex_path) and tex_path not in seen_textures:
                seen_textures.add(tex_path)
                # Assume Unity ASTC 6x6: ≈2.4 MB per 2048x2048
                try:
                    from PIL import Image
                    img = Image.open(tex_path)
                    w, h = img.size
                    # ASTC 6x6 = 16 bytes per 6x6 block = 16 * (w*h / 36) bytes
                    astc_bytes = int(16 * (w * h) / 36)
                    bytes_total += astc_bytes
                except Exception:
                    bytes_total += int(2.4 * 1024 * 1024)  # fallback estimate
    return bytes_total


def main():
    print("[1] Parse scene")
    go_id_to_name, transform_to_go, smr_data = parse_scene_smrs_and_physbones(SCENE_PATH)

    # Build mesh_name -> SMR data
    name_to_smr = {}
    for go_id, bones, blend, mats in smr_data:
        name = go_id_to_name.get(go_id)
        if name:
            name_to_smr[name] = (bones, blend, mats)

    print("[2] Load hierarchy dump + mat map")
    with open(HIERARCHY_DUMP, encoding='utf-8', errors='ignore') as fh:
        hierarchy_text = fh.read()
    with open(MAT_MAP_V2, encoding='utf-8') as fh:
        mat_map = json.load(fh)

    print("[3] Compute per-mesh stats")
    rows = []
    totals = {"verts": 0, "tris": 0, "bs": 0, "mats": 0, "bones": 0, "physbones": 0, "vram": 0}
    for mesh in KEEP_MESHES:
        verts, tris, bs, mats_fbx = FBX_DATA.get(mesh, (None, None, None, None))
        bones, blend_smr, mats_smr = name_to_smr.get(mesh, (None, None, None))
        chain_bones = count_bone_chains_for_mesh(mesh, hierarchy_text)
        chain_physbones = count_physbones_for_mesh(mesh, hierarchy_text)
        vram = estimate_texture_vram(mesh, mat_map)

        mats = mats_smr if mats_smr else mats_fbx
        bs_final = blend_smr if blend_smr is not None else bs
        rows.append({
            "mesh": mesh,
            "verts": verts,
            "tris": tris,
            "blendshapes": bs_final,
            "materials": mats,
            "bones_smr": bones or 0,
            "chain_bones": chain_bones,
            "chain_physbones": chain_physbones,
            "vram_bytes": vram,
        })
        if verts: totals["verts"] += verts
        if tris: totals["tris"] += tris
        if bs_final: totals["bs"] += bs_final
        if mats: totals["mats"] += mats
        totals["bones"] += (bones or 0)
        totals["physbones"] += chain_physbones
        totals["vram"] += vram

    # Output
    with open(OUT_PATH, 'w', encoding='utf-8') as fh:
        fh.write(f"{'Mesh':<28} {'Verts':>7} {'Tris':>7} {'BS':>4} {'Mat':>4} {'BoneRefs':>9} {'ChnBones':>9} {'PB':>3} {'VRAM(MB)':>9}\n")
        fh.write("-" * 95 + "\n")
        for r in rows:
            fh.write(f"{r['mesh']:<28} {str(r['verts'] or '?'):>7} {str(r['tris'] or '?'):>7} "
                     f"{str(r['blendshapes'] or 0):>4} {str(r['materials'] or '?'):>4} "
                     f"{r['bones_smr']:>9} {r['chain_bones']:>9} {r['chain_physbones']:>3} "
                     f"{r['vram_bytes']/(1024*1024):>9.2f}\n")
        fh.write("-" * 95 + "\n")
        fh.write(f"{'TOTAL':<28} {totals['verts']:>7} {totals['tris']:>7} "
                 f"{totals['bs']:>4} {totals['mats']:>4} "
                 f"{totals['bones']:>9} {'':>9} {totals['physbones']:>3} "
                 f"{totals['vram']/(1024*1024):>9.2f}\n")
    with open(OUT_PATH, encoding='utf-8') as fh:
        print(fh.read())


if __name__ == "__main__":
    main()
