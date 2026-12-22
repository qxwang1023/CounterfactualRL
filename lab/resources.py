"""Read the current process only. No services, external tools or background sampler."""
from __future__ import annotations

import os
import sys


def peak_mib() -> float | None:
    try:
        if os.name == "nt":
            from ctypes import (Structure, byref, c_size_t, sizeof, windll)
            from ctypes.wintypes import DWORD, HANDLE

            class Counters(Structure):
                _fields_ = [("cb", DWORD), ("PageFaultCount", DWORD)] + [
                    (name, c_size_t) for name in ("PeakWorkingSetSize", "WorkingSetSize",
                     "QuotaPeakPagedPoolUsage", "QuotaPagedPoolUsage", "QuotaPeakNonPagedPoolUsage",
                     "QuotaNonPagedPoolUsage", "PagefileUsage", "PeakPagefileUsage")]

            values = Counters()
            values.cb = sizeof(values)
            windll.kernel32.GetCurrentProcess.restype = HANDLE
            handle = windll.kernel32.GetCurrentProcess()
            ok = windll.psapi.GetProcessMemoryInfo(HANDLE(handle), byref(values), values.cb)
            return round(values.PeakWorkingSetSize / 1048576, 2) if ok else None
        import resource
        divisor = 1048576 if sys.platform == "darwin" else 1024
        return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / divisor, 2)
    except (ImportError, AttributeError, OSError):
        return None
