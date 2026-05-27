"""Enhanced material map: parses ALL relevant Poiyomi texture properties +
also extracts _Color tint and _DecalTex (tattoos) + emission.

Output: mat_map_v2.json
{
  "Body": [
    {
      "mat_path": "...",
      "mat_name": "Body",
      "main_tex": "/path/to/BodyOG.png",
      "color": [1, 1, 1, 1],
      "decal_tex": "/path/to/tattoo_decal.png",   # tattoos overlay
      "decal_color": [1, 1, 1, 1],
      "emission_tex": "...",
      "emission_color": [1, 1, 1, 1]
    }, ...
  ], ...
}
"""

import json
import os
import re
import sys

UNITY_PROJECT = r"D:\VRChatProjects\Ignis4"
SCENE_PATH = os.path.join(UNITY_PROJECT, r"Assets\OPEN ME!!!.unity")
MATS_DIR = os.path.join(UNITY_PROJECT, r"Assets\Ignis by Kirisa\Mats")
ASSETS_DIR = os.path.join(UNITY_PROJECT, "Assets")
OUT_JSON = r"D:\Jarvis 5.0\memory\ignis4_atlas\mat_map_v2.json"


def read_guid(meta_path):
    try:
        with open(meta_path, encoding='utf-8', errors='ignore') as fh:
            for line in fh:
                if line.startswith('guid:'):
                    return line.split('guid:', 1)[1].strip()
    except Exception:
        pass
    return None


def build_guid_indexes():
    png_idx = {}
    mat_idx = {}
    for root, _, files in os.walk(ASSETS_DIR):
        for f in files:
            if f.endswith('.png.meta'):
                guid = read_guid(os.path.join(root, f))
                if guid:
                    png_idx[guid] = os.path.join(root, f[:-5])
            elif f.endswith('.mat.meta'):
                guid = read_guid(os.path.join(root, f))
                if guid:
                    mat_idx[guid] = os.path.join(root, f[:-5])
    return png_idx, mat_idx


def parse_mat_props(mat_path, png_idx):
    """Extract all relevant texture + color properties from a Unity .mat file."""
    result = {
        "main_tex": None, "color": None,
        "decal_tex": None, "decal_color": None,
        "emission_tex": None, "emission_color": None,
        "spec_tex": None, "alpha_mask_tex": None, "matcap_tex": None,
    }
    if not mat_path or not os.path.exists(mat_path):
        return result
    try:
        with open(mat_path, encoding='utf-8', errors='ignore') as fh:
            content = fh.read()
    except Exception:
        return result

    def find_tex(prop_name):
        m = re.search(rf"{prop_name}:\s*\n\s*m_Texture:\s*\{{fileID:\s*\d+,\s*guid:\s*([a-f0-9]{{32}})", content)
        if m:
            return png_idx.get(m.group(1))
        return None

    def find_color(prop_name):
        m = re.search(rf"-\s*{prop_name}:\s*\{{r:\s*([\d.-]+),\s*g:\s*([\d.-]+),\s*b:\s*([\d.-]+),\s*a:\s*([\d.-]+)\}}", content)
        if m:
            return [float(m.group(i)) for i in range(1, 5)]
        return None

    result["main_tex"] = find_tex("_MainTex")
    result["color"] = find_color("_Color")
    # Poiyomi tattoo / decal slots — check common names
    result["decal_tex"] = (
        find_tex("_DecalTex")
        or find_tex("_DecalTexture")
        or find_tex("_DecalMask")
    )
    result["decal_color"] = find_color("_DecalColor")
    result["emission_tex"] = find_tex("_EmissionMap")
    result["emission_color"] = find_color("_EmissionColor")
    result["spec_tex"] = find_tex("_SpecGlossMap")
    result["alpha_mask_tex"] = find_tex("_AlphaMask") or find_tex("_ClippingMask")
    result["matcap_tex"] = find_tex("_Matcap") or find_tex("_MatCap")
    return result


def parse_scene(scene_path):
    with open(scene_path, encoding='utf-8', errors='ignore') as fh:
        lines = fh.readlines()
    go_id_to_name = {}
    smr_blocks = []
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
        m_smr = re.match(r"--- !u!137 &(\d+)", line)
        if m_smr:
            i += 1
            ref_go_id = None
            materials = []
            while i < len(lines) and not lines[i].startswith('--- '):
                m_gameobject = re.match(r"\s*m_GameObject:\s*\{fileID:\s*(\d+)\}", lines[i])
                if m_gameobject and ref_go_id is None:
                    ref_go_id = m_gameobject.group(1)
                if re.match(r"\s*m_Materials:\s*$", lines[i]):
                    i += 1
                    while i < len(lines) and lines[i].lstrip().startswith('- '):
                        m_mat = re.search(r"guid:\s*([a-f0-9]{32})", lines[i])
                        if m_mat:
                            materials.append(m_mat.group(1))
                        elif 'fileID: 0' in lines[i]:
                            materials.append(None)
                        i += 1
                    continue
                i += 1
            smr_blocks.append((ref_go_id, materials))
            continue
        i += 1
    mesh_to_mat_guids = {}
    for go_id, mat_guids in smr_blocks:
        name = go_id_to_name.get(go_id)
        if name:
            mesh_to_mat_guids[name] = mat_guids
    return mesh_to_mat_guids


def main():
    png_idx, mat_idx = build_guid_indexes()
    print(f"[1] PNG GUIDs: {len(png_idx)}, MAT GUIDs: {len(mat_idx)}")
    mesh_to_mats = parse_scene(SCENE_PATH)
    print(f"[2] meshes: {len(mesh_to_mats)}")
    result = {}
    for mesh_name, mat_guids in mesh_to_mats.items():
        slots = []
        for mat_guid in mat_guids:
            if mat_guid is None:
                slots.append(None)
                continue
            mat_path = mat_idx.get(mat_guid)
            mat_name = os.path.splitext(os.path.basename(mat_path))[0] if mat_path else "?"
            props = parse_mat_props(mat_path, png_idx)
            slots.append({
                "mat_path": mat_path,
                "mat_name": mat_name,
                **props,
            })
        result[mesh_name] = slots
    os.makedirs(os.path.dirname(OUT_JSON), exist_ok=True)
    with open(OUT_JSON, 'w', encoding='utf-8') as fh:
        json.dump(result, fh, indent=2, ensure_ascii=False)
    print(f"[3] Wrote {OUT_JSON}")

    print("\n=== KEY ISSUES SUMMARY ===")
    for mesh, slots in result.items():
        for i, s in enumerate(slots):
            if not s:
                continue
            issues = []
            if not s.get("main_tex"):
                issues.append("NO_MAIN")
            if s.get("decal_tex"):
                issues.append(f"DECAL={os.path.basename(s['decal_tex'])}")
            if s.get("color") and s["color"] != [1.0, 1.0, 1.0, 1.0]:
                c = s["color"]
                issues.append(f"COLOR=({c[0]:.2f},{c[1]:.2f},{c[2]:.2f})")
            if issues:
                print(f"  {mesh}[{i}] {s['mat_name']}: {', '.join(issues)}")


if __name__ == "__main__":
    main()
