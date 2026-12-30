"""Local system counters for the assistant; never exported to hosted devices."""
import os
import threading
from .resource_manager import hardware
_lock=threading.Lock()
_previous=None

def _cpu_ticks():
    if os.name=="nt":
        import ctypes
        from ctypes import wintypes
        idle,kernel,user=wintypes.FILETIME(),wintypes.FILETIME(),wintypes.FILETIME()
        if not ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(idle),ctypes.byref(kernel),ctypes.byref(user)):
            return None
        def n(x):return (x.dwHighDateTime<<32)+x.dwLowDateTime
        return n(kernel)+n(user),n(idle)
    with open("/proc/stat","r",encoding="ascii") as f:
        vals=[int(v) for v in f.readline().split()[1:9]]
    return sum(vals),sum(vals[3:5])

def snapshot(directory):
    global _previous
    h=hardware(directory)
    percent=None
    try:
        with _lock:
            current=_cpu_ticks()
            previous=_previous;_previous=current
            if current and previous and current[0]>previous[0]:
                elapsed=current[0]-previous[0]
                percent=round(max(0,min(100,(1-(current[1]-previous[1])/elapsed)*100)),1)
    except (OSError,ValueError,AttributeError,IndexError):pass
    return {"cpu_percent":percent,"ram_bytes":h["ram_bytes"],"ram_available_bytes":h["ram_available_bytes"]}
