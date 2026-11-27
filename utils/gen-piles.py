import copy
import json
import re
from pathlib import Path

VS_ASSETS_DIR = Path("D:/Vintagestory/assets/survival")
MODINFO_FILE = Path("modinfo.json")
SHAPE_OUT = Path("assets/grasspiles/shapes/item/grass-pile.json")
PATCH_OUT = Path("assets/grasspiles/patches/grass-pile.json")

LAYER_RECIPE = [
    {"model": "drygrass", "pos": [8.8, 0.05, 2.55], "rot": [0, 0, -1]},
    {"model": "drygrass", "pos": [9.83, 1.85, 15.28], "rot": [-92.4, -0.22, 3.12]},
    {"model": "drygrass", "pos": [8, 0, 6.15], "rot": [-178.03, -0.93, -179.13]},
    {"model": "drygrass", "pos": [8.17, 1.8, 11.73], "rot": [87.41, 0.89, 178.54]},
    {"model": "drygrass", "pos": [5.2, 0, 8], "rot": [0, 180, 0]},
    {"model": "drygrass", "pos": [6.02, 0, 6.02], "rot": [0, -135, 0]},
    {"model": "drygrass", "pos": [8, 0, 5.2], "rot": [0, -90, 0]},
    {"model": "drygrass", "pos": [9.98, 0, 6.02], "rot": [0, -45, 0]},
]


def load_vs_json(path: Path):
    raw = path.read_text(encoding="utf-8-sig")

    def _sq_to_dq(inner: str) -> str:
        converted = re.sub(
            r'\\(.)|"',
            lambda m: (
                "'" if m.group(1) == "'"
                else f"\\{m.group(1)}" if m.group(1) is not None
                else '\\"'
            ),
            inner,
        )
        return f'"{converted}"'

    token_re = re.compile(
        r'(?P<dstr>"(?:\\.|[^"\\])*")'
        r"|(?P<sstr>'(?:\\.|[^'\\])*')"
        r"|(?P<lcom>//[^\r\n]*)"
        r"|(?P<bcom>/\*[\s\S]*?\*/)"
        r"|(?P<ldot>(?<![A-Za-z0-9_.])[+-]?\.\d+(?:[eE][+-]?\d+)?)"
        r"|(?P<tdot>(?<![A-Za-z0-9_.])-?\d+\.(?=\s*[,}\]]))"
        r"|(?P<lplus>(?<![A-Za-z0-9_.])\+\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)"
    )

    def _replace_token(m: re.Match) -> str:
        kind = m.lastgroup
        if kind == "dstr":
            return m.group(0)
        if kind == "sstr":
            return _sq_to_dq(m.group(0)[1:-1])
        if kind == "lcom":
            return ""
        if kind == "bcom":
            return re.sub(r"[^\r\n]", "", m.group(0))
        if kind == "ldot":
            val = m.group(0).lstrip("+")
            return f"-0.{val[2:]}" if val.startswith("-.") else f"0.{val[1:]}"
        if kind == "tdot":
            return f"{m.group(0)}0"
        if kind == "lplus":
            return m.group(0)[1:]
        return m.group(0)

    text = token_re.sub(_replace_token, raw)
    text = re.sub(
        r'("(?:\\.|[^"\\])*")|([{,]\s*)([A-Za-z_$][A-Za-z0-9_$-]*)(\s*:)',
        lambda m: m.group(1) if m.group(1) is not None else f'{m.group(2)}"{m.group(3)}"{m.group(4)}',
        text,
    )
    text = re.sub(
        r'("(?:\\.|[^"\\])*")|,\s*(?=[}\]])',
        lambda m: m.group(1) if m.group(1) is not None else "",
        text,
    )
    return json.loads(text, strict=False)


def add_game_domain(asset_path: str) -> str:
    cleaned = asset_path.replace("\\", "/")
    return cleaned if ":" in cleaned else f"game:{cleaned}"


def collect_boxes_recursive(elements, offset=(0.0, 0.0, 0.0)):
    boxes = []
    for el in elements:
        ox, oy, oz = offset
        ef = el.get("from", [0.0, 0.0, 0.0])
        et = el.get("to", [0.0, 0.0, 0.0])
        abs_from = [ef[0] + ox, ef[1] + oy, ef[2] + oz]
        abs_to = [et[0] + ox, et[1] + oy, et[2] + oz]

        has_size = any(abs(abs_to[i] - abs_from[i]) > 1e-6 for i in range(3))
        faces = el.get("faces", {})
        has_visible_face = any(f.get("enabled", True) for f in faces.values())

        if has_size and has_visible_face:
            boxes.append((abs_from, abs_to))

        if "children" in el:
            boxes.extend(collect_boxes_recursive(el["children"], tuple(abs_from)))
    return boxes


def count_all_elements(elements) -> int:
    total = 0
    for el in elements:
        total += 1
        if "children" in el:
            total += count_all_elements(el["children"])
    return total


def remap_element_tree(el, key_map: dict, prefix: str, shift=None):
    clone = copy.deepcopy(el)
    clone["name"] = f"{prefix}_{clone.get('name', 'part')}"

    if shift is not None:
        dx, dy, dz = shift
        for field in ("from", "to", "rotationOrigin"):
            if field in clone:
                clone[field] = [
                    round(clone[field][0] + dx, 4),
                    round(clone[field][1] + dy, 4),
                    round(clone[field][2] + dz, 4),
                ]

    for face in clone.get("faces", {}).values():
        if face.get("enabled", True) and face.get("texture") in key_map:
            face["texture"] = key_map[face["texture"]]

    if "children" in clone:
        clone["children"] = [
            remap_element_tree(child, key_map, prefix, shift=None)
            for child in clone["children"]
        ]

    return clone


def ensure_modinfo():
    if MODINFO_FILE.exists():
        return
    info = {
        "type": "content",
        "modid": "grasspiles",
        "name": "Grass Piles",
        "authors": ["Nesa00"],
        "description": "Stack dry grass neatly in 3D ground piles.",
        "version": "0.1.0",
        "dependencies": {
            "game": ""
        }
    }
    MODINFO_FILE.write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8")
    print(f"Created {MODINFO_FILE}")


def main():
    ensure_modinfo()

    item_rel = "itemtypes/resource/drygrass.json"
    item_path = VS_ASSETS_DIR / item_rel
    item_data = load_vs_json(item_path)

    shape_rel = (
        item_data.get("shape", {})
        .get("base", "item/drygrass")
        .removeprefix("game:")
        .replace("\\", "/")
    )
    shape_path = VS_ASSETS_DIR / "shapes" / f"{shape_rel}.json"
    src = load_vs_json(shape_path)
    raw_elements = src.get("elements", [])

    # Merge shape textures with any item-level texture overrides
    merged_textures = dict(src.get("textures", {}))
    for k, v in item_data.get("textures", {}).items():
        if isinstance(v, dict) and "base" in v:
            merged_textures[k] = v["base"]
        elif isinstance(v, str):
            merged_textures[k] = v

    textures = {f"gp_{k}": add_game_domain(v) for k, v in merged_textures.items()}
    key_map = {f"#{k}": f"#gp_{k}" for k in merged_textures}

    # Match the exact bottom-center normalization used in 3d.sw.py
    boxes = collect_boxes_recursive(raw_elements)
    min_x = min(min(a[0], b[0]) for a, b in boxes)
    max_x = max(max(a[0], b[0]) for a, b in boxes)
    min_y = min(min(a[1], b[1]) for a, b in boxes)
    max_y = max(max(a[1], b[1]) for a, b in boxes)
    min_z = min(min(a[2], b[2]) for a, b in boxes)
    max_z = max(max(a[2], b[2]) for a, b in boxes)

    cx = (min_x + max_x) / 2.0
    cz = (min_z + max_z) / 2.0
    piece_height = max_y - min_y

    elements = []
    highest_y = 2.0

    for idx, entry in enumerate(LAYER_RECIPE, start=1):
        px, py, pz = entry["pos"]
        rx, ry, rz = entry["rot"]
        highest_y = max(highest_y, py + piece_height)

        children = [
            remap_element_tree(el, key_map, f"g{idx}", shift=(-cx, -min_y, -cz))
            for el in raw_elements
        ]

        anchor = {
            "name": f"g{idx}_drygrass",
            "from": [px, py, pz],
            "to": [px, py, pz],
            "rotationOrigin": [px, py, pz],
            "children": children,
        }
        if abs(rx) > 1e-4:
            anchor["rotationX"] = rx
        if abs(ry) > 1e-4:
            anchor["rotationY"] = ry
        if abs(rz) > 1e-4:
            anchor["rotationZ"] = rz

        elements.append(anchor)

    elems_per_piece = count_all_elements([elements[0]])

    shape_data = {
        "editor": {"allAngles": True, "singleTexture": False},
        "textureWidth": src.get("textureWidth", 16),
        "textureHeight": src.get("textureHeight", 16),
        "textures": textures,
        "elements": elements,
    }

    SHAPE_OUT.parent.mkdir(parents=True, exist_ok=True)
    SHAPE_OUT.write_text(json.dumps(shape_data, indent=2) + "\n", encoding="utf-8")

    # Build GroundStorable patch matching drygrass.json's structure
    gs_props = {
        "layout": "Stacking",
        "ctrlKey": True,
        "stackingModel": "grasspiles:item/grass-pile",
        "upSolid": False,
        "modelItemsToStackSizeRatio": float(elems_per_piece),
        "stackingCapacity": len(LAYER_RECIPE),
        "transferQuantity": 1,
        "bulkTransferQuantity": len(LAYER_RECIPE),
        "collisionBox": {
            "x1": 0,
            "y1": 0,
            "z1": 0,
            "x2": 1,
            "y2": round(min(16.0, max(2.0, highest_y)) / 16.0, 4),
            "z2": 1,
        },
        "cbScaleYByLayer": 0.0,
    }

    patches = []
    if "behaviorsByType" in item_data:
        b_map = copy.deepcopy(item_data["behaviorsByType"])
        wildcard_list = b_map.get("*", [])
        replaced = False
        for b in wildcard_list:
            if isinstance(b, dict) and b.get("name") == "GroundStorable":
                b["properties"] = gs_props
                replaced = True
        if not replaced:
            wildcard_list.append({"name": "GroundStorable", "properties": gs_props})
        b_map["*"] = wildcard_list
        patches.append({
            "file": f"game:{item_rel}",
            "op": "replace",
            "path": "/behaviorsByType",
            "value": b_map,
        })
    else:
        behaviors = copy.deepcopy(item_data.get("behaviors", []))
        replaced = False
        for b in behaviors:
            if isinstance(b, dict) and b.get("name") == "GroundStorable":
                b["properties"] = gs_props
                replaced = True
        if not replaced:
            behaviors.append({"name": "GroundStorable", "properties": gs_props})
        patches.append({
            "file": f"game:{item_rel}",
            "op": "replace",
            "path": "/behaviors",
            "value": behaviors,
        })

    PATCH_OUT.parent.mkdir(parents=True, exist_ok=True)
    PATCH_OUT.write_text(json.dumps(patches, indent=2) + "\n", encoding="utf-8")

    print(f"Generated 1-layer test mod ({len(LAYER_RECIPE)} dry grass bundles, {elems_per_piece} elements/bundle):")
    print(f"  Shape -> {SHAPE_OUT.as_posix()}")
    print(f"  Patch -> {PATCH_OUT.as_posix()}")
    print("\nIn-game test controls:")
    print("  Ctrl + Right-Click       -> Place 1 dry grass bundle")
    print(f"  Ctrl + Shift + R-Click   -> Place all {len(LAYER_RECIPE)} bundles at once")
    print("  Right-Click              -> Take 1 bundle back")


if __name__ == "__main__":
    main()