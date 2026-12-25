# mobile/: live phone mode

A web page that shows, at **your** speed, whether the stretch you are on is green, amber or red.
It reads `<route>_segments.geojson` and `engine/irc_table.json`, and works out every colour in the browser.

## Try it on a laptop

From the repository root (opening the file directly will not work):

```
python -m http.server 8000
```

Open http://localhost:8000/mobile/ and press **Simulate**. While it drives, move the speed slider: the banner
and the whole route recolour. Drag the position slider to jump to a spot, and use 3× or 10× to replay faster.

| Add to the address | Effect |
|---|---|
| `?route=NH744` | Which route to load (NH744 is the default). The buttons at the top set this |
| `?data=sample_results` | Force a folder. Otherwise `results/` is used, then `sample_results/` |
| `?speed=80` | GPS mode only: pretend to drive at this speed |

A **FAKE SAMPLE DATA** badge shows whenever the data came from `sample_results/`. A **NOT VALIDATED** badge shows when
the route's summary file says so, as it does for NH 183.

## Test GPS without travelling

1. Open `http://localhost:8000/mobile/?speed=80` in Chrome and press F12.
2. Press Ctrl+Shift+P, type `sensors`, and choose **Show Sensors**.
3. Under Location choose **Other...** and enter `9.00925` and `76.97354` (red at 80 km/h on NH 744), or any
   point on the route.
   If there is an Accuracy box, enter `10`. Above 50 m the page says "Weak GPS signal".
4. Press **Use GPS** and allow location.

`?speed=80` is needed because a typed location does not move, so its speed is unknown or zero.

## Put it online (GitHub Pages)

Phones only share GPS with `https` pages, so the phone needs this link.

1. In the repository on GitHub: **Settings > Pages**.
2. Source: **Deploy from a branch**. Branch: `main`, folder: `/ (root)`. Save.
3. After a minute or two, open `https://haridathunnithan.github.io/overtakesafe/mobile/`.

Choose the root folder, not `/docs`, because the page reads `engine/` and `results/` too.

## How it decides

- **Colour:** the shared rule in [CONTRACT.md](../CONTRACT.md), using the highest speed of the last 2 seconds.
- **Speed:** the phone's own GPS speed, or distance over time if the phone gives none. Until it is known, the
  route's design speed is assumed.
- **"No overtaking for next ___ m":** distance to the next green stretch, through any red in between. Beyond 2 km
  the banner and voice say "No overtaking here" instead.
- **"Sharp bend in ___ m":** a countdown on a red banner when a red stretch starts within 300 m. That distance is our own
  choice, not an IRC value. Between 300 m and 1 km it is a line on the amber banner instead.
- **"Slow to ___":** highest speed whose stopping distance fits, in steps of 5 km/h. Same answer as
  `engine/classify.py`, also below 40 km/h.
- **Above the table's last row** the last slope continues. **Below its first overtaking distance** that distance
  still applies. Rows without `osd_m` are accepted.
- **Grey banner, no advice:** more than 40 m from the route, position worse than 50 m, or no position for 10 seconds
  while moving.
- **Voice** speaks when amber or red begins, and again inside red when the speed to slow to
  drops by 10 km/h or more.

The banner wording is at the top of `app.js`.

## Tests

```
node --test mobile/test/rules.test.mjs
```

These also check that every segment in `results/` and `sample_results/` gets the same status and advisory speed here as in the file.

## Limits

- It knows the road's shape only. It cannot see traffic, trees, buildings, parked vehicles or roadworks.
- One sight distance is stored per segment, so both directions of travel get the same answer.
- The page needs internet to open. After that the banner works without signal, but map tiles may not load.
- Simulated drives and a browser's fake GPS were tested. It has not been tested on a real road.
- On NH 744 nothing is green at 50 km/h or more. To see green, simulate at 40 km/h near km 13.3.

## Credits

[Leaflet](https://leafletjs.com) 1.9.4 (BSD-2-Clause, copy in `vendor/leaflet/`). Map and road data
© OpenStreetMap contributors (ODbL), road line via Overture Maps. Terrain: Copernicus DEM GLO-30.
