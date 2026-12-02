"""Build the place gazetteer from ward place-name lists.

A place name is only useful if its wards are contiguous: Umlazi is a block of
adjacent wards, and a mapping that scatters it across the metro is a sign of a
ward-numbering mismatch between vintages, not of geography.

So this script fetches the ward place lists, drops references to wards the pilot
does not have, and keeps a place only when its wards form one connected cluster.
Everything dropped is printed with the reason.

    uv run python scripts/build_places.py

The output is committed: it is small, authored, and reviewable. Re-running it is
how the mapping is updated.
"""

from __future__ import annotations

import json
import re
import sqlite3
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path

import httpx
from shapely import wkt

SOURCE = "https://inkmark.co.za/municipality/ETH"
OUTPUT = Path("data/catalogue/places.json")
DB_PATH = Path("data/mart.db")
PATTERN = re.compile(
    r'href="/ward/(\d+)">Ward (\d+)</a>\s*<!--\[0--><span[^>]*>([^<]*)</span>'
)
# Place names that are really the municipality, or too generic to resolve.
IGNORED = {"durban", "ethekwini", "kwazulu natal", "kwazulu-natal"}


def ward_geometries() -> tuple[dict[int, object], dict[int, float]]:
    """Geometry for adjacency, and area in km2 from the boundary table.

    Shapely's area is in square degrees at this latitude, which is not a unit
    anyone can check. The published ward area is the one to carry.
    """
    connection = sqlite3.connect(DB_PATH)
    try:
        rows = connection.execute(
            """
            select c.ward_number, b.geometry_wkt, b.area_km2
            from boundary b join boundary_crosswalk c on c.ward_id = b.boundary_id
            where b.level = 'ward'
            """
        ).fetchall()
    finally:
        connection.close()
    geometries = {int(number): wkt.loads(geometry) for number, geometry, _ in rows}
    areas = {int(number): float(area) for number, _, area in rows}
    return geometries, areas


def adjacency(geometries: dict[int, object]) -> dict[int, set[int]]:
    neighbours: dict[int, set[int]] = defaultdict(set)
    numbers = sorted(geometries)
    for i, left in enumerate(numbers):
        for right in numbers[i + 1 :]:
            a, b = geometries[left], geometries[right]
            if a.distance(b) < 0.002 or a.intersects(b):
                neighbours[left].add(right)
                neighbours[right].add(left)
    return neighbours


def components(members: set[int], neighbours: dict[int, set[int]]) -> int:
    """How many connected clusters the member set forms."""
    remaining = set(members)
    clusters = 0
    while remaining:
        clusters += 1
        stack = [remaining.pop()]
        while stack:
            current = stack.pop()
            for neighbour in neighbours.get(current, set()):
                if neighbour in remaining:
                    remaining.remove(neighbour)
                    stack.append(neighbour)
    return clusters


def main() -> int:
    response = httpx.get(SOURCE, timeout=90, follow_redirects=True,
                         headers={"User-Agent": "Mozilla/5.0"})
    response.raise_for_status()
    pairs = PATTERN.findall(response.text)

    geometries, ward_areas = ward_geometries()
    known = set(geometries)
    neighbours = adjacency(geometries)

    places: dict[str, set[int]] = defaultdict(set)
    dropped_ward_refs = 0
    for _, ward, names in pairs:
        number = int(ward)
        if number not in known:
            dropped_ward_refs += 1
            continue
        for raw in re.split(r",| and ", names):
            name = raw.strip()
            if not name or name.lower() in IGNORED:
                continue
            places[name].add(number)

    kept: dict[str, dict[str, object]] = {}
    dropped: list[str] = []
    for name, members in sorted(places.items()):
        clusters = 1 if len(members) == 1 else components(members, neighbours)
        if clusters == 1:
            kept[name] = {
                "wards": sorted(members),
                "area_km2": round(sum(ward_areas[w] for w in members), 3),
            }
        else:
            dropped.append(f"{name}: {len(members)} wards in {clusters} clusters")

    payload = {
        "source": SOURCE,
        "retrieved_at": datetime.now(UTC).date().isoformat(),
        "method": (
            "Ward place-name lists fetched from the source, restricted to wards "
            "present in the pilot's 2020 boundary layer, and kept only when the "
            "member wards form one connected cluster. Wards 111-112 of the 2026 "
            "delimitation are outside this layer and are dropped."
        ),
        "caveat": (
            "Place names come from a 2026 compilation while the geometry is the "
            "2020 ADM4 layer. Contiguity filters most vintage noise but does not "
            "prove the membership; each place names its source and the report "
            "prints the ward list it used."
        ),
        "places": kept,
    }
    OUTPUT.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    print(f"source            : {SOURCE}")
    print(f"wards in layer    : {len(known)}")
    print(f"ward refs dropped : {dropped_ward_refs} (outside the layer)")
    print(f"places kept       : {len(kept)}")
    print(f"places dropped    : {len(dropped)} (not contiguous)")
    for line in dropped[:10]:
        print(f"  {line}")
    for name in ("Umlazi", "Chatsworth", "Phoenix", "KwaMashu", "Pinetown"):
        entry = kept.get(name)
        print(f"  {name:<12} {len(entry['wards']) if entry else 0} wards")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
