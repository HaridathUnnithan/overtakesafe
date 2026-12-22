# Engine

The sight-distance engine. Owner: Hari.

| File | State | Purpose |
|---|---|---|
| `config.yaml` | ready | Design speed, heights, clearance |
| `irc_table.json` | ready, values unverified | Required SSD and OSD by speed. The only place these values live |
| `validate_contract.py` | ready | Checks a pair of output files against the contract |
| `make_sample.py` | ready | Regenerates the fake files in `sample_results/` |
| `fetch_data.py`, `profile.py` | planned | Download road and terrain, build the 10 m profile |
| `sight.py`, `classify.py`, `run.py` | not started | Sight distance, status, one-command run |

```
pip install -r engine/requirements.txt
python -m engine.make_sample
python -m engine.validate_contract sample_results NH744
```

Run these from the repo root with `python -m engine.<name>`. The planned `profile.py` shares its name with a
Python built-in module, so running `python engine/<name>.py` can break other libraries.
