#!/usr/bin/env python3
"""Regenerate world.json (the dashboard's offline map outline).

Source: Natural Earth via the world-atlas package (public domain), 110m countries.
Output is one SVG path per country in an equirectangular 360x142 box: x = lon + 180,
y = 84 - lat (Antarctica is cropped), with ISO 3166-1 alpha-2 codes and the bounding box
of each country's largest piece, used to zoom to it. Country codes come from the
world-countries package (ccn3 -> cca2).

Usage: python build_world_map.py countries-110m.json world-countries.json
"""

import json
import sys
from pathlib import Path

NORTH, SOUTH = 84, -58


def decode_arcs(topology):
    scale, translate = topology["transform"]["scale"], topology["transform"]["translate"]
    arcs = []
    for arc in topology["arcs"]:
        x = y = 0
        points = []
        for dx, dy in arc:
            x, y = x + dx, y + dy
            points.append((x * scale[0] + translate[0], y * scale[1] + translate[1]))
        arcs.append(points)
    return arcs


def ring_points(arcs, indexes):
    points = []
    for index in indexes:
        arc = arcs[index] if index >= 0 else arcs[~index][::-1]
        points.extend(arc[1:] if points else arc)
    return points


def split_at_antimeridian(points):
    """Split a ring where it jumps across lon +/-180, so no edge spans the whole map."""
    pieces, piece = [], [points[0]]
    for before, after in zip(points, points[1:]):
        if abs(after[0] - before[0]) > 180:
            pieces.append(piece)
            piece = []
        piece.append(after)
    pieces.append(piece)
    if len(pieces) > 1 and points[0] == points[-1]:
        pieces[0] = pieces.pop() + pieces[0][1:]  # the ring's start and end are one piece
    return pieces


def main(source, codes_source):
    topology = json.loads(Path(source).read_text())
    codes = {c["ccn3"]: c["cca2"] for c in json.loads(Path(codes_source).read_text()) if c.get("ccn3")}
    arcs = decode_arcs(topology)
    countries = []
    for geometry in topology["objects"]["countries"]["geometries"]:
        name = geometry["properties"]["name"]
        code = "XK" if name == "Kosovo" else codes.get(geometry.get("id", ""), "")
        polygons = {"Polygon": [geometry.get("arcs")], "MultiPolygon": geometry.get("arcs")}.get(geometry["type"], [])
        parts, largest, largest_area = [], None, -1
        for polygon in polygons:
            for ring in polygon:
                pts = ring_points(arcs, ring)
                if all(lat < SOUTH for _, lat in pts):
                    continue
                for piece in split_at_antimeridian(pts):
                    xy = [(lon + 180, NORTH - max(min(lat, NORTH), SOUTH)) for lon, lat in piece]
                    parts.append("M" + "L".join(f"{x:.1f},{y:.1f}" for x, y in xy) + "Z")
                    xs, ys = [x for x, _ in xy], [y for _, y in xy]
                    box = [min(xs), min(ys), max(xs), max(ys)]
                    area = (box[2] - box[0]) * (box[3] - box[1])
                    if area > largest_area:
                        largest, largest_area = box, area
        if parts:
            countries.append({"code": code, "name": name, "box": [round(v, 1) for v in largest], "d": "".join(parts)})
    out = Path(__file__).resolve().parent / "world.json"
    out.write_text(json.dumps({"width": 360, "height": NORTH - SOUTH, "north": NORTH, "countries": countries}, separators=(",", ":")))
    print(f"Wrote {out} ({out.stat().st_size // 1024} KB, {len(countries)} countries)", file=sys.stderr)


if __name__ == "__main__":
    main(*sys.argv[1:3]) if len(sys.argv) == 3 else sys.exit(__doc__)
