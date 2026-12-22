"""Download the road line and terrain tiles for one route.

Usage: python -m engine.fetch_data NH744 [--refresh]

Writes engine/routes/<route_id>.geojson (small, kept in git so everyone uses the same road)
and engine/data/dem/*.tif (large, not in git). Files already on disk are not downloaded again;
--refresh replaces the road line with the current map.

The road comes from Overture Maps, which republishes OpenStreetMap roads as files on AWS. The public
OpenStreetMap query servers (Overpass) were overloaded or down when this was written.
"""
import argparse
import datetime
import heapq
import json
import math
import os
import re
import struct
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import yaml
from pyproj import Transformer

ENGINE = Path(__file__).resolve().parent
ROUTES = ENGINE / "routes"
DEM_DIR = ENGINE / "data" / "dem"

OVERTURE_BUCKET = "overturemaps-us-west-2"
DEM_URL = "https://copernicus-dem-30m.s3.amazonaws.com/{0}/{0}.tif"
TO_UTM = Transformer.from_crs("EPSG:4326", "EPSG:32643", always_xy=True)  # metres, covers Kerala

SEARCH_MARGIN_DEG = 0.1  # how far outside the start-end box the road may wander
MAX_GAP_M = 50           # map gaps up to this are bridged and recorded, longer ones stop the run
MAX_SNAP_M = 200         # start and end must be this close to the road


def load_config(route_id):
    """Settings from config.yaml, with the chosen route under "route" and its own design speed, if it has one."""
    cfg = yaml.safe_load((ENGINE / "config.yaml").read_text(encoding="utf-8"))
    if route_id not in cfg["routes"]:
        raise SystemExit(f"{route_id} is not in config.yaml. Known routes: {', '.join(cfg['routes'])}")
    route = cfg["routes"][route_id]
    return cfg | {"route": route, "design_speed_kmph": route.get("design_speed_kmph", cfg["design_speed_kmph"])}


# --- Road line -------------------------------------------------------------------------------------------------

def decode_line(wkb):
    """Coordinates of a WKB LineString as an (n, 2) array of lon, lat."""
    order = "<" if wkb[0] == 1 else ">"
    kind, count = struct.unpack(order + "II", wkb[1:9])
    if kind != 2:
        raise ValueError(f"expected a LineString, got WKB type {kind}")
    return np.frombuffer(wkb, dtype=order + "f8", offset=9).reshape(count, 2).astype(float)


def is_route(row, ref):
    """True if the piece carries this national highway number, however it is spelled (744, NH744, NH-744)."""
    return any(r["network"] == "IN:NH" and re.sub(r"\D", "", r["ref"] or "") == str(ref)
               for r in row["routes"] or [])


def structures_of(row):
    """Bridges and tunnels as (kind, from, to), where from and to are fractions of the piece's length."""
    return [(kind, *(flag["between"] or (0.0, 1.0)))
            for flag in row["road_flags"] or []
            for kind in ("bridge", "tunnel") if f"is_{kind}" in flag["values"]]


def download_pieces(ref, west, south, east, north):
    """Road pieces with this number inside the box, from the newest Overture release."""
    import pyarrow.dataset as ds
    import pyarrow.fs as fs
    import pyarrow.parquet as pq

    s3 = fs.S3FileSystem(anonymous=True, region="us-west-2", proxy_options=os.environ.get("HTTPS_PROXY"))
    release = max(f.base_name for f in s3.get_file_info(fs.FileSelector(f"{OVERTURE_BUCKET}/release")))
    folder = f"{OVERTURE_BUCKET}/release/{release}/theme=transportation/type=segment"

    def overlaps(path):
        """Read only the file's index, to skip the files that cover other parts of the world."""
        meta = pq.ParquetFile(s3.open_input_file(path)).metadata
        column = {meta.schema.column(i).path: i for i in range(meta.num_columns)}
        for g in range(meta.num_row_groups):
            stats = {k: meta.row_group(g).column(column[f"bbox.{k}"]).statistics
                     for k in ("xmin", "ymin", "xmax", "ymax")}
            if (stats["xmin"].min <= east and stats["xmax"].max >= west
                    and stats["ymin"].min <= north and stats["ymax"].max >= south):
                return True
        return False

    paths = [f.path for f in s3.get_file_info(fs.FileSelector(folder))]
    with ThreadPoolExecutor(16) as pool:
        paths = [p for p, keep in zip(paths, pool.map(overlaps, paths)) if keep]
    box = ((ds.field("bbox", "xmin") <= east) & (ds.field("bbox", "xmax") >= west)
           & (ds.field("bbox", "ymin") <= north) & (ds.field("bbox", "ymax") >= south))
    table = ds.dataset(paths, filesystem=s3, format="parquet").to_table(
        columns=["geometry", "routes", "road_flags"], filter=box & (ds.field("subtype") == "road"))
    pieces = [(decode_line(r["geometry"]), structures_of(r)) for r in table.to_pylist() if is_route(r, ref)]
    return pieces, release


def cut_line(lonlat, structures):
    """Add a vertex where each bridge or tunnel starts and ends. Returns the line and the kind of each edge."""
    xy = np.column_stack(TO_UTM.transform(*lonlat.T))
    at = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(xy, axis=0).T))])
    at /= at[-1]
    stops = np.union1d(at, [f for _, a, b in structures for f in (a, b)])
    line = np.column_stack([np.interp(stops, at, lonlat[:, k]) for k in (0, 1)])
    middles = (stops[:-1] + stops[1:]) / 2
    kinds = [next((kind for kind, a, b in structures if a <= m <= b), None) for m in middles]
    return line, kinds


def join_pieces(pieces, start, end):
    """Shortest path along the pieces from start to end (each lon, lat).

    Returns the vertices in order and the kind of each edge: None, "bridge", "tunnel" or "gap".
    The shortest path drops side stubs and keeps one side where the road is divided.
    """
    if not pieces:
        raise SystemExit("No road pieces found. Check ref, start and end in config.yaml.")
    graph, tips = {}, []
    for lonlat, structures in pieces:
        line, kinds = cut_line(lonlat, structures)
        nodes = [tuple(p) for p in np.round(line, 7).tolist()]
        for a, b, kind in zip(nodes, nodes[1:], kinds):
            graph.setdefault(a, {})[b] = kind
            graph.setdefault(b, {})[a] = kind
        tips += [nodes[0], nodes[-1]]
    metres = {n: TO_UTM.transform(*n) for n in graph}

    tips = [t for t in dict.fromkeys(tips) if len(graph[t]) == 1]
    for i, a in enumerate(tips):
        for b in tips[i + 1:]:
            if b not in graph[a] and math.dist(metres[a], metres[b]) <= MAX_GAP_M:
                graph[a][b] = graph[b][a] = "gap"

    def snap(point, name):
        target = TO_UTM.transform(*point)
        node = min(graph, key=lambda n: math.dist(metres[n], target))
        if math.dist(metres[node], target) > MAX_SNAP_M:
            raise SystemExit(f"The {name} point is {math.dist(metres[node], target):.0f} m from the road.")
        return node

    first, last = snap(start, "start"), snap(end, "end")
    best, came_from, queue = {first: 0}, {}, [(0, first)]
    while queue:
        cost, node = heapq.heappop(queue)
        if node == last:
            break
        if cost > best[node]:
            continue
        for other in graph[node]:
            total = cost + math.dist(metres[node], metres[other])
            if total < best.get(other, math.inf):
                best[other], came_from[other] = total, node
                heapq.heappush(queue, (total, other))
    if last not in best:
        reached = max(best, key=best.get)
        raise SystemExit(f"The road has a gap longer than {MAX_GAP_M} m. From the start, the furthest point "
                         f"reached is lat {reached[1]}, lon {reached[0]}.")
    path = [last]
    while path[-1] != first:
        path.append(came_from[path[-1]])
    path.reverse()
    return path, [graph[a][b] for a, b in zip(path, path[1:])]


def fetch_road(route_id, route):
    lats, lons = zip(route["start"], route["end"])
    pieces, release = download_pieces(route["ref"], min(lons) - SEARCH_MARGIN_DEG, min(lats) - SEARCH_MARGIN_DEG,
                                      max(lons) + SEARCH_MARGIN_DEG, max(lats) + SEARCH_MARGIN_DEG)
    path, kinds = join_pieces(pieces, route["start"][::-1], route["end"][::-1])
    marks = []  # runs of edges with the same kind, as vertex numbers
    for i, kind in enumerate(kinds):
        if kind and marks and marks[-1]["kind"] == kind and marks[-1]["to_vertex"] == i:
            marks[-1]["to_vertex"] = i + 1
        elif kind:
            marks.append({"kind": kind, "from_vertex": i, "to_vertex": i + 1})
    data = {
        "type": "Feature",
        "properties": {
            "route_id": route_id, "name": route["name"], "structures": marks,
            "start": route["start"], "end": route["end"],
            "source": f"OpenStreetMap contributors (ODbL), via Overture Maps release {release}",
            "downloaded": datetime.date.today().isoformat(),
        },
        "geometry": {"type": "LineString", "coordinates": path},
    }
    ROUTES.mkdir(exist_ok=True)
    (ROUTES / f"{route_id}.geojson").write_text(json.dumps(data, ensure_ascii=False) + "\n", encoding="utf-8")
    return data


# --- Terrain ---------------------------------------------------------------------------------------------------

def dem_cells(lon, lat):
    """The four height pixels around each point, for bilinear interpolation.

    Yields (tile_lon, tile_lat, row, col, weight) arrays. GLO-30 heights sit on a grid of 1/3600 degree. A tile
    holds its west and north edge, but not its east and south edge, so points there need the next tile.
    """
    x, y = np.asarray(lon) * 3600, np.asarray(lat) * 3600
    x0, y0 = np.floor(x).astype(int), np.floor(y).astype(int)
    for dx in (0, 1):
        for dy in (0, 1):
            i, j = x0 + dx, y0 + dy
            tile_lon, tile_lat = i // 3600, (j - 1) // 3600
            weight = np.abs(1 - dx - (x - x0)) * np.abs(1 - dy - (y - y0))
            yield tile_lon, tile_lat, (tile_lat + 1) * 3600 - j, i - tile_lon * 3600, weight


def tile_path(tile_lon, tile_lat):
    return DEM_DIR / f"Copernicus_DSM_COG_10_N{tile_lat:02d}_00_E{tile_lon:03d}_00_DEM.tif"


def fetch_dem(lon, lat):
    """Download the 1-degree tiles these points need."""
    tiles = {t for tile_lon, tile_lat, *_ in dem_cells(lon, lat) for t in zip(tile_lon.tolist(), tile_lat.tolist())}
    DEM_DIR.mkdir(parents=True, exist_ok=True)
    for tile in sorted(tiles):
        path = tile_path(*tile)
        if not path.exists():
            print(f"Downloading {path.name}")
            partial = path.with_suffix(".part")  # so that a broken download is never mistaken for a tile
            urllib.request.urlretrieve(DEM_URL.format(path.stem), partial)
            partial.replace(path)
    return sorted(tiles)


def main():
    parser = argparse.ArgumentParser(description="Download the road line and terrain for one route.")
    parser.add_argument("route_id")
    parser.add_argument("--refresh", action="store_true", help="replace the saved road line with the current map")
    args = parser.parse_args()
    route = load_config(args.route_id)["route"]

    saved = ROUTES / f"{args.route_id}.geojson"
    road = json.loads(saved.read_text(encoding="utf-8")) if saved.exists() else None
    if args.refresh or road is None:
        road = fetch_road(args.route_id, route)
    elif [road["properties"]["start"], road["properties"]["end"]] != [route["start"], route["end"]]:
        raise SystemExit("start or end in config.yaml changed since the road was saved. Run again with --refresh.")

    line = np.array(road["geometry"]["coordinates"])
    tiles = fetch_dem(*line.T)
    length = np.hypot(*np.diff(np.column_stack(TO_UTM.transform(*line.T)), axis=0).T).sum()
    print(f"{args.route_id}: {length / 1000:.2f} km, {len(line)} map points, "
          f"{len(road['properties']['structures'])} bridges, tunnels or gaps, {len(tiles)} terrain tiles")
    print(road["properties"]["source"])


if __name__ == "__main__":
    main()
