# OvertakeSafe

OvertakeSafe finds stretches of two-lane rural highway where a driver cannot see far enough to overtake safely.
It estimates the available sight distance along a road from free map and terrain data, compares it with the
sight distances required by Indian road standards (IRC), and suggests the cheapest fix.

Built for the IIT Madras CoERS Road Safety Hackathon 2027, Theme 01: Safer Speeds on Rural Roads and Highways.

> **Status:** the engine is partly built and has no results yet. Everything in `sample_results/` is fake data for developing against.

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

Point your code at `sample_results/` now. Switch the folder to `results/` when real output exists.

```python
import json
with open("sample_results/NH744_segments.geojson", encoding="utf-8") as f:
    segments = json.load(f)["features"]
```

Check any pair of files (Python 3.12 or newer):

```
pip install -r engine/requirements.txt
python -m engine.validate_contract sample_results NH744
```

## Data credits

- Road data: © OpenStreetMap contributors, available under the Open Database License (ODbL), via the Overture Maps Foundation.
- Terrain data: Copernicus DEM GLO-30. Produced using Copernicus WorldDEM-30 © DLR e.V. 2010-2014 and
  © Airbus Defence and Space GmbH 2014-2018, provided under COPERNICUS by the European Union and ESA; all rights reserved.
