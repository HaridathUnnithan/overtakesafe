# Engine

The sight-distance engine. Owner: Hari. [ABOUT.md](ABOUT.md) says what Hari did and explains the engine in plain words.

| File | State | Purpose |
|---|---|---|
| `config.yaml` | ready | Design speed, heights, clearance |
| `irc_table.json` | ready, values from IRC:73-2023 | Required SSD and OSD by speed. The only place these values live |
| `validate_contract.py` | ready | Checks a pair of output files against the contract |
| `make_sample.py` | ready | Regenerates the fake files in `sample_results/` |
| `fetch_data.py` | ready | Downloads the road line and terrain tiles |
| `profile.py` | ready | Builds the 10 m profile: height, grade, curve radius |
| `routes/` | NH744, NH183 | Saved road lines, so everyone runs on the same road |
| `test_profile.py` | ready | Tests for both, on made-up roads. Needs no downloads |
| `classify.py` | ready | Status, advisory speed and advice per segment. Writes the contract files |
| `test_classify.py` | ready | Tests for the rules and the written files, on made-up roads |
| `sight.py` | ready | Vertical and horizontal sight distance at every 10 m point |
| `run.py` | ready | Runs every step for one route |
| `test_sight.py` | ready | Tests for both, on made-up roads with known answers |

```
pip install -r engine/requirements.txt
python -m engine.run NH744                          # all steps, writes results/. Same for NH183
python -m engine.validate_contract results NH744
python -m unittest engine.test_classify engine.test_profile engine.test_sight
```

Run these from the repo root with `python -m engine.<name>`. `profile.py` shares its name with a
Python built-in module, so running `python engine/<name>.py` can break other libraries.

The steps also run one at a time: `python -m engine.fetch_data NH744`, then `python -m engine.profile NH744`.

## How sight.py works

- **Crests (`vertical_sd_m`).** A straight line from the driver's eye (1.2 m) to the top of an object must stay above the road
  surface. IRC sets the object at 0.15 m for stopping and 1.2 m for overtaking, so both are worked out.
- **One number from two.** The contract has one sight distance per segment, and the dashboard and phone page use it at
  every speed. Where the 0.15 m object disappears within 180 m, the longest stopping distance in `irc_table.json`, the
  engine writes that shorter distance. Elsewhere it writes the 1.2 m one. Red and the advisory speed are then right for
  crests at every speed from 40 to 100 km/h. The cost is that some segments that should be green show as amber, never
  the other way round. Showing both exactly would need a second field in the contract.
- **Bends (`horizontal_sd_m`).** The straight line of sight may pass at most `lateral_clearance_m` (5 m) from the
  centreline. On a steady bend this equals the textbook `2 R acos(1 - m / R)`. Working from the road's shape also
  handles short bends, S-bends and the straight road before a bend. `curve_radius_m` is only reported.
- **Range.** It looks up to 700 m ahead (`max_sight_m`), so a value of 700 means 700 or more.
- **Ends of the route.** Points whose clear view runs past the end of the data are left out, not guessed.
- **Direction.** Each point gets the worse of the two directions of travel, because a centre line serves both. Set
  `directions: forward` to look along the chainage only.

Not modelled: trees, buildings, night-time headlight range, and the driver sitting left of the centreline.

## Two clearances

Every run also repeats the calculation with `compare_clearance_m` (8 m), because the real clear view differs from bend to
bend. The 5 m run stays the main result, in `results/`. The dashboard does not pick up the 8 m files, because they are in a subfolder.

- `results/clearance_8m/` has the same two files for 8 m. The route name in them says "comparison only".
- `results/NH744_clearance.csv` lists every segment with both results and a `red_at_both` column.

## What the NH744 results show

33 km at 50 km/h. Each row changes one setting.

| Setting | Red | Amber | Green |
|---|---|---|---|
| **As configured** | 55% | 45% | 0% |
| Clearance 3 m, not 5 | 85% | 15% | 0% |
| Clearance 8 m, not 5 | 34% | 65% | 1% |
| Forward direction only | 50% | 47% | 3% |
| Smoothing 200 m, not 300 | 56% | 44% | 0.3% |
| 1.2 m object for stopping too | 55% | 44% | 0.3% |

- **Bends decide almost everything.** Crests are the shorter limit in 10 of 329 segments.
- **The clearance is the biggest uncertainty.** 5 m is assumed everywhere, which is too strict where the ground beside the
  road is open. Measuring it at more bends would improve the results more than anything else.
- **111 of the 182 red segments stay red with 8 m.** They add up to 11.1 km in 33 stretches and are the firmest findings.
  The other 71 are red only if the view is as narrow as 5 m, so check those on site first.
- **Object height.** Compared with 1.2 m for everything, the 0.15 m stopping check turns 4 more segments red at 60 km/h and 2
  more at 100 km/h, and none at 50 or 80 km/h. At 50 km/h it also turns the only green segment (at 9.6 km) amber. A
  driver there can see an oncoming car 255 m away, enough for the 235 m needed, but a low object only 132 m away.

**Checked so far.** Claude (AI) looked at the 10 worst spots by eye in Street View: 7 clearly blocked, 1 partly open, 1 unclear
and 1 false alarm (17.7 km). Nothing was measured, and the worst 10 are not a random sample. The `validation_note` in
`config.yaml`, which the engine copies into the summary file, still says "the team looked". The dashboard and the PDF take the
name from `report/worst_ten_check.csv` instead. The measured check is in [report/](../report/README.md).

## What the NH183 results show

Mundakayam to Kumily, 55.6 km at 50 km/h, with the same settings as NH744. Adding it took one block in `config.yaml` and
no code changes.

| Setting | Red | Amber | Green |
|---|---|---|---|
| **As configured** | 74% | 26% | 0% |
| Clearance 8 m, not 5 | 49% | 51% | 0% |

- **275 of the 413 red segments stay red with 8 m**, 27.5 km in 59 stretches. The other 138 need a site check first.
- **It is more winding than NH744.** 29% of points are under 100 m radius, against 21%. The tightest bend measures 16 m.
- **Bends decide almost everything here too.** Crests are the shorter limit in 3 of 556 segments.
- **Heights are less certain.** 117 of 556 segments have low confidence, because the raw and cleaned terrain differ more.
- **Not validated.** No spot on this road has been compared with Street View or a site visit yet.

## How classify.py works

`sight.py` should pass it one dict per 10 m point. The fields are listed at the top of `classify.py`.

- **Segments** are about 100 m long (`segment_length_m`). A leftover under half that length joins the last segment.
- **The worst point decides.** A segment takes the shortest sight distance and tightest radius of its points, so one bad
  point flags the whole segment. This errs towards safety but also makes terrain noise more visible.
- **Advisory speeds** appear only on `ssd_deficit` segments, rounded down to a multiple of 5 km/h.
- **Confidence** compares raw and cleaned terrain height: up to 2 m is high, up to 4 m is medium, more is low.
  These cut-offs are our own choice, not from a standard.
- **Unverified IRC values** would be listed under `limitations` in the summary. Lakshmi Nandakumar checked the current ones.
- **Recommendation.** Amber always gets a No Overtaking sign. The continuous centre line is added only below its own
  limit in IRC:35-2015, clause 4.3.4 and Table 4.1 (`line_limits` in `config.yaml`): 75 m at up to 50 km/h. That table goes by
  the speed 85% of drivers stay under. We use the design speed instead, so a road driven faster needs more line than shown.

## Road and terrain data

- **Road line:** OpenStreetMap contributors (ODbL), taken from [Overture Maps](https://docs.overturemaps.org/guides/transportation/),
  which republishes OpenStreetMap roads as files on AWS. `fetch_data.py` always uses the newest release. The road is
  saved in `routes/` and only replaced with `--refresh`.
- **Terrain:** Copernicus DEM GLO-30, from the public AWS bucket. About 80 MB for NH744, kept in `data/` and not in git.
- **Adding a road:** add a block under `routes` in `config.yaml`, then run `python -m engine.run` with its id.

`profile.py` writes `data/NH744_profile.csv`. Its columns are listed at the top of the script.

## What the NH744 profile shows

Punalur bridge to Aryankavu village, 33.2 km, from the 2026-12-16 map release.

- **Curves:** the tightest bends have a radius of 22 to 30 m, and 21% of points are under 100 m radius.
- **Design speed is 50 km/h, not 80.** In a rough estimate with 5 m clearance, about 90% of the 100 m segments
  turn red at 80 km/h, all along the road and not only in the ghat. At 50 km/h it is about 45%. OpenStreetMap lists a
  70 km/h limit. The choice is one line in `config.yaml`.
- **Smoothing matters a lot for crests**, though little for the final colours (see above). The share of points where the terrain limits sight to under 470 m is 62%
  with a 200 m window, 44% with 300 m and 37% with 400 m. Treat crest results as less certain than curve results.
- **Grades** reach 9.5%. The steepest ones may be terrain error: the height model includes trees and buildings, and
  a road cut into a slope is narrower than its 30 m pixels.
- **Curve radius depends on how carefully the road was drawn.** Half of the map points are about 34 m or more apart.

## Credits

- **Data:** © OpenStreetMap contributors (ODbL), via the Overture Maps Foundation. Copernicus DEM GLO-30, with the full
  notice in the [main README](../README.md#data-credits).
- **Standards:** IRC:73-2023 for the sight distances, IRC:35-2015 for the centre line limits.
- **Libraries:** NumPy (BSD-3-Clause), pyproj (MIT), Rasterio (BSD-3-Clause), Apache Arrow / pyarrow (Apache-2.0),
  PyYAML (MIT), jsonschema (MIT).
