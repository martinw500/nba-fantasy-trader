"""backtest.py league with WEEK_MIN as given: .venv/bin/python lg_run.py off|on"""
import sys
w = sys.argv[1]
sys.argv = sys.argv[:1]
import model
import backtest
model.WEEK_MIN = None if w == "off" else 0.4
backtest.league()
