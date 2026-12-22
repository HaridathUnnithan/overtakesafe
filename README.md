# OvertakeSafe

OvertakeSafe finds stretches of two-lane rural highway where a driver cannot see far enough to overtake safely.
It estimates the available sight distance along a road from free map and terrain data, compares it with the
sight distances required by Indian road standards (IRC), and suggests the cheapest fix.

Built for the IIT Madras CoERS Road Safety Hackathon 2027, Theme 01: Safer Speeds on Rural Roads and Highways.
Built by the team with help from Claude (Anthropic).

> **Status:** `results/` has a first real run for NH 744, not yet validated against the real road.
> Everything in `sample_results/` is fake data for developing against.

## Who owns what

Each person only changes their own folder.

| Folder | Owner | Contents |
|---|---|---|
| `engine/` | Hari | Sight-distance engine, config, contract checker |
| `dashboard/` | Gokul | Streamlit map app and driver-alert mode |
| `report/` | Lakshmi Nandana | PDF audit report and validation |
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

Run the engine and check its output (Python 3.12 or newer):

```
pip install -r engine/requirements.txt
python -m engine.run NH744
python -m engine.validate_contract results NH744
```

## Data credits

- Road data: © OpenStreetMap contributors, available under the Open Database License (ODbL), via the Overture Maps Foundation.
- Terrain data: Copernicus DEM GLO-30. Produced using Copernicus WorldDEM-30 © DLR e.V. 2010-2014 and
  © Airbus Defence and Space GmbH 2014-2018, provided under COPERNICUS by the European Union and ESA; all rights reserved.
