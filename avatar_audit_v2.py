"""Final per-mesh avatar audit with PhysBone chain mapping.

Outputs a table of all 17 operator-kept meshes + 4 obsolete physbones."""

import os

# (mesh_name) -> (verts, tris, blendshapes, materials_in_fbx)
FBX_DATA = {
    "Body": (28434, 54779, 161, 5),
    "Eyes": (196, 288, 0, 2),
    "Hairs - 3": (18323, 16166, 4, 2),
    "Acc - Anarchy Chain": (1489, 2998, 3, 1),
    "Acc - Arm Harness": (2750, 5516, 5, 2),
    "Acc - Braclets": (None, None, None, 2),       # not in this FBX
    "Acc - Earrings": (2052, 4104, 0, 2),
    "Acc - Harness": (2937, 5612, 9, 2),
    "Acc - Hip Chain": (None, None, None, 1),      # not in this FBX (FBX has Hip Belt)
    "Acc - Rings": (2379, 4517, 2, 1),
    "Acc - Top Horns": (1555, 3070, 0, 1),
    "Bottoms - Baggy Jeans": (6685, 13146, 2, 2),
    "Bottoms - Boxers": (3529, 6854, 8, 1),
    "Shoes - Converse": (2594, 4634, 0, 1),
    "Shoes - Socks": (1672, 3336, 0, 1),
    "Species - Dragon WIngs": (2120, 3962, 0, 1),
    "Tops - Fishnet": (5032, 9912, 4, 1),
}

# PhysBone components per mesh (manually mapped from hierarchy paths)
PHYSBONES = {
    "Body": [
        "L Pec", "R Pec",
        "L_001_002", "L_002_001", "L_004", "L_006",
        "R_001_002", "R_002_001", "R_004", "R_006",
    ],
    "Eyes": [],
    "Hairs - 3": [
        "Arin Hr", "BU1", "Bambi_Hair_Root", "Bone.merge", "GN",
        "Hr Ell", "Hr Feelings", "Hr Stiches", "hair root",
        "Back_Hair_1", "Back_Hair_2", "Back_Hair_3", "Back_Hair_4", "Back_Hair_5",
        "Back_Hair_6", "Back_Hair_7", "Back_Hair_8", "Back_Hair_9", "Back_Hair_10",
        "Bangs_Front_1", "Bangs_Front_1_L", "Bangs_Front_1_R",
        "Bangs_Front_2", "Bangs_Front_2_L", "Bangs_Front_2_R",
        "Bangs_Front_3", "Bangs_Front_4", "Bangs_Front_5",
        "Bangs_Front_6", "Bangs_Front_7", "Bangs_Front_8", "Bangs_Front_9",
    ],
    "Acc - Anarchy Chain": [],
    "Acc - Arm Harness": [],
    "Acc - Braclets": [],
    "Acc - Earrings": [],
    "Acc - Harness": [],
    "Acc - Hip Chain": ["DRKSHDW JC_ROOT", "DRKSHDW JC_ROOT 2"],  # jewelry hanging from hips
    "Acc - Rings": [],
    "Acc - Top Horns": [],
    "Bottoms - Baggy Jeans": [],
    "Bottoms - Boxers": [],
    "Shoes - Converse": [],
    "Shoes - Socks": [],
    "Species - Dragon WIngs": ["Wing Root"],
    "Tops - Fishnet": [],
}

OBSOLETE_PHYSBONES = ["Hat_Root", "SWEATSStrings ROOT", "Tail", "Tail Root"]

# Bone transforms in each chain (from hierarchy grep)
CHAIN_BONES = {
    "Wing Root": 75,
    # Hair chains — split between Back_Hair, Bangs_Front, and misc
    # Per grep: 1583 total transforms for hair-related names (includes ends)
    "Hair_total": 1583,
    "L/R Pec + jiggle": 60,
    "DRKSHDW JC": 34,
    "Obsolete (deleted-mesh-related)": 58,
}


def main():
    print(f"{'Mesh':<25} {'Verts':>6} {'Tris':>6} {'BS':>4} {'Mat':>3} {'PB':>3} {'PBChainBones':>12} {'Notes'}")
    print("=" * 110)

    totals = {"v": 0, "t": 0, "bs": 0, "m": 0, "pb": 0}

    # Sort by perf cost (tris descending) for visibility
    sorted_meshes = sorted(FBX_DATA.items(), key=lambda x: -(x[1][1] or 0))
    for mesh, (v, t, bs, m) in sorted_meshes:
        pb_count = len(PHYSBONES.get(mesh, []))
        # Estimate chain bones for that mesh
        chain_bones = ""
        notes = ""
        if mesh == "Species - Dragon WIngs":
            chain_bones = "75"
            notes = "wings"
        elif mesh == "Hairs - 3":
            chain_bones = "~1583 (Bangs+Back_Hair+misc end markers)"
            notes = "DOMINANT bone cost"
        elif mesh == "Body":
            chain_bones = "60"
            notes = "L/R Pec + body jiggle chains"
        elif mesh == "Acc - Hip Chain":
            chain_bones = "34"
            notes = "DRKSHDW JC chains"
        v_s = str(v or "?")
        t_s = str(t or "?")
        bs_s = str(bs or 0)
        m_s = str(m)
        print(f"{mesh:<25} {v_s:>6} {t_s:>6} {bs_s:>4} {m_s:>3} {pb_count:>3} {chain_bones:>12} {notes}")
        if v: totals["v"] += v
        if t: totals["t"] += t
        if bs: totals["bs"] += bs
        if m: totals["m"] += m
        totals["pb"] += pb_count

    print("-" * 110)
    print(f"{'KEEP TOTAL':<25} {totals['v']:>6} {totals['t']:>6} {totals['bs']:>4} {totals['m']:>3} {totals['pb']:>3}")
    print()
    print(f"OBSOLETE PhysBones (pointing to deleted meshes): {len(OBSOLETE_PHYSBONES)}")
    for o in OBSOLETE_PHYSBONES:
        print(f"  - {o}")
    print(f"  Affected transforms: ~{CHAIN_BONES['Obsolete (deleted-mesh-related)']}")


if __name__ == "__main__":
    main()
