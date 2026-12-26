# OvertakeSafe

**Finds the stretches of a two-lane highway where drivers cannot see far enough to overtake, before a crash happens there.**
It uses only free map and terrain data, and Indian Roads Congress (IRC) sight distances.

IIT Madras CoERS Road Safety Hackathon 2027 · Theme 01: Safer Speeds on Rural Roads and Highways

| What | Where |
|---|---|
| Demo video | [Watch on Google Drive](https://drive.google.com/file/d/1ynosxUrpcP2uIya_xopkqBQGxjPWax-M/view?usp=sharing) |
| Pitch deck | [docs/deck.pdf](docs/deck.pdf) |
| Idea document | [docs/idea.pdf](docs/idea.pdf) |
| Front page | [haridathunnithan.github.io/overtakesafe](https://haridathunnithan.github.io/overtakesafe/) |
| Live dashboard | [overtakesafe.streamlit.app](https://overtakesafe.streamlit.app) |
| Live phone page | [NH 744](https://haridathunnithan.github.io/overtakesafe/mobile/) and [NH 183](https://haridathunnithan.github.io/overtakesafe/mobile/?route=NH183) |

## 1. Theme and problem

On two-lane rural highways, drivers overtake on curves and hill crests where they cannot see far enough to finish safely.
When a vehicle comes the other way, the result is a head-on crash.

- Head-on collisions killed **28,400 people** in India in 2024, 16.0% of all road deaths.
- **70.8%** of road deaths were in rural areas.
- National Highways had 31.0% of accidents but **36.6% of deaths**.

Source: MoRTH, *Road Accidents in India 2024*. Links and page numbers are in [docs/evidence.md](docs/evidence.md).

**Road users it protects:** people in cars, buses, trucks and on two-wheelers on undivided highways, including those in the
oncoming lane who did nothing wrong. Visitors who do not know the road face added risk.

Finding every stretch where the view is too short normally takes a site survey. Blackspot lists only show places where
people have already been hurt.

## 2. Solution overview

OvertakeSafe works out how far a driver can see at every 10 m of a highway, compares that with the distance IRC requires,
and gives each 100 m segment a colour and a suggested low-cost fix.

| Colour | Meaning | Suggested fix |
|---|---|---|
| Green | Enough view to overtake | None |
| Amber | Can stop in time, but not enough view to overtake | No Overtaking sign, plus a continuous centre line where the view is below the shorter IRC:35 limit |
| Red | Not enough view to stop in time | The amber fixes with the centre line, plus an advisory speed sign, and chevrons on bends |

The results feed three tools:

- **Dashboard**, for engineers: a map with a speed slider (40 to 100 km/h), the 10 worst spots and a driver-alert simulation.
- **PDF audit report**, for road authorities such as NHAI and the state PWD: ranked spots, fixes, rough costs and limits.
- **Live phone mode**, a demo prototype: a web page that uses the phone's GPS position and speed to show the colour of the
  current stretch. It is not a certified driver-assistance system.

**What is new:** automated no-passing zones have been studied in the USA, mostly with GPS data from road agencies or survey
vehicles, and with US or user-set distances. We found no published tool that does this for Indian highways with IRC
distances, free data and a list of fixes. The earlier studies are compared in [docs/evidence.md](docs/evidence.md), section 6.

### Who would use it, and what it takes after the pilot

NHAI and the state PWD on their own highways, and road safety audit teams, as a first screening before a site visit.

- **To run it:** a laptop, an internet connection and free data. A new road needs one settings block. Run it again when the
  road or the map changes.
- **To trust it:** measure the clear view beside the road at the flagged bends, and compare a sample of segments with images.
- **To act on it:** an engineer confirms each stretch on site, then uses paint and signs that authorities already buy.
- **To show it works:** compare overtaking and speeds in flagged zones before and 3 to 6 months after treatment, and head-on
  and curve crashes after 3 years.

**Rough cost, before GST**

| What is priced | Cost per km |
|---|---:|
| 1 km of flagged road with one treated bend and no road studs | Rs 1.5 to 1.8 lakh |
| NH 744, whole route (Rs 91 lakh for 32.9 km) | Rs 2.8 lakh |
| NH 183, whole route (Rs 1.9 crore for 55.6 km) | Rs 3.4 lakh |

The rates for paint, signs and chevrons are the same. The routes cost more because they have far more bends, so far more
chevrons (about 28 per km on NH 744, against 10 in the first row), and because the audit report adds road studs. The rates come
from Chhattisgarh and Cochin Port, because we found no Kerala PWD rates. Details are in
[docs/evidence.md](docs/evidence.md), section 5, and [report/README.md](report/README.md).

## 3. How it works

1. **Get the road.** `fetch_data.py` takes the road line from OpenStreetMap (through Overture Maps) and heights from the
   Copernicus 30 m elevation model.
2. **Build a profile.** `profile.py` cleans the heights and works out the grade and curve radius every 10 m.
3. **Measure the view.** `sight.py` looks up to 700 m ahead in both directions of travel. It checks whether a crest blocks
   the line of sight, using a 0.15 m object for stopping and a 1.2 m one for overtaking as IRC does. It also checks whether
   a bend takes that line more than 5 m from the centreline. The shortest distance counts.
4. **Compare and recommend.** `classify.py` applies the rule below. The worst 10 m point decides the colour of its segment.

**The rule, at any speed v:** red if the available view is below the stopping sight distance SSD(v), amber if it is below the
overtaking sight distance OSD(v), otherwise green. The advisory speed is the highest speed whose SSD fits the view,
rounded down to a multiple of 5 km/h.

| Speed (km/h) | 40 | 50 | 60 | 80 | 100 |
|---|---:|---:|---:|---:|---:|
| SSD, to stop (m) | 45 | 60 | 80 | 130 | 180 |
| OSD, to overtake (m) | 165 | 235 | 300 | 470 | 640 |

These are from IRC:73-2023, Tables 5.2 and 5.3. Speeds in between are interpolated. Page numbers, sources and the places
where our rule interprets the codes are in [docs/standards.md](docs/standards.md).

| Folder | Contents |
|---|---|
| [`engine/`](engine/README.md) | Sight-distance engine, settings and the IRC table |
| [`dashboard/`](dashboard/README.md) | Streamlit map app and driver-alert simulation |
| [`report/`](report/README.md) | PDF audit report and Street View validation |
| [`mobile/`](mobile/README.md) | Live phone mode |
| [`index.html`](index.html), `site/` | Front page, animated: the road drawn from the results, a speed slider, a drawn driver's view of some of the worst bends, a drawing of how sight distance is measured, a simulated drive with warnings, the 10 worst spots, and the pages of the audit report. It uses the same data and status rule as the phone page. Motion helpers are described at the top of `site/motion.js` |
| [`docs/`](docs/) | Standards, evidence, idea document and pitch deck |
| `results/` | Real engine output. `clearance_8m/` is a comparison run with a wider view at bends |
| `sample_results/` | **Fake data** for development. Never shown while `results/` has a real road |

The engine writes two files per road, and every tool reads those same files. The format is in
[CONTRACT.md](CONTRACT.md). Do not change it without telling the whole team.

## 4. Setup and run

You need [Python](https://www.python.org/downloads/) **3.12 or newer**, and an internet connection for map backgrounds.
Download this repository (**Code > Download ZIP**), unzip it, and open a terminal in the folder that contains this README.

### Dashboard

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

The dashboard opens in the browser on NH 744. If it does not, go to http://localhost:8501. Choose NH 183 in the **Route**
box. Press Ctrl+C in the terminal to stop.

The install step above covers every tool here. In the commands below, replace `python` with `.venv\Scripts\python` on Windows
or `.venv/bin/python` on macOS and Linux.

### PDF audit report

Press **Make audit report (PDF)** in the dashboard sidebar, or run this. The file is saved in `report/output/`.

```
python -m report.make_report --route NH744 --data results --basemap
python -m report.make_report --route NH183 --data results --basemap
```

### Engine

The results are already in `results/`. This makes them again, repeats the comparison run with 8 m of clear view,
and checks the files. The first run downloads about 120 MB of terrain. No account or key is needed.

```
python -m engine.run NH744
python -m engine.run NH183
python -m engine.validate_contract results NH744
python -m engine.validate_contract results NH183
```

### Live phone page

On a laptop, start the server, open http://localhost:8000/mobile/ and press **Simulate**.
To use a phone's GPS, open the [online version](https://haridathunnithan.github.io/overtakesafe/mobile/) instead.
Add `?route=NH183` to either address for the other road.

```
python -m http.server 8000
```

### Tests

The last one needs [Node.js](https://nodejs.org).

```
python -m unittest engine.test_classify engine.test_profile engine.test_sight
python -m unittest discover dashboard/tests
python -m unittest report.test_report
node --test mobile/test/rules.test.mjs site/test/bend.test.mjs
```

### Add another road

Add a block with its number, start and end under `routes` in `engine/config.yaml`, then run
`python -m engine.run` with its id.

## 5. Data and licences

| Data | Used for | Licence and credit |
|---|---|---|
| [OpenStreetMap](https://www.openstreetmap.org/copyright), through [Overture Maps](https://docs.overturemaps.org/guides/transportation/) | Road line | © OpenStreetMap contributors, Open Database License (ODbL) |
| [Copernicus DEM GLO-30](https://dataspace.copernicus.eu/explore-data/data-collections/copernicus-contributing-missions/collections-description/COP-DEM) | Terrain heights | Produced using Copernicus WorldDEM-30 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018, provided under COPERNICUS by the European Union and ESA; all rights reserved |
| OpenStreetMap and [OpenTopoMap](https://opentopomap.org) tiles | Map backgrounds | © OpenStreetMap contributors (ODbL); OpenTopoMap style CC-BY-SA |
| Google Street View | Checks by eye only, viewed online and not copied here | © Google |
| IRC codes | Required distances and marking limits | Indian Roads Congress, cited in [docs/standards.md](docs/standards.md) |

### Data credits

Contains map data © OpenStreetMap contributors (ODbL). Terrain: Copernicus DEM GLO-30, with the full notice in the table above.
Every crash, cost and research source is linked in [docs/evidence.md](docs/evidence.md).

### Software credits

| Licence | Libraries |
|---|---|
| BSD | NumPy, pandas, Rasterio, contextily, ReportLab, Leaflet |
| MIT | three.js, PyYAML, jsonschema, pyproj, Plotly, Folium, streamlit-folium |
| Apache 2.0 | Streamlit, Apache Arrow (PyArrow) |
| Matplotlib licence | Matplotlib |

The typeface on the front page and dashboard is Overpass (SIL Open Font License), loaded from Google Fonts. The music in the
demo video is ["Contemplation"](https://opengameart.org/content/contemplation-0) by Joth (CC0, public domain).

### AI credit

Built by the team with help from **Claude**, an AI assistant by Anthropic. It helped write the code, and helped research, draft
and check the documents, including this README. It also did all the Street View checks so far, as marked in
[report/validation.csv](report/validation.csv). The sight distances themselves come from the engine's geometry and the IRC
table, not from an AI model. The team is responsible for everything here.

## 6. Results

**Two hill highways in Kerala, 88.5 km in total, at a design speed of 50 km/h.** No segment had enough view to overtake, and
93 separate spots had too short a view to stop.

| Result | NH 744, Punalur to Aryankavu | NH 183, Mundakayam to Kumily |
|---|---:|---:|
| Length analysed | 32.9 km | 55.6 km |
| Red: too short a view to stop in time | 18.2 km (55.3%) | 41.3 km (74.3%) |
| Amber: too short a view to overtake | 14.7 km (44.7%) | 14.3 km (25.7%) |
| Green: enough view to overtake | 0 km | 0 km |
| Separate red spots, each with an advisory speed | 36 | 57 |
| **Still red with a wider view at bends (firmest findings)** | **11.1 km in 33 stretches** | **27.5 km in 59 stretches** |

- **Firmest findings** stay red even if drivers can see 8 m to the side of the centreline instead of 5 m. They are not
  certain: one is a known false alarm (see Validation). The other red stretches depend on the narrower view, so check
  those on site first.
- Bends set the limit almost everywhere. A crest was the shorter limit in 10 of 329 segments on NH 744 and 3 of 556 on NH 183.
- NH 183 was added with one block of settings and no code changes.
- Distances (km) run from the start of each study route, not from the official kilometre stones.

**Why nothing is green:** IRC:52-2019 says full overtaking sight distance is largely not feasible on hill roads, so long
amber stretches are expected there. The more useful finding is where the road is red, and at which speeds.

| Share of the road that is red at | 40 km/h | 50 km/h | 60 km/h | 80 km/h |
|---|---:|---:|---:|---:|
| NH 744 | 32.5% | 55.3% | 81.8% | 96.4% |
| NH 183 | 47.7% | 74.3% | 91.0% | 98.4% |

### Validation

**We do not have an accuracy figure yet.** The checks so far used Street View, not a site visit.

**NH 744, the 10 worst spots.** Claude, an AI, looked at these by eye in Google Street View, on blurry, undated images. Nothing was
measured, and the worst 10 are not a random sample. All 10 are real bends.

| What it saw | Spots | Where (km) |
|---|---:|---|
| View clearly blocked | 7 | 1.6, 2.6, 3.3, 3.6, 5.6, 19.1, 21.9 |
| Partly open | 1 | 19.7 |
| Unclear | 1 | 18.1 |
| **Open, so a false alarm** | 1 | 17.7 |

**NH 744, the measured check: not done by a person yet.** Claude read all 35 chosen segments in Street View and marked 34 as
matching. For 17 of them it had already seen the predictions, and its distances can be off by about a quarter. No person has
checked any of the 35, so we do not count this as validation. The rows are in
[report/validation.csv](report/validation.csv) and the method is in [report/README.md](report/README.md).

**NH 183: not checked at all.**

### Where it fails

**Hard conditions**

- **Night:** not modelled. We do not check how far headlights reach, so a driver at night may see less than we say.
- **Rain and fog:** not modelled. We use IRC's standard braking values in all weather. Heavy rain or fog can shorten the
  view, and a slippery road can lengthen the stopping distance, so an advisory speed may still be too fast.
- **Rural and forest roads:** the map can be coarse. The typical gap between map points is 19 m on NH 744 and
  15 m on NH 183, but some gaps are much longer, which can distort a bend. The
  terrain heights include trees. Phone mode also needs a good GPS signal, which hills and forest can weaken.

**Our assumptions and data**

- **Open ground beside a bend can cause a false alarm.** Km 17.7 on NH 744 is one: we calculated a 22 m view, but the ground
  beside the bend is open. It stays red even with 8 m of clear view.
- **The clear space beside the road is assumed, not measured.** We use 5 m from the centreline everywhere, and the
  result depends heavily on it. With 3 m, 85% of NH 744 and 91% of NH 183 is red. With 8 m, 34% and 49% is.
- **Trees, walls, buildings, parked vehicles, traffic and road works are not modelled.** The real view can be shorter than we say.
- **Small crests are missed.** The terrain model has a 30 m grid. The confidence rating covers terrain height only, not
  bends. It is low for 97 of 329 segments on NH 744 and 117 of 556 on NH 183.
- **One design speed is used for each whole road.** IRC supports 50 km/h for the ghat sections. Using it elsewhere is our assumption.
- **Each segment has one stored distance.** Where a low object limits the view over a crest, its shorter distance is used for
  overtaking too. Some segments that should be green can therefore show as amber.
- **Only two roads have been analysed, both in Kerala's hills.** Flat roads are untested.
- **Phone mode has not been tested on a real road,** only with simulated drives and a browser's fake GPS.

This is a screening tool. An engineer must check each flagged stretch on site before anything is painted or installed.

## 7. Demo and pitch links

- Demo video: https://drive.google.com/file/d/1ynosxUrpcP2uIya_xopkqBQGxjPWax-M/view?usp=sharing
- Pitch deck: [docs/deck.pdf](docs/deck.pdf)
- Idea document: [docs/idea.pdf](docs/idea.pdf)
- Front page: https://haridathunnithan.github.io/overtakesafe/ links to everything below.
- Live dashboard: https://overtakesafe.streamlit.app. If it is asleep, press the button on the page to wake it and wait a minute.
- Live phone mode: https://haridathunnithan.github.io/overtakesafe/mobile/ for NH 744, or
  [NH 183](https://haridathunnithan.github.io/overtakesafe/mobile/?route=NH183). Press **Simulate** to try it without driving. On
  the road, only a passenger should use it.

Section 4 has the command to run each tool from this repository.

## 8. Team

| Member | Planned role |
|---|---|
| Hari | Engine: sight-distance calculation and data format |
| Gokul | Dashboard: map, speed slider and driver alert |
| Lakshmi Nandana | Report: PDF audit report and road checks |
| Lakshmi Nandakumar | Research: IRC standards, evidence, idea document and deck |
