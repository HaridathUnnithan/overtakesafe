# OvertakeSafe

OvertakeSafe finds stretches of two-lane rural highway where a driver cannot see far enough to overtake safely.
It estimates the available sight distance along a road from free map and terrain data, compares it with the
sight distances required by Indian road standards (IRC), and suggests the cheapest fix.

Built for the IIT Madras CoERS Road Safety Hackathon 2027, Theme 01: Safer Speeds on Rural Roads and Highways.
Built by the team with help from Claude (Anthropic).

## Links

| What | Where |
|---|---|
| Demo video | Link to be added |
| Pitch deck | [docs/deck.pdf](docs/deck.pdf) |
| Idea document | [docs/idea.pdf](docs/idea.pdf) |
| Live phone page | [NH 744](https://haridathunnithan.github.io/overtakesafe/mobile/) and [NH 183](https://haridathunnithan.github.io/overtakesafe/mobile/?route=NH183) |

## The problem

On two-lane highways, drivers overtake near bends and hill crests where they cannot see far enough to finish safely.
Finding every such stretch normally takes a site survey, so many have no marking, sign or advisory speed.

## How it works

1. **Read the road.** The road line comes from OpenStreetMap and its heights from the Copernicus 30 m terrain model.
2. **Measure the view.** Every 10 m, the engine works out how far a driver can see over crests and around bends, in both directions.
3. **Compare with IRC.** At 50 km/h, IRC:73-2023 needs 60 m to stop and 235 m to overtake.
4. **Flag and fix.** Each 100 m segment gets a colour and a suggested fix.

| Colour | Meaning |
|---|---|
| Green | The driver can see far enough to overtake |
| Amber | Far enough to stop, but not to overtake |
| Red | Not far enough even to stop at the design speed |

The results appear in a map dashboard, a PDF audit report and a live phone page.

## Results

Both roads are in Kerala and were run at 50 km/h with a clear view of 5 m to the side of the centreline.

| Road | Length | Unsafe to overtake | Red | Amber | Green | Red spots | Validated? |
|---|---|---|---|---|---|---|---|
| NH 744 Punalur–Aryankavu | 32.9 km | 100% | 18.2 km (55%) | 14.7 km (45%) | 0 km | 36 | Not yet, see below |
| NH 183 Mundakayam–Kumily | 55.6 km | 100% | 41.3 km (74%) | 14.3 km (26%) | 0 km | 57 | **Not validated** |

"Unsafe to overtake" is amber and red together. Neighbouring red segments count as one spot.

**The 5 m clear view is an assumption, and it changes the results a lot.** We ran both roads again with 8 m to compare:

| Road | Red with 5 m (main result) | Red with 8 m | Red segments that stay red with 8 m |
|---|---|---|---|
| NH 744 | 18.2 km (55%) | 11.1 km (34%) | 111 of 182 |
| NH 183 | 41.3 km (74%) | 27.5 km (49%) | 275 of 413 |

The segments that stay red are the firmest findings, though not certain ones. The others should be checked on site first.

### Checked against the real road

**NH 744.** From the results file:

> The measured check in report/validation.csv is not finished, so no segments are counted here. The team also looked at the 10 worst spots by eye in Google Street View, on blurry, undated images. They are the worst 10, not a random sample, so this is not an accuracy figure. All 10 are real bends. The view is clearly blocked at 7 (km 1.6, 2.6, 3.3, 3.6, 5.6, 19.1 and 21.9), partly open at km 19.7, unclear at km 18.1 and open at km 17.7, which is a false alarm.

**NH 183.** Nobody has compared this road with Street View or visited the site yet.

## Where it fails

This is a screening tool. An engineer must check each stretch on site before anything is painted or installed.

- **Open ground beside a bend.** The engine assumes the view is blocked 5 m from the centreline everywhere, so it can
  flag a bend that is really open. Km 17.7 on NH 744 is a false alarm of this kind, and it stays red even with 8 m.
- **Trees, walls and buildings** are not modelled. Where they stand closer than 5 m, the real view is shorter than we say.
- **Small crests.** The 30 m terrain model misses them, and its heights include trees and buildings.
- **Night and rain** are not modelled. The results assume daylight, clear weather and a dry road, and the real view can be shorter.
- **Rural roads drawn roughly in OpenStreetMap.** Bends are only as accurate as the map line.
- **Speed.** 50 km/h for the whole stretch is our assumption. IRC supports it for the ghat sections.
- **Traffic, parked vehicles and road works** are not known to any part of the tool.
- **The phone page and driver alert** are demonstrations, not certified driver aids. The phone page has not been tested on a real road.

More detail is in [engine/README.md](engine/README.md) and [report/README.md](report/README.md).

## Run the dashboard

You need [Python](https://www.python.org/downloads/) 3.12 or newer and an internet connection for the map background.
Download this repository (**Code > Download ZIP**), unzip it, and open a terminal in the folder that contains this README.

**Windows:**

```
py -m venv .venv
.venv\Scripts\python -m pip install -r dashboard/requirements.txt -r report/requirements.txt
.venv\Scripts\python -m streamlit run dashboard/app.py
```

**macOS or Linux:**

```
python3 -m venv .venv
.venv/bin/python -m pip install -r dashboard/requirements.txt -r report/requirements.txt
.venv/bin/python -m streamlit run dashboard/app.py
```

The dashboard opens in the browser on NH 744. If it does not, go to http://localhost:8501. Choose NH 183 in the
**Route** box. **Make audit report (PDF)** in the sidebar makes the report. Press Ctrl+C in the terminal to stop.

Everything in `sample_results/` is fake data for testing and is never shown while `results/` has a real route.

## Who owns what

Each person only changes their own folder.

| Folder | Owner | Contents |
|---|---|---|
| `engine/` | Hari | Sight-distance engine, config, contract checker |
| `dashboard/` | Gokul | Streamlit map app and driver-alert mode |
| `report/` | Lakshmi Nandana | PDF audit report and validation |
| `mobile/` | Lakshmi Nandana | Live phone page |
| `docs/` | Lakshmi Nandakumar | Standards, evidence, idea document, deck |
| `results/` | written by the engine | Real output. Do not edit by hand |
| `sample_results/` | Hari | Fake output in the same format |

## The data contract

The engine writes two files per route, and the dashboard and report read them:
`<route_id>_segments.geojson` and `<route_id>_summary.json`.
Field meanings are in [CONTRACT.md](CONTRACT.md). Do not change the format without telling the whole team.

Real output is in `results/`, with a comparison run for a wider view in `results/clearance_8m/`. `sample_results/` has fake files in the same format.

```python
import json
with open("results/NH744_segments.geojson", encoding="utf-8") as f:
    segments = json.load(f)["features"]
```

## Run the engine

This makes the files in `results/` again and checks them (Python 3.12 or newer):

```
pip install -r engine/requirements.txt
python -m engine.run NH744
python -m engine.validate_contract results NH744
```

## Data credits

- Road data: © OpenStreetMap contributors, available under the Open Database License (ODbL), via the Overture Maps Foundation.
- Terrain data: Copernicus DEM GLO-30. Produced using Copernicus WorldDEM-30 © DLR e.V. 2010-2014 and
  © Airbus Defence and Space GmbH 2014-2018, provided under COPERNICUS by the European Union and ESA; all rights reserved.
- Standards: IRC:73-2023, IRC:35-2015 and IRC:52-2019. Crash and cost sources are in [docs/evidence.md](docs/evidence.md).
- Software: Streamlit, pandas, Plotly, folium, streamlit-folium and Leaflet, plus the libraries listed in
  [engine/README.md](engine/README.md#credits) and [report/README.md](report/README.md#credits).
