"""Authoritative, account-gated presentation preferences (no credentials or grants)."""
from __future__ import annotations

import math
from .store import StoreError

DEFAULTS = {
    "theme": "teal", "look": "orb", "voiceMode": "local",
    "localVoice": "pf_dora", "realtimeVoice": "marin", "voiceStyle": "natural",
    "voiceMaturity": "neutral", "rate": 1.0, "brainMode": "local",
}
CHOICES = {
    "theme": ("teal", "blue", "violet", "amber", "rose"),
    "look": ("orb", "humanoid"),
    "voiceMode": ("local", "realtime"),
    "localVoice": ("pf_dora", "pm_alex", "pm_santa"),
    "realtimeVoice": ("marin", "cedar", "alloy", "ash", "ballad", "coral", "echo", "sage", "shimmer", "verse"),
    "voiceStyle": ("natural", "warm", "calm", "direct", "energetic"),
    "voiceMaturity": ("neutral", "young_adult", "mature_adult"),
    "brainMode": ("local", "auto", "online"),
}
_KIND = "appearance_settings"
_ID = "current"


def validate(values):
    if type(values) is not dict or set(values) != set(DEFAULTS):
        raise StoreError("Preferências de aparência incompletas ou inválidas.")
    for key, choices in CHOICES.items():
        if type(values[key]) is not str or values[key] not in choices:
            raise StoreError("Preferência de aparência inválida: " + key)
    rate = values["rate"]
    if type(rate) not in (int, float) or not math.isfinite(rate) or not .75 <= rate <= 1.5:
        raise StoreError("Velocidade da voz inválida.")
    return {**values, "rate": float(rate)}


def _record(row):
    revision = row.get("revision")
    if type(revision) is not int or revision < 1:
        raise StoreError("Revisão de aparência inválida.")
    return {"revision": revision, "initialized": True, "values": validate(row.get("values"))}


def get(store):
    with store.lock:
        try:
            row = store.get(_KIND, _ID)
        except StoreError:
            return {"revision": 0, "initialized": False, "values": dict(DEFAULTS)}
        return _record(row)


def save(store, values, expected_revision=None):
    values = validate(values)
    if expected_revision is not None and (type(expected_revision) is not int or expected_revision < 0):
        raise StoreError("Revisão de aparência inválida.")
    # The Central is the sole writer; lock serializes portal and desktop operations.
    with store.lock:
        existing = get(store)
        if expected_revision is not None and expected_revision != existing["revision"]:
            raise StoreError("As preferências foram alteradas em outro dispositivo. Tente novamente.")
        if existing["initialized"] and existing["values"] == values:
            return existing
        revision = existing["revision"] + 1
        document = {"id": _ID, "revision": revision, "values": values}
        if existing["initialized"]:
            def update(current):
                if current.get("revision") != existing["revision"]:
                    raise StoreError("As preferências foram alteradas em outro dispositivo.")
                current.update(document)
            row = store.modify(_KIND, _ID, update)
        else:
            row = store.create(_KIND, document)
        return _record(row)
