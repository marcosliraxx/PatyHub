"""Local system counters for the assistant; never exported to hosted devices."""
from .resource_manager import hardware
from .system_health import SystemMetrics

_metrics = SystemMetrics()

def snapshot(directory):
    h = hardware(directory)
    # Preserve the existing local API shape; only the sampling implementation is
    # shared. New fixed-disk measurements are not exported in this contract.
    return {"cpu_percent": _metrics.cpu(), "ram_bytes": h["ram_bytes"],
            "ram_available_bytes": h["ram_available_bytes"]}
