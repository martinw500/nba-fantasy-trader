# The Dec 15 pick backtest

Findings are in AUDIT.md ("Dec 15"); the rules it shipped are in docs/MODEL.md 3 and 5. This folder keeps the reports and the scripts behind them.

- `league/`, `injuries/`, `edges/`, `factors/`, `picks/`: one topic each, REPORT.md first. `review1/REVIEW.md`: the review of the fixes.
- `picks/compare_out.txt`: the shipped code's picks against the old code's (`run_replay.sh` builds, `compare.py` and `compare_min.py` read).
- `nba_injury_reports.csv.gz`: the NBA's official 5 PM injury reports, 2021-22 to Dec 14, 2026, parsed.

**To rerun one:** the scripts import `model.py`, `backtest.py` and `yahoo.py` from their own folder, so copy a topic into a throwaway folder in
`.worktrees/` with those three, `data/`, `snapshots/` and `.venv` beside it, and unzip the injury reports to `data/nba_injury_reports.csv`.
`picks/` first needs `fit_scratch.py` (writes scratch.pkl); its builds take ~20 min for a season. Old code = commit de1433d. Absolute paths in some
scripts point at folders that are gone.
