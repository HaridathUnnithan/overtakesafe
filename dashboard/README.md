# OvertakeSafe dashboard

Streamlit app that shows where overtaking is unsafe on a two-lane highway.

## Run it

From the repo root, with Python 3.12 or newer:

```bash
python -m venv .venv
.venv\Scripts\activate            # Windows
# source .venv/bin/activate       # macOS / Linux
pip install -r dashboard/requirements.txt
streamlit run dashboard/app.py
```

The map needs an internet connection for its background tiles and map library.

## Where the data comes from

The app loads every `<route_id>_summary.json` with its `<route_id>_segments.geojson`:

- If `results/` has any route, only `results/` is shown.
- Otherwise it shows `sample_results/`, with a "Sample data" banner on every page.

It opens on NH 744 if that route is there (`FIRST_ROUTE` in `routes.py`). Pick another in the **Route** box.

A new engine run appears after a browser refresh. A file that breaks the team contract is
skipped with a message saying what is wrong, and the other routes still load.

`python dashboard/make_sample_routes.py` rewrites the three fake routes (`NH744SAMPLE`,
`NH183SAMPLE`, `NH85SAMPLE`). Their shapes and values are invented and do not follow the
real highways. Do not quote them as findings.

## Pages

- **Overview**: the coloured map with the headline numbers, the share of each colour, the three shortest views and the low-cost fixes.
- **Map**: segments coloured by status at the speed set on the slider (40 to 100 km/h, starting at design speed). Click one for sight distances, curve radius, grade, recommendation and confidence, with its road profile below the map.
- **Worst 10 spots**: ranked by overtaking sight distance needed minus available, as cards or a table. A segment within
  300 m of a worse one counts as the same spot. The details show what slowing to the advisory speed changes. It opens on
  the worst spot that is not a likely false alarm.
- **Driver alert**: a car drives the route and gets banners, and optional spoken alerts, for no-overtaking zones
  and slow-downs. It counts down to the next red stretch from 300 m, which is our own choice and not an IRC value
  (`COUNTDOWN_M` in `alerts.py`). Buttons jump to the shortest views. A simulation, not a navigation aid.
- **Method and credits**: assumptions, limitations and checks from the route's summary file, plus credits.

The road profile is an estimate. The contract has no elevation field, so heights are added up from `grade_pct`.

The slider uses the shared rule in [CONTRACT.md](../CONTRACT.md) with the table in `engine/irc_table.json`, interpolating between rows.
Without that file it uses a backup copy in `speed_rule.py`, and the page says so. It also says when the table is marked as
not verified. The other pages show the engine's own results at design speed.

| Status | Colour | Meaning |
|---|---|---|
| `overtake_ok` | green | The driver can see far enough to overtake |
| `no_overtaking` | amber | Can stop in time, but cannot see far enough to overtake |
| `ssd_deficit` | red | Cannot see far enough to stop at design speed |

## Audit report button

The sidebar shows **Make audit report (PDF)** when `report/make_report.py` exists, and hides it otherwise.
`dashboard/requirements.txt` installs that folder's packages too. The button runs

```bash
python -m report.make_report --route <route_id> --data <results or sample_results> --out <temporary file>
```

For real results it adds `--basemap`. It leaves out `--validation`, so for the final report with Street View checks use the command in
[report/README.md](../report/README.md).

## Filming the driver alert

Tick **Voice alerts**, press **Skip to next slow-down**, then **Play**. Pace 1× is real driving speed.
Speech uses the browser's own voices, so check the sound on the computer you record with.

## Put it online (Streamlit Community Cloud)

Deploy `dashboard/app.py` with Python 3.12 from a repository you own. Collaborators cannot deploy someone else's
repository, so fork it first. The dark theme is in `.streamlit/config.toml` at the repo root, because the host only reads it there.
After a change to `main`, press **Sync fork** on GitHub. The app goes to sleep after 12 hours without visitors, and any
visitor can wake it with one button.

## Files

- `routes.py`: finds, reads and checks route files
- `speed_rule.py`: the shared status rule, the sight-distance table and advisory speeds
- `alerts.py`: groups segments into the zones the driver alert announces
- `audit_report.py`: runs `report/make_report.py`
- `ui.py`: route picker, page header, shared formatting
- `views/`: one file per page
- `tests/`: `python -m unittest discover dashboard/tests`

## Credits

Map data © OpenStreetMap contributors (ODbL). Terrain map style © OpenTopoMap (CC-BY-SA).
Built with Streamlit, Folium / Leaflet, streamlit-folium, Plotly, pandas and NumPy.
