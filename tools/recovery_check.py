"""Kill a disposable worker mid-cell, resume from disk and compare with a clean run."""
import os
for name in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[name] = "1"

from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from lab.runner import execute
from lab.storage import digest, read

# The parent waits for this one process. Only the disposable child ever calls _exit.
INTERRUPT = """
import os, sys
from pathlib import Path
from lab.runner import execute
from lab.storage import read
from lab.learn import Trainer
root = Path(sys.argv[1])
cfg = read(Path("config/smoke.json"))
tick = Trainer.tick
def interrupted(self):
    tick(self)
    if self.real == 157 and (root / "runs/001/cells/short-11-A.json").exists():
        os._exit(86)
Trainer.tick = interrupted
execute(cfg, 1, root=root, quiet=True)
"""


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def check():
    scratch = ROOT / ".local"
    scratch.mkdir(exist_ok=True)
    require(scratch.resolve().parent == ROOT, "unsafe scratch path")
    with TemporaryDirectory(dir=scratch, prefix="recovery-") as temp:
        tmp = Path(temp).resolve()
        require(tmp.parent == scratch.resolve(), "unexpected temporary directory")
        resumed = tmp / "resumed"
        cfg = read(ROOT / "config/smoke.json")
        child = subprocess.run([sys.executable, "-B", "-c", INTERRUPT, str(resumed)], cwd=ROOT,
                               check=False, timeout=45)
        require(child.returncode == 86, "the child did not exit at the planned tick")
        cells = resumed / "runs/001/cells"
        completed = list(cells.glob("*.json"))
        require(len(completed) == 1, "expected exactly one committed cell")
        original = completed[0].read_bytes()
        result = execute(cfg, 1, resume=True, root=resumed, quiet=True)
        require((result["reused"], result["new"]) == (1, 1), "wrong resume counts")
        require(completed[0].read_bytes() == original, "resume rewrote a committed record")
        clean = tmp / "clean"
        execute(cfg, 1, root=clean, quiet=True)
        results = []
        for p in sorted(cells.glob("*.json")):
            a, b = read(p), read(clean / "runs/001/cells" / p.name)
            require((a["job"], a["result"]) == (b["job"], b["result"]), "scientific mismatch")
            results.append(a["result"])
        require(len(results) == 2, "missing results")
        print(f"exit=86 after 1 complete + 157 real steps; reused=1 recomputed=1; "
              f"scientific results identical {digest(results)[:16]}")


if __name__ == "__main__":
    check()
