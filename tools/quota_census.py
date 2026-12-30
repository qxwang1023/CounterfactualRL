"""Census subprocess. Its only variable input is eight training identities.

After loading the public graphs, deny access to data files. There is no
selection, quota, audit record, or result path on the input pipe.
"""
from __future__ import annotations

import json
from pathlib import Path
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))

from lab.resources import peak_mib
from lab.storage import canonical
from tools.screen_capture import boards
from tools.screen_online import census
from tools.screen_rank import deny_io, integers, require


def main():
    require(sys.flags.isolated and sys.flags.no_site and len(sys.argv) == 1,
            "run census with -I -S and a seed list on stdin")
    started = perf_counter()
    graphs = boards()
    require(len(graphs) == 3, "public graphs")
    initial_peak = peak_mib()  # initialize the OS counter before sealing file access
    stop = ROOT / "STOP_REQUESTED"
    measuring = False

    def restrict(event, args):
        # Windows emits ctypes.call_function for its already loaded memory
        # counter. No such calls are allowed inside the actual simulation.
        if measuring and event == "ctypes.call_function":
            return
        deny_io(event, args)

    def guard():
        if stop.is_file() or perf_counter()-started >= 146:
            raise RuntimeError("census interruption")

    sys.addaudithook(restrict)
    packet = sys.stdin.buffer.read(513)
    require(len(packet) <= 512, "seed packet too long")
    seeds = json.loads(packet.decode("ascii"))
    require(integers(seeds, 8) and len(set(seeds)) == 8 and min(seeds) >= 0 and max(seeds) < 2**32,
            "census requires a whole block")
    guard()
    grid, clocks = census(seeds, guard)
    guard()
    measuring = True
    observed_peak = peak_mib()
    measuring = False
    require(initial_peak is None or (observed_peak is not None and observed_peak >= initial_peak),
            "OS peak counter unavailable")
    clocks["worker_peak_mib"] = observed_peak or 0
    require(clocks["worker_peak_mib"] < 850, "census memory")
    print(canonical(grid))
    print(canonical(clocks), file=sys.stderr)


if __name__ == "__main__":
    main()
