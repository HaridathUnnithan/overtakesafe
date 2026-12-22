# Data contract

The engine writes these files and everyone else reads them. Tell the whole team before changing anything here.

## `<route_id>_segments.geojson`

A GeoJSON FeatureCollection. Each feature is one LineString in `[longitude, latitude]` order, listed by chainage.

| Property | Type | Meaning |
|---|---|---|
| `seg_id` | string | Route id plus a four-digit number, e.g. `NH744_0123` |
| `chainage_start_m`, `chainage_end_m` | number | Distance along the route |
| `design_speed_kmph` | number | Speed used to look up the required distances |
| `vertical_sd_m` | number | Sight distance limited by crests |
| `horizontal_sd_m` | number | Sight distance limited by curves |
| `available_sd_m` | number | The smaller of the two |
| `required_osd_m` | number | Required overtaking sight distance |
| `required_ssd_m` | number | Required stopping sight distance |
| `curve_radius_m` | number | Tightest radius in the segment. The sample uses 9999 for straight road |
| `grade_pct` | number | Uphill is positive in the direction of chainage |
| `status` | string | See below |
| `advisory_speed_kmph` | number or null | Null when no advisory speed is needed |
| `recommendation` | string | Text to show to the reader. See below |
| `confidence` | string | `high`, `medium` or `low` |

In the file, `status` is worked out at `design_speed_kmph`. The same rule works at any other speed.

## Status rule at any speed

For a speed `v`, compare `available_sd_m` with SSD(v) and OSD(v) from [engine/irc_table.json](engine/irc_table.json).
Check from the top and stop at the first match:

| Status | Rule | Colour |
|---|---|---|
| `ssd_deficit` | available < SSD(v) | red |
| `no_overtaking` | available < OSD(v) | amber |
| `overtake_ok` | anything else | green |

- **Between table rows**, interpolate linearly. At 70 km/h, SSD is halfway between the 60 and 80 rows: 105 m.
- **Advisory speed** is the highest speed whose SSD fits within `available_sd_m`.
- **Read the table from the file**, do not copy the numbers. They can still change.

## `<route_id>_summary.json`

Keys: `route_id`, `route_name`, `length_km`, `pct_no_overtaking`, `n_ssd_deficit_spots`, `n_advisory_speed_spots`,
`assumptions`, `data_sources`, `validation`, `limitations`.

## How the original wording is read

The agreed format left these points open. This is the reading used in the sample files:

- **`pct_no_overtaking`** is the share of length where overtaking should be banned, so it counts amber **and** red.
- **A "spot"** is a run of neighbouring flagged segments, not one segment. Three red segments in a row are one spot.
- **Recommendation** for amber is always a No Overtaking sign. The continuous no-overtaking centre line is added only
  below its own, shorter limit in IRC:35-2015, Table 4.1: 75 m up to 50 km/h, 120 m up to 65, 170 m up to 80 and
  240 m above. Red segments always get both, plus an advisory speed sign.
- **`vertical_sd_m`** is the distance at which a 0.15 m object disappears (the stopping check) wherever that is under
  180 m, and otherwise the distance for a 1.2 m object (the overtaking check). `object_height_m` in the summary is the
  overtaking one.
- **Segment length** is 100 m in the sample, but readers should use the chainage fields and not assume it.
- **Advisory speeds** are rounded down to a multiple of 5 km/h so they fit on a sign.
- **Below 40 km/h** the table has no rows. For advisory speeds only, the engine draws a straight line from the 40 km/h
  stopping distance down to 0 m at 0 km/h. With 30 m of sight distance that gives 25 km/h. Not yet agreed by the team.
