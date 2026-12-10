"""Convert between Hackathon layouts and Sparrow's strip-packing format."""
from collections import Counter
import math


def make_instance(data, count, orthogonal=False):
    items = []
    for index, piece in enumerate(data["pieces"]):
        if "radius" in piece:
            sides = 48
            r = piece["radius"] / math.cos(math.pi / sides)
            polygon = [[r * math.cos(2 * math.pi * j / sides),
                        r * math.sin(2 * math.pi * j / sides)] for j in range(sides)]
            rotation = {"mode": "discrete", "angles": [0]}
        else:
            polygon = piece["vertices"]
            rotation = ({"mode": "discrete", "angles": [0, 90, 180, 270]}
                        if orthogonal else {"mode": "continuous"})
        items.append({"id": index, "demand": count * piece["quantity"],
                      "orientation": {"rotation": rotation},
                      "shape": {"type": "simple_polygon", "data": polygon}})
    return {"name": "hackathon", "strip_height": data["W"] - 0.02,
            "min_item_separation": 1.05, "items": items}


def convert_layout(data, external):
    copies = Counter()
    placements = []
    for item in external["solution"]["layout"]["placed_items"]:
        index = item["item_id"]
        piece = data["pieces"][index]
        transform = item["transformation"]
        if transform.get("reflected"):
            raise ValueError("Reflected placement.")
        x, y = transform["translation"]
        x += 0.01
        y += 0.01
        c = math.cos(math.radians(transform["rotation"]))
        s = math.sin(math.radians(transform["rotation"]))
        placement = {"piece_id": piece["id"], "set_id": copies[index] // piece["quantity"] + 1}
        if "radius" in piece:
            placement["center"] = [x, y]
        else:
            placement["vertices"] = [[x+c*px-s*py, y+s*px+c*py] for px, py in piece["vertices"]]
        copies[index] += 1
        placements.append(placement)
    return {"placements": placements}


if __name__ == "__main__":
    import argparse
    import json
    from pathlib import Path

    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("input", type=Path)
    cli.add_argument("output", type=Path)
    cli.add_argument("--target", type=int, default=7)
    cli.add_argument("--orthogonal", action="store_true")
    cli.add_argument("--convert", type=Path)
    args = cli.parse_args()
    data = json.loads(args.input.read_text(encoding="utf-8-sig"))
    output = (convert_layout(data, json.loads(args.convert.read_text(encoding="utf-8")))
              if args.convert else make_instance(data, args.target, args.orthogonal))
    args.output.write_text(json.dumps(output), encoding="utf-8")
