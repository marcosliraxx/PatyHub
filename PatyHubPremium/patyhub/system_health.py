"""Local, read-only aggregate health; not a hosted telemetry contract.

Adapted from the user's GesTIX (ArcMod, 0ae2b1499325d773e586a48795a4550225c54f7c),
gestores/windows/arcoll_app.py, blob 95090e935b8dbd43dbc3bce4c93478a58b753c8e,
SystemMetrics.cpu/memory/drives, lines 440–518. The Windows API calls,
kernel-time/idle-time delta and fixed-drive selection are retained.
No network counters, machine identifiers, paths, file lists, remote commands,
external dependencies or background collection. The optional aggregate disk
measurement remains internal until a matching explicitly authorized portal
contract is available. Existing local CPU/RAM telemetry uses the shared code.
"""
from __future__ import annotations

import os
import shutil
import threading


def _windows_cpu_ticks():
    import ctypes
    from ctypes import wintypes

    class FILETIME(ctypes.Structure):
        _fields_ = [('lo', wintypes.DWORD), ('hi', wintypes.DWORD)]

    idle, kern, user = FILETIME(), FILETIME(), FILETIME()
    if ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kern), ctypes.byref(user)):
        def val(f):
            return (f.hi << 32) | f.lo
        # As in GesTIX, kernel already contains the idle ticks.
        return val(kern) + val(user), val(idle)
    return None


def _cpu_ticks():
    if os.name == 'nt':
        return _windows_cpu_ticks()
    # Preserve the existing PatyHub Linux development/test implementation.
    with open('/proc/stat', 'r', encoding='ascii') as f:
        first = f.readline().split()
    if not first or first[0] != 'cpu' or len(first) < 9:
        return None
    vals = [int(v) for v in first[1:9]]
    return sum(vals), sum(vals[3:5])


class SystemMetrics:
    """Differential CPU sample shared by authenticated local readers."""
    def __init__(self):
        self._lock = threading.Lock()
        self._cpu_prev = None

    def cpu(self):
        with self._lock:
            try:
                current = _cpu_ticks()
            except (OSError, ValueError, AttributeError, IndexError, TypeError):
                current = None
            previous = self._cpu_prev
            self._cpu_prev = current
            if current is None or previous is None:
                return None
            total = current[0] - previous[0]
            idle = current[1] - previous[1]
            # The first sample or counter reset is unknown, never a false 0%.
            if total <= 0 or idle < 0 or idle > total:
                return None
            return round(max(0.0, min(100.0, 100.0 * (total - idle) / total)), 1)


def _windows_memory():
    import ctypes
    from ctypes import wintypes

    class MEMORYSTATUSEX(ctypes.Structure):
        _fields_ = [('dwLength', wintypes.DWORD), ('dwMemoryLoad', wintypes.DWORD),
                    ('ullTotalPhys', ctypes.c_ulonglong), ('ullAvailPhys', ctypes.c_ulonglong),
                    ('ullTotalPageFile', ctypes.c_ulonglong), ('ullAvailPageFile', ctypes.c_ulonglong),
                    ('ullTotalVirtual', ctypes.c_ulonglong), ('ullAvailVirtual', ctypes.c_ulonglong),
                    ('ullAvailExtendedVirtual', ctypes.c_ulonglong)]

    st = MEMORYSTATUSEX()
    st.dwLength = ctypes.sizeof(st)
    if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st)):
        return int(st.ullTotalPhys), int(st.ullAvailPhys)
    return None


def memory():
    """Read total/available physical memory only; unknown is None."""
    try:
        if os.name == 'nt':
            result = _windows_memory()
        elif hasattr(os, 'sysconf'):
            size = os.sysconf('SC_PAGE_SIZE')
            result = int(os.sysconf('SC_PHYS_PAGES') * size), int(os.sysconf('SC_AVPHYS_PAGES') * size)
        else:
            return None
        if result is not None:
            total, available = result
            if total > 0 and 0 <= available <= total:
                # Compute usage from the same total/available pair rather than
                # mixing a rounded native percentage with byte measurements.
                used = total - available
                return {'percent': round(100.0 * used / total, 1), 'used': used,
                        'available': available, 'total': total}
    except (OSError, ValueError, AttributeError, TypeError):
        pass
    return None


def _windows_fixed_roots():
    """GesTIX drive detection: only local fixed logical drives."""
    import ctypes
    kernel = ctypes.windll.kernel32
    mask = kernel.GetLogicalDrives()
    roots = []
    for i in range(26):
        if mask & (1 << i):
            root = chr(65 + i) + ':\\'
            if kernel.GetDriveTypeW(root) == 3:
                roots.append(root)
    return roots


def _fixed_roots():
    if os.name != 'nt':
        return ['/']
    try:
        return _windows_fixed_roots()
    except (OSError, AttributeError):
        return []


def fixed_disk_usage():
    """Aggregate measurable fixed logical drive usage, without drive labels.

    Excludes network, removable, CD and RAM disks. If a drive cannot be
    measured, explicitly expose incomplete coverage, not invented usage.
    """
    roots = _fixed_roots()
    used = total = measured = 0
    for root in roots:
        try:
            info = shutil.disk_usage(root)
            u, t = int(info.used), int(info.total)
            if t <= 0 or u < 0 or u > t:
                continue
            used += u
            total += t
            measured += 1
        except (OSError, ValueError, TypeError):
            continue
    if not measured:
        return None
    return {'percent': round(100.0 * used / total, 1), 'used': used,
            'total': total, 'measured_drives': measured, 'complete': measured == len(roots)}


def sample_machine_health(sampler):
    """Internal future shared-health candidate; never sends data anywhere."""
    return {'cpu_percent': sampler.cpu(), 'memory': memory(), 'disk': fixed_disk_usage()}
