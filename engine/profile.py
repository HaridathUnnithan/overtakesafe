"""Turn the road line and terrain into one row every 10 m.

Usage: python -m engine.profile NH744   (run engine.fetch_data first)

Writes engine/data/<route_id>_profile.csv with these columns:

    chainage_m           distance from the start
    lat, lon, x_m, y_m   position in degrees, and in metres (UTM zone 43N)
    elev_raw_m, elev_m   terrain height before and after cleaning
    grade_pct            slope, uphill positive
    curve_radius_m       9999 for straight road
    curve_dir            left, right or straight, in the direction of travel
    structure            bridge, tunnel, gap or blank
    elev_quality         metres between elev_raw_m and elev_m, used for the confidence field
"""
import argparse
import csv
import json

import numpy as np

from engine.fetch_data import ENGINE, ROUTES, TO_UTM, dem_cells, load_config, tile_path

STRAIGHT_RADIUS_M = 9999


def resample(vertices, structures, spacing):
    """Points every `spacing` metres along the line. Returns chainage, xy and the structure at each point."""
    at = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(vertices, axis=0).T))])
    chainage = np.arange(0, at[-1], spacing, dtype=float)
    xy = np.column_stack([np.interp(chainage, at, vertices[:, k]) for k in (0, 1)])
    structure = np.full(len(chainage), "", dtype=object)
    for s in structures:
        structure[(chainage >= at[s["from_vertex"]]) & (chainage <= at[s["to_vertex"]])] = s["kind"]
    return chainage, xy, structure


def read_heights(lon, lat):
    """Terrain height at each point, by bilinear interpolation, across tile edges."""
    import rasterio

    tiles, heights = {}, np.zeros(len(lon))
    for tile_lon, tile_lat, row, col, weight in dem_cells(lon, lat):
        for tile in set(zip(tile_lon.tolist(), tile_lat.tolist())):
            if tile not in tiles:
                if not tile_path(*tile).exists():
                    raise SystemExit(f"{tile_path(*tile).name} is missing. Run engine.fetch_data first.")
                with rasterio.open(tile_path(*tile)) as src:
                    tiles[tile] = src.read(1)
            here = (tile_lon == tile[0]) & (tile_lat == tile[1])
            heights[here] += weight[here] * tiles[tile][row[here], col[here]]
    return heights


def rolling(values, window_m, spacing, reduce):
    """Apply `reduce` over a centred window. The ends are mirrored so that a steady slope stays unchanged."""
    half = round(window_m / spacing / 2)
    padded = np.pad(values, half, mode="reflect", reflect_type="odd")
    return reduce(np.lib.stride_tricks.sliding_window_view(padded, 2 * half + 1), axis=1)


def clean_heights(raw, chainage, structure, cfg):
    """Straight slope across bridges, tunnels and gaps, then remove spikes, then smooth."""
    spacing = cfg["point_spacing_m"]
    ground = structure == ""
    heights = np.interp(chainage, chainage[ground], raw[ground])
    heights = rolling(heights, cfg["despike_window_m"], spacing, np.median)
    return rolling(heights, cfg["smoothing_window_m"], spacing, np.mean)


def grades(heights, cfg):
    """Slope in percent, measured between the points half a window behind and ahead."""
    n = round(cfg["grade_half_window_m"] / cfg["point_spacing_m"])
    padded = np.pad(heights, n, mode="reflect", reflect_type="odd")
    return 100 * (padded[2 * n:] - padded[:-2 * n]) / (2 * n * cfg["point_spacing_m"])


def curve_radii(xy, cfg):
    """Radius of the circle through each point and the two points `radius_half_chord_m` before and after it.

    Returns the radius and the direction. The first and last few points copy their nearest neighbour.
    """
    n = round(cfg["radius_half_chord_m"] / cfg["point_spacing_m"])
    before, here, after = xy[:-2 * n], xy[n:-n], xy[2 * n:]
    u, v = here - before, after - here
    cross = u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]  # twice the triangle's area, positive for a left turn
    sides = np.hypot(*u.T) * np.hypot(*v.T) * np.hypot(*(after - before).T)
    with np.errstate(divide="ignore"):
        radius = np.minimum(sides / (2 * np.abs(cross)), STRAIGHT_RADIUS_M)
    direction = np.where(radius >= STRAIGHT_RADIUS_M, "straight", np.where(cross > 0, "left", "right"))
    return np.pad(radius, n, mode="edge"), np.pad(direction, n, mode="edge")


def build_profile(road, cfg, heights_at=read_heights):
    """One dict per point, in chainage order. `road` is the GeoJSON Feature that fetch_data writes."""
    vertices = np.column_stack(TO_UTM.transform(*np.array(road["geometry"]["coordinates"]).T))
    chainage, xy, structure = resample(vertices, road["properties"]["structures"], cfg["point_spacing_m"])
    lon, lat = TO_UTM.transform(*xy.T, direction="INVERSE")
    raw = heights_at(lon, lat)
    heights = clean_heights(raw, chainage, structure, cfg)
    radius, direction = curve_radii(xy, cfg)
    columns = {
        "chainage_m": chainage, "lat": lat.round(7), "lon": lon.round(7),
        "x_m": xy[:, 0].round(2), "y_m": xy[:, 1].round(2),
        "elev_raw_m": raw.round(2), "elev_m": heights.round(3), "grade_pct": grades(heights, cfg).round(2),
        "curve_radius_m": radius.round(1), "curve_dir": direction, "structure": structure,
        "elev_quality": np.abs(raw - heights).round(2),
    }
    return [dict(zip(columns, row)) for row in zip(*(c.tolist() for c in columns.values()))]


def profile_path(route_id):
    return ENGINE / "data" / f"{route_id}_profile.csv"


def main():
    parser = argparse.ArgumentParser(description="Build the 10 m profile for one route.")
    parser.add_argument("route_id")
    route_id = parser.parse_args().route_id
    cfg = load_config(route_id)
    saved = ROUTES / f"{route_id}.geojson"
    if not saved.exists():
        raise SystemExit(f"{saved.name} is missing. Run engine.fetch_data first.")
    points = build_profile(json.loads(saved.read_text(encoding="utf-8")), cfg)

    with open(profile_path(route_id), "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=points[0].keys())
        writer.writeheader()
        writer.writerows(points)

    radii = sorted(p["curve_radius_m"] for p in points)
    heights = [p["elev_m"] for p in points]
    print(f"{profile_path(route_id)}: {len(points)} points, {points[-1]['chainage_m'] / 1000:.2f} km")
    print(f"Height {min(heights):.0f} to {max(heights):.0f} m, steepest grade "
          f"{max(abs(p['grade_pct']) for p in points):.1f}%, tightest radius {radii[0]:.0f} m, "
          f"{100 * sum(r < 100 for r in radii) / len(radii):.0f}% of points under 100 m radius")


if __name__ == "__main__":
    main()
