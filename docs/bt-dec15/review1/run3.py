"""Run backtest.py <mode> from an engine folder with at most N worker processes: python run3.py <folder> <mode> [N]"""
import os, sys
if __name__ == "__main__":
    folder, mode = sys.argv[1], sys.argv[2]
    n = int(sys.argv[3]) if len(sys.argv) > 3 else 2
    os.cpu_count = lambda: n
    os.chdir(folder); sys.path.insert(0, os.getcwd())
    sys.argv = ["backtest.py"] + ([] if mode == "calib" else [mode])
    import runpy
    runpy.run_path("backtest.py", run_name="__main__")
