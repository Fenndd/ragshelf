"""Explicit in-process ownership of one loaded pipeline model."""

import gc
from threading import RLock

_lock = RLock()
_owner = None


def claim(owner) -> None:
    global _owner
    with _lock:
        if _owner is not None and _owner is not owner:
            raise RuntimeError("Unload the active pipeline model before loading another")
        _owner = owner


def release(owner) -> None:
    global _owner
    with _lock:
        if _owner is owner:
            _owner = None
    gc.collect()
    # CUDA adapters own subprocesses; joining them releases the raw context.
    # Importing torch here initializes a second, parent-side CUDA context.
