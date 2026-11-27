import copy
import json
import math
import re
from pathlib import Path

VS_ASSETS_DIR = Path("D:/Vintagestory/assets/survival")
WORK_SHAPE_FILE = Path("grass-work.json")

SHAPE_FILTER = "drygrass"  # Change to "hay" to browse/load vanilla hay pile shapes instead
INITIAL_PIECES = 8         # Number of grass bundles in your starting 1-layer workspace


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


def find_grass_or_hay_shapes():
    shapes_root = VS_ASSETS_DIR / "shapes"
    if not shapes_root.exists():
        raise FileNotFoundError(f"Could not find Vintage Story shapes folder at {shapes_root}")

    matches = sorted(
        p for p in shapes_root.rglob("*.json")
        if "drygrass" in p.stem.lower() or "hay" in p.stem.lower()
    )
    if not matches:
        raise FileNotFoundError(f"No drygrass or hay shapes found under {shapes_root}")

    print("Found grass / hay shapes in Vintage Story:")
    for i, p in enumerate(matches, start=1):
        print(f"  [{i}] {p.relative_to(shapes_root).as_posix()}")

    filtered = [p for p in matches if SHAPE_FILTER.lower() in p.relative_to(shapes_root).as_posix().lower()]
    chosen = filtered[0] if filtered else matches[0]
    print(f"\nLoaded: {chosen.relative_to(shapes_root).as_posix()}")
    return chosen


def main():
    src_path = find_grass_or_hay_shapes()
    src = load_vs_json(src_path)
    raw_elements = src.get("elements", [])

    boxes = collect_boxes_recursive(raw_elements)
    if not boxes:
        raise ValueError(f"No visible cuboids found in {src_path}")

    min_x = min(min(a[0], b[0]) for a, b in boxes)
    max_x = max(max(a[0], b[0]) for a, b in boxes)
    min_y = min(min(a[1], b[1]) for a, b in boxes)
    min_z = min(min(a[2], b[2]) for a, b in boxes)
    max_z = max(max(a[2], b[2]) for a, b in boxes)

    cx = (min_x + max_x) / 2.0
    cz = (min_z + max_z) / 2.0

    textures = {f"gp_{k}": add_game_domain(v) for k, v in src.get("textures", {}).items()}
    key_map = {f"#{k}": f"#gp_{k}" for k in src.get("textures", {})}
    model_tag = src_path.stem

    # Arrange initial pieces in a neat ring around the center of the 16x16 block
    elements = []
    for idx in range(INITIAL_PIECES):
        angle = (idx / INITIAL_PIECES) * math.tau
        radius = 3.2 if INITIAL_PIECES > 1 else 0.0
        px = round(8.0 + math.cos(angle) * radius, 2)
        pz = round(8.0 + math.sin(angle) * radius, 2)
        rot_y = round((idx * (360.0 / INITIAL_PIECES)) % 360.0, 1)

        children = [
            remap_element_tree(el, key_map, f"g{idx + 1}", shift=(-cx, -min_y, -cz))
            for el in raw_elements
        ]

        elements.append({
            "name": f"g{idx + 1}_{model_tag}",
            "from": [px, 0.0, pz],
            "to": [px, 0.0, pz],
            "rotationOrigin": [px, 0.0, pz],
            "rotationY": rot_y,
            "children": children,
        })

    out = {
        "editor": {"allAngles": True, "singleTexture": False},
        "textureWidth": src.get("textureWidth", 16),
        "textureHeight": src.get("textureHeight", 16),
        "textures": textures,
        "elements": elements,
    }

    WORK_SHAPE_FILE.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(f"Created {WORK_SHAPE_FILE} with {len(elements)} pieces. Now run: py editor.py")


if __name__ == "__main__":
    main()