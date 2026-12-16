export OMP_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 OPENBLAS_NUM_THREADS=1
cd /Users/martin/Code/nba-fantasy-trader/.worktrees/bt
for s in 2021-22 2022-23 2023-24 2024-25 2025-26 2026-27; do for v in all nomin; do echo "$v $s"; done; done |
xargs -P 10 -L 1 sh -c 'cd replay_$0 && nice -n 10 .venv/bin/python bt_picks.py build $1 0 100 12 report > logs/$1.log 2>&1; echo "$0 $1 exit $?"'
