"""How far ahead a driver can see from every 10 m point of a profile.

add_sight(points, cfg, longest_ssd) takes the rows from profile.py and adds:

    vertical_sd_m     limited by crests: a straight line from the driver's eye to the top of the object ahead
                      must stay above the road surface. See one_vertical() for the height of the object
    horizontal_sd_m   limited by bends: the straight line of sight may pass at most lateral_clearance_m
                      from the road's centreline
    sight_known       False where the view is still clear at the end of the data, so the real distance is unknown

Both look in the direction of travel, or in both directions if cfg["directions"] is "both". Neither goes past max_sight_m.

On a steady bend of radius R with clearance m, horizontal_sd_m equals the textbook 2 R acos(1 - m / R).
Working from the road's shape also covers what that formula cannot: short bends, S-bends, and the straight
road before a bend.
"""
import numpy as np


def clear_distance(margins, spacing):
    """Distance to the first target that is out of sight. margins[i] >= 0 means target i + 1 is visible."""
    blocked = np.flatnonzero(margins < -1e-9)
    if not len(blocked):
        return len(margins) * spacing, False
    i = blocked[0]
    if i == 0:
        return 0.0, True
    seen = max(margins[i - 1], 0)
    return (i + seen / (seen - margins[i])) * spacing, True


def vertical_margins(heights, spacing, eye, target):
    """Height of the sight line above the worst point on the way, for each target ahead of heights[0]."""
    distance = spacing * np.arange(1, len(heights))
    ground = (heights[1:] - heights[0] - eye) / distance     # slope from the eye down to the road surface
    line = ground + target / distance                        # slope from the eye to the top of the object
    worst = np.concatenate([[-np.inf], np.maximum.accumulate(ground)[:-1]])
    return np.where(np.isinf(worst), target, (line - worst) * distance)


def horizontal_margins(xy, clearance):
    """Clearance left between the road and the sight line, for each target ahead of xy[0]."""
    road, targets = xy[None, :, :] - xy[0], (xy[1:] - xy[0])[:, None, :]
    share = (road * targets).sum(2) / np.maximum((targets ** 2).sum(2), 1e-9)
    offset = np.linalg.norm(road - np.clip(share, 0, 1)[..., None] * targets, axis=2)
    before_target = np.tri(len(xy) - 1, len(xy), k=1, dtype=bool)
    return clearance - np.where(before_target, offset, 0).max(axis=1)


def one_vertical(stopping, overtaking, longest_ssd):
    """One vertical distance from two, because the contract has a single field for it.

    IRC measures stopping distance to a 0.15 m object and overtaking distance to a 1.2 m one, which can be seen from
    further away. longest_ssd is the largest stopping distance in irc_table.json. Where the low object disappears
    sooner than that, use its distance, so red and the advisory speed are right at every speed. Overtaking is then
    judged on a distance that is too short, never too long. Everywhere else no speed in the table can be red, so the
    overtaking distance is safe to use.
    """
    return stopping if stopping[0] < longest_ssd else overtaking


def look(heights, xy, cfg, longest_ssd):
    """Vertical and horizontal sight distance from each point towards the end of the arrays."""
    spacing = cfg["point_spacing_m"]
    steps = round(cfg["max_sight_m"] / spacing)
    vertical, horizontal, known = np.zeros(len(xy)), np.zeros(len(xy)), np.zeros(len(xy), dtype=bool)
    for i in range(len(xy) - 1):
        ahead = slice(i, i + steps + 1)
        vertical[i], crest = one_vertical(*(
            clear_distance(vertical_margins(heights[ahead], spacing, cfg["eye_height_m"], cfg[target]), spacing)
            for target in ("stopping_object_height_m", "object_height_m")), longest_ssd)
        horizontal[i], bend = clear_distance(horizontal_margins(xy[ahead], cfg["lateral_clearance_m"]), spacing)
        # Known if the shorter one ends at something blocking the view, or if the whole range was in the data.
        full = i + steps < len(xy)
        known[i] = full or (crest and vertical[i] <= horizontal[i]) or (bend and horizontal[i] <= vertical[i])
    return vertical, horizontal, known


def add_sight(points, cfg, longest_ssd):
    """The same points with the two sight distances added."""
    if cfg["directions"] not in ("forward", "both"):
        raise ValueError(f"directions must be forward or both, not {cfg['directions']}")
    heights = np.array([p["elev_m"] for p in points], dtype=float)
    xy = np.array([(p["x_m"], p["y_m"]) for p in points], dtype=float)
    vertical, horizontal, known = look(heights, xy, cfg, longest_ssd)
    if cfg["directions"] == "both":
        back_v, back_h, back_known = (a[::-1] for a in look(heights[::-1], xy[::-1], cfg, longest_ssd))
        vertical, horizontal, known = np.minimum(vertical, back_v), np.minimum(horizontal, back_h), known & back_known
    return [p | {"vertical_sd_m": round(v, 1), "horizontal_sd_m": round(h, 1), "sight_known": k}
            for p, v, h, k in zip(points, vertical.tolist(), horizontal.tolist(), known.tolist())]


def trim_unknown_ends(points):
    """Drop the points at each end of the road whose view runs out of the data."""
    known = [i for i, p in enumerate(points) if p["sight_known"]]
    if len(known) < 2:
        raise ValueError("the road is too short to know the sight distance anywhere")
    return points[known[0]:known[-1] + 1]
