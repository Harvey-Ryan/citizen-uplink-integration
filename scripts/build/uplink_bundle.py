"""What the Citizen Uplink parts add to a build (build_exe.py and SmartCitizen.spec).

- ``DATA_DIRS``: the Toad Uplink page (``src/uplink/web``: HTML, CSS, JS and
  pictures) and ``third_party`` (three.js and the title font), bundled as data
  under the same paths, where ``get_resource_path`` finds them, and
  ``src/uplink/words`` (Game words, chunk 10).
- ``hidden_imports()``: every module and service entry point named in
  ``src/uplink/modules.py``. They are loaded by name when switched on, so
  PyInstaller's import walk never sees them.
- ``write_radio_env(folder)``: the radio's address (Anty's routing) goes into
  the build only, never the repo: the build machine's ``UPLINK_RADIO_URL``
  (a repository secret in the release workflows) is written to ``.env`` beside
  the program, where ``src/uplink/radio/config.py`` reads it. The address is
  never printed.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import List, Mapping

ROOT = Path(__file__).resolve().parents[2]
DATA_DIRS = (
    ("src/uplink/web", "src/uplink/web"),
    ("src/uplink/words", "src/uplink/words"),
    ("third_party", "third_party"),
)


def _registry():
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from src.uplink import modules

    return modules


def hidden_imports() -> List[str]:
    modules = _registry()
    paths = [p for p in modules.SERVICES.values() if p]
    paths += [m.entry for m in modules.MODULES if m.entry]
    # Anty's plug-in points (src/uplink/plugs.py) go in only once his code is there.
    from src.uplink.plugs import installed

    return sorted({p.partition(":")[0] for p in paths if installed(p)})


def write_radio_env(folder, environ: Mapping[str, str] = os.environ) -> bool:
    """Write ``.env`` with the radio address into *folder*; False (and nothing
    written) when the build machine has none or it isn't an https address."""
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from src.uplink.radio.config import ENV_FILE, ENV_NAME, radio_url

    url = radio_url((), environ)
    if not url:
        return False
    (Path(folder) / ENV_FILE).write_text(f"{ENV_NAME}={url}\n", encoding="utf-8")
    return True
