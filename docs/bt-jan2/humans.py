import sys, os
sys.path.insert(0, os.getcwd()); sys.argv = ["x"]
from concurrent.futures import ProcessPoolExecutor
import fullseason as fs
if __name__ == "__main__":
    with ProcessPoolExecutor(6, max_tasks_per_child=1) as ex:
        for r in ex.map(fs._run, [(s, i, "human") for s in fs.SEASONS for i in range(12)]): print(r)
