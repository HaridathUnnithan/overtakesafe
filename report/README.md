# Report

PDF audit report and Street View validation. Owner: Lakshmi Nandana.

| File | What it does |
|---|---|
| `make_report.py` | Turns one route's results into a PDF for PWD/NHAI |
| `validation.py` | Makes the checking sheet, then works out the match % |
| `validation.csv` | The 35 chosen NH744 segments. `checked_by` says who did each one, `saw_prediction` whether they already knew our answer |
| `pdf/` | The finished PDFs for NH744 and NH183 |
| `worst_ten_check.csv` | A quick look by Claude (AI) at the ten worst NH744 spots, by eye. Not part of the match % |
| `unit_costs.csv` | Rates behind the rough costs. Edit these when you have PWD rates |
| `clearance_runs.csv` | Red length from an extra engine run with 3 m of clear view. The 8 m figure comes from `results/<route>_clearance.csv`. Either is left out of the PDF if it no longer fits the results |
| `route_data.py` | Shared loading and segment helpers |

## Run it

From the repository root:

```
pip install -r report/requirements.txt
python -m report.make_report --route NH744 --data sample_results
```

The PDF goes to `report/output/NH744_audit.pdf`. Anything read from `sample_results/` gets a red
SAMPLE DATA banner on every page.

With real results (`--basemap` adds map tiles and needs internet):

```
python -m report.validation refresh --route NH744 --data results
python -m report.make_report --route NH744 --data results --basemap
```

`refresh` puts the newest predictions into the sheet after an engine run and keeps every answer. The PDF
picks up `validation.csv` and `worst_ten_check.csv` by itself.

**Finished PDFs** go in `report/pdf/`, one per route, so they can be opened from the repository.
`report/output/` is for trial runs and git ignores it. After the results or the sheet change, make them again:

```
python -m report.make_report --route NH744 --data results --basemap --out report/pdf/NH744_audit.pdf
python -m report.make_report --route NH183 --data results --basemap --out report/pdf/NH183_audit.pdf
```

The files are checked with `engine/validate_contract.py`, and the script stops if they break
[CONTRACT.md](../CONTRACT.md). It then compares them with `engine/irc_table.json`. If the table was
corrected after the results were made, or its values are unverified, the PDF says so under
Limitations.

## Check segments in Google Street View

Allow about 3 minutes per segment. Use a laptop.

1. **Make the sheet.** Already done for NH744. For a new route run
   `python -m report.validation make --route <route> --data results --sheet <file>`. It picks 25 flagged and 10
   "overtake_ok" segments at random, spread along the route. If there are too few "overtake_ok" ones, it
   adds the amber segments with the longest view and says so in `notes`. Do not swap in easier ones.
2. **Open it** in Google Sheets (File > Import) and hide `predicted_status` and `available_sd_m`,
   so the prediction does not influence you.
3. **Open `street_view_forward`.** It drops you at the segment, facing along the road. Check that
   you are on the highway and not a side road. If you see a map or another road, open Google Maps,
   search `lat, lon`, and drag the yellow person onto the blue line nearest the pin.
4. **Write the image date** (shown on the Street View screen) in `imagery_date` and `Google` in
   `source`.
5. **Find where the road disappears** ahead, behind a bend, hilltop, bank or trees. Note a landmark
   there. If the road runs clear for longer than
   `required_osd_m`, just write that number as the distance.
6. **Measure it.** Click forward along the road until you reach the landmark. In Google Maps
   (map view), right-click the start point > Measure distance, then click along the road to the
   landmark. Write the metres in `visible_forward_m`.
7. **Open `street_view_backward`** and repeat for `visible_backward_m`.
8. **Fill in what you saw**, `yes` or `no`: `curve_or_crest_visible`, `continuous_centre_line`,
   `warning_sign`. Write your name in `checked_by`,
   and `yes` or `no` in `saw_prediction`.
9. **Fill in `match`** using the smaller of your two distances:

   | Prediction | Write `yes` if the smaller distance is |
   |---|---|
   | `ssd_deficit` | less than `required_ssd_m` |
   | `no_overtaking` | between `required_ssd_m` and `required_osd_m` |
   | `overtake_ok` | `required_osd_m` or more |

   Within 15% of a limit also counts as `yes`. Otherwise write `no` and say why in `notes`. Write
   `unclear` if there is no imagery or it is too blurred. Unhide the prediction for this step only.
10. **Save** as CSV over `report/validation.csv`, then run `python -m report.validation score`.

Judge `match` on what the driver can see, not on the paint. A blind bend with no yellow line is a
correct prediction, and also a finding worth showing: a dangerous place that is not marked.

**No Street View there?** Try the same coordinates at mapillary.com/app and write `Mapillary` in
`source`.

### What to say about the result

- Give the count, for example "28 of 33", and the split by colour. Say who checked.
- The sheet has fixed numbers of flagged and OK segments, so the match % describes this sample. It
  is not the accuracy over the whole route.
- The Street View camera sits higher than a driver's eyes, so it sees further over hilltops.
- Images can be years old. Lines and signs may have changed since.

- NH744 has no "overtake_ok" segments at 50 km/h. The sheet can test whether red bends really are
  blind and whether amber ones are better. It cannot show how often a green is right.

### How the AI-checked rows were done

Rows with `Claude (AI)` in `checked_by` were read from Google Street View pictures. The distance is where the
road disappears, worked out from the compass direction of camera positions further along the road, and from
the size of vehicles where the view was long. Expect errors of about a quarter. Distances for long amber views are the roughest.

All 35 rows were done this way, so no person has checked them. The result is 34 of 35: 11 of 12 red and 23 of 23
amber. The miss is NH744_0287 (km 28.8), marked red but with about 70 m in view.

- **It leans on the 15% allowance.** Without it, 7 of the 12 reds match, because 5 have 60 to 70 m in view
  and the limit is 60 m.
- **18 rows have `no` in `saw_prediction`: 17 of 18 match.** The prediction for the spot was not opened, but the
  checker knew the route totals, that the first 17 had matched, and the match rule.
- **For the other 17, the predictions had been seen.** All 17 match.
- **Amber is easy to match,** because it covers about 51 to 270 m.

Quote the count with these limits, not a percentage, and have a person repeat some rows.

### The ten worst spots

`worst_ten_check.csv` holds what the team saw by eye in blurry, undated images: 7 clearly blocked, 1 partly
open (km 19.7), 1 unclear (km 18.1) and 1 open (km 17.7, a false alarm). Nothing was measured. A spot marked
`open` is shown as a likely false alarm in the PDF and left out of the ten-spot cost.

## Clearance runs

The engine compares 5 m with 8 m on every run. The 3 m rows in `clearance_runs.csv` are made by hand: set
`compare_clearance_m: 3` in a scratch copy of the repository, run `python -m engine.run NH744 --out <scratch
folder>`, and add up the red length in the `status_3m` column. Do this again whenever the results change.

## Cost basis

Rates come from the Chhattisgarh PWD Schedule of Rates 2026 and a Cochin Port bill of quantities, as in
[docs/evidence.md](../docs/evidence.md), section 5. No Kerala PWD rates were found. Quantities (line width,
stud, sign and chevron spacing) are constants at the top of `make_report.py`, with the IRC clause where
there is one.

**Why the PDF shows about Rs 2.8 lakh per km and docs/evidence.md Rs 1.5 to 1.8 lakh.** The rates are the same.
The document prices 1 km with one treated bend (10 chevrons) and no road studs. NH744 has far more bends: the
PDF counts 920 chevrons on 32.9 km, about 28 per km. It also adds a stud every 6 m, about Rs 0.3 lakh per km.
Use the document's figure only for a road with about one bend per km.

## Credits

Road data (c) OpenStreetMap contributors (ODbL). Terrain: Copernicus DEM GLO-30. Base map tiles:
OpenStreetMap. Standards: IRC:73-2023, IRC:35-2015 and IRC:52-2019. Software: ReportLab, Matplotlib, contextily.
