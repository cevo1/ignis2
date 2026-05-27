"""Parse Unity scene + .mat files to build mesh_name -> list of texture paths.

Output: mat_map.json
{
  "Body": ["D:/.../Mats/Body/BodyOG.png", "D:/.../Mats/Body/Head.png", ...],
  "Hairs - 3": ["D:/.../Mats/Hairs/Hair 1.png", ...],
  ...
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
OUT_JSON = r"D:\Jarvis 5.0\memory\ignis4_atlas\mat_map.json"


def build_guid_indexes():
    """Walk project, index .png.meta and .mat.meta GUIDs -> paths."""
    png_idx = {}
    mat_idx = {}
    for root, _, files in os.walk(ASSETS_DIR):
        for f in files:
            full = os.path.join(root, f)
            if f.endswith('.png.meta'):
                guid = read_guid(full)
                if guid:
                    png_idx[guid] = os.path.join(root, f[:-5])
            elif f.endswith('.mat.meta'):
                guid = read_guid(full)
                if guid:
                    mat_idx[guid] = os.path.join(root, f[:-5])
    return png_idx, mat_idx


def read_guid(meta_path):
    try:
        with open(meta_path, encoding='utf-8', errors='ignore') as fh:
            for line in fh:
                if line.startswith('guid:'):
                    return line.split('guid:', 1)[1].strip()
    except Exception:
        pass
    return None


def parse_main_tex_from_mat(mat_path):
    if not mat_path or not os.path.exists(mat_path):
        return None
    try:
        with open(mat_path, encoding='utf-8', errors='ignore') as fh:
            content = fh.read()
    except Exception:
        return None
    m = re.search(r"_MainTex:\s*\n\s*m_Texture:\s*\{fileID:\s*\d+,\s*guid:\s*([a-f0-9]{32})", content)
    if m:
        return m.group(1)
    return None


def parse_scene(scene_path):
    """Two-pass parse:
       Pass 1: GameObject fileID -> name
       Pass 2: SkinnedMeshRenderer m_GameObject fileID -> [material GUIDs in slot order]
    """
    with open(scene_path, encoding='utf-8', errors='ignore') as fh:
        lines = fh.readlines()

    go_id_to_name = {}
    smr_blocks = []
    i = 0
    while i < len(lines):
        line = lines[i]
        # GameObject block
        m_go = re.match(r"--- !u!1 &(\d+)", line)
        if m_go:
            go_id = m_go.group(1)
            # Read until next ---
            block_start = i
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
        # SkinnedMeshRenderer block
        m_smr = re.match(r"--- !u!137 &(\d+)", line)
        if m_smr:
            i += 1
            ref_go_id = None
            materials = []
            in_mats = False
            while i < len(lines) and not lines[i].startswith('--- '):
                m_gameobject = re.match(r"\s*m_GameObject:\s*\{fileID:\s*(\d+)\}", lines[i])
                if m_gameobject and ref_go_id is None:
                    ref_go_id = m_gameobject.group(1)
                if re.match(r"\s*m_Materials:\s*$", lines[i]):
                    in_mats = True
                    i += 1
                    while i < len(lines) and lines[i].lstrip().startswith('- '):
                        m_mat = re.search(r"guid:\s*([a-f0-9]{32})", lines[i])
                        if m_mat:
                            materials.append(m_mat.group(1))
                        else:
                            # may be fileID: 0 (null)
                            if 'fileID: 0' in lines[i]:
                                materials.append(None)
                        i += 1
                    in_mats = False
                    continue
                i += 1
            smr_blocks.append((ref_go_id, materials))
            continue
        i += 1

    # Resolve mesh_name -> material guids
    mesh_to_mat_guids = {}
    for go_id, mat_guids in smr_blocks:
        name = go_id_to_name.get(go_id)
        if name:
            mesh_to_mat_guids[name] = mat_guids
    return mesh_to_mat_guids


def main():
    print(f"[1] Build GUID indexes")
    png_idx, mat_idx = build_guid_indexes()
    print(f"  PNG GUIDs: {len(png_idx)}")
    print(f"  MAT GUIDs: {len(mat_idx)}")

    print(f"[2] Parse Unity scene {SCENE_PATH}")
    mesh_to_mats = parse_scene(SCENE_PATH)
    print(f"  Meshes with SkinnedMeshRenderer: {len(mesh_to_mats)}")

    print(f"[3] Resolve mat GUID -> texture path")
    result = {}
    for mesh_name, mat_guids in mesh_to_mats.items():
        tex_list = []
        for mat_guid in mat_guids:
            if mat_guid is None:
                tex_list.append(None)
                continue
            mat_path = mat_idx.get(mat_guid)
            tex_guid = parse_main_tex_from_mat(mat_path) if mat_path else None
            tex_path = png_idx.get(tex_guid) if tex_guid else None
            tex_list.append({
                "mat_guid": mat_guid,
                "mat_path": mat_path,
                "tex_guid": tex_guid,
                "tex_path": tex_path,
            })
        result[mesh_name] = tex_list

    os.makedirs(os.path.dirname(OUT_JSON), exist_ok=True)
    with open(OUT_JSON, 'w', encoding='utf-8') as fh:
        json.dump(result, fh, indent=2, ensure_ascii=False)
    print(f"[4] Wrote {OUT_JSON}")

    print("\n=== SUMMARY ===")
    for mesh, tex_list in result.items():
        print(f"  {mesh}: {len(tex_list)} slots")
        for i, t in enumerate(tex_list):
            if isinstance(t, dict) and t.get("tex_path"):
                print(f"    [{i}] {os.path.basename(t['tex_path'])} (mat={os.path.basename(t.get('mat_path') or '?')})")
            else:
                print(f"    [{i}] <missing>")


if __name__ == "__main__":
    main()
