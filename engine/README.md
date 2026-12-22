# Engine

The sight-distance engine. Owner: Hari.

| File | State | Purpose |
|---|---|---|
| `config.yaml` | ready | Design speed, heights, clearance |
| `irc_table.json` | ready, values unverified | Required SSD and OSD by speed. The only place these values live |
| `validate_contract.py` | ready | Checks a pair of output files against the contract |
| `make_sample.py` | ready | Regenerates the fake files in `sample_results/` |
| `fetch_data.py`, `profile.py` | planned | Download road and terrain, build the 10 m profile |
| `classify.py` | ready, waiting for `sight.py` | Status, advisory speed and advice per segment. Writes the contract files |
| `test_classify.py` | ready | Tests for the rules and the written files, on made-up roads |
| `sight.py`, `run.py` | not started | Sight distance, one-command run |

```
pip install -r engine/requirements.txt
python -m unittest engine.test_classify
python -m engine.make_sample
python -m engine.validate_contract sample_results NH744
```

Run these from the repo root with `python -m engine.<name>`. The planned `profile.py` shares its name with a
Python built-in module, so running `python engine/<name>.py` can break other libraries.

## How classify.py works

`sight.py` should pass it one dict per 10 m point. The fields are listed at the top of `classify.py`.

- **Segments** are about 100 m long (`segment_length_m`). A leftover under half that length joins the last segment.
- **The worst point decides.** A segment takes the shortest sight distance and tightest radius of its points, so one bad
  point flags the whole segment. This errs towards safety but also makes terrain noise more visible.
- **Advisory speeds** appear only on `ssd_deficit` segments, rounded down to a multiple of 5 km/h.
- **Confidence** compares raw and cleaned terrain height: up to 2 m is high, up to 4 m is medium, more is low.
  These cut-offs are our own choice, not from a standard.
- **Unverified IRC values** are listed under `limitations` in the summary until `values_verified` is `true`.
