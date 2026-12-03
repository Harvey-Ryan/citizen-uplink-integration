"""Screen profiles for the UI audit and visual regression.

Each is a physical resolution and the Windows display scale most people run it
at (Windows' own recommended scale for that size on a typical monitor). The
offscreen platform takes the LOGICAL size and the device pixel ratio.
"""
import json
import pathlib
import tempfile

PROFILES = {
    # physical px, Windows scale -> logical window size we open the app at
    "1080p": {"phys": (1920, 1080), "dpr": 1.0, "win_w": 1280, "win_h": 860},
    "1440p": {"phys": (2560, 1440), "dpr": 1.25, "win_w": 1440, "win_h": 960},
    "4k": {"phys": (3840, 2160), "dpr": 1.5, "win_w": 1600, "win_h": 1100},
    # The app maximised at 4K/150%: what the window gets when a player
    # snaps it to a second monitor.
    "4k-max": {"phys": (3840, 2160), "dpr": 1.5, "win_w": 2560, "win_h": 1400},
}


def qpa_for(name: str) -> str:
    p = PROFILES[name]
    w, h = p["phys"]
    cfg = {
        "synchronousWindowSystemEvents": True,
        "windowFrameMargins": False,
        "screens": [{"name": name, "x": 0, "y": 0,
                     "width": round(w / p["dpr"]), "height": round(h / p["dpr"]),
                     "logicalDpi": 96, "dpr": p["dpr"]}],
    }
    path = pathlib.Path(tempfile.gettempdir()) / f"qpa-{name}.json"
    path.write_text(json.dumps(cfg))
    return f"offscreen:configfile={path}"
