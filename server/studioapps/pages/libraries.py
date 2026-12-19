"""Each account's library behind StudioHub: the core sections plus the packs that account installed.

Packs live in the account's own folder (<hub data>/<account>/pages/packs), so the account's library
is read from there the first time the account is seen in this process, and kept. Standalone there is
one library, made at start-up (app.py), and this module isn't used.
"""

from __future__ import annotations

import threading

from . import own_sections
from .config import Settings
from .packs import load_packs
from .render.components import Library

_libraries: dict[tuple[int, str], Library] = {}
_lock = threading.Lock()


def for_account(core: Library, settings: Settings) -> Library:
    """`core` (the app's library) with this account's packs instead of the app's own."""
    key = (id(core), str(settings.data_dir))
    found = _libraries.get(key)
    if found is not None:
        return found
    with _lock:
        if key not in _libraries:
            lib = Library(core.all(), core.libraries)  # its own packs, never the app's or another account's
            lib.packs = load_packs(settings, lib)
            own_sections.reload(settings, lib)
            _libraries[key] = lib
        return _libraries[key]
