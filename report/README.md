# Report

PDF audit report and Street View validation. Owner: Lakshmi Nandana.

| File | What it does |
|---|---|
| `make_report.py` | Turns one route's results into a PDF for PWD/NHAI |
| `validation.py` | Makes the checking sheet, then works out the match % |
| `validation.csv` | The sheet to fill in (made from the real NH744 results, not filled in yet) |
| `unit_costs.csv` | Rates behind the rough costs. Edit these when you have PWD rates |
| `clearance_runs.csv` | Red length from engine runs with 3, 5 and 8 m of clear view. Left out of the PDF if it no longer fits the results |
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
python -m report.validation make --route NH744 --data results
python -m report.make_report --route NH744 --data results --basemap --validation report/validation.csv
```

The files are checked with `engine/validate_contract.py`, and the script stops if they break
[CONTRACT.md](../CONTRACT.md). It then compares them with `engine/irc_table.json`. If the table was
corrected after the results were made, or its values are unverified, the PDF says so under
Limitations.

## Check segments in Google Street View

Allow about 3 minutes per segment. Use a laptop.

1. **Make the sheet.** Run the `validation.py make` command above. It picks 25 flagged and 10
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
8. **Fill in what you saw**, `yes` or `no`: `curve_or_crest_visible`, `double_yellow_line`,
   `warning_sign`.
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

- Give the count as well as the percentage, for example "28 of 33 (85%)", and the split by colour.
- The sheet has fixed numbers of flagged and OK segments, so the match % describes this sample. It
  is not the accuracy over the whole route.
- The Street View camera sits higher than a driver's eyes, so it sees further over hilltops.
- Images can be years old. Lines and signs may have changed since.

- NH744 has only one "overtake_ok" segment at 50 km/h. The sheet can test whether red bends really are
  blind and whether amber ones are better. It cannot show how often a green is right.

## Clearance runs

`clearance_runs.csv` is made by hand. For each value, change `lateral_clearance_m` in a scratch copy of
`engine/config.yaml`, run `python -m engine.run NH744 --out <scratch folder>`, and add up the length of
the `ssd_deficit` segments. Do this again whenever the results change.

## Cost basis

Rates come from the Chhattisgarh PWD Schedule of Rates 2026 and a Cochin Port bill of quantities, as in
[docs/evidence.md](../docs/evidence.md), section 5. No Kerala PWD rates were found. Quantities (line width,
stud, sign and chevron spacing) are constants at the top of `make_report.py`, with the IRC clause where
there is one.

## Credits

Road data (c) OpenStreetMap contributors (ODbL). Terrain: Copernicus DEM GLO-30. Base map tiles:
OpenStreetMap. Standards: IRC:73-2023, IRC:35-2015 and IRC:52-2019. Software: ReportLab, Matplotlib, contextily.
