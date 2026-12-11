# Attaching Radio, Cockpit and the 3D models (for antychryst and his agent)

Read [RULES.md](RULES.md) first: it wins over this page. This page says where
each of your pieces goes and how to check it before a pull request.

## 1. Radio and Cockpit: four files, your sections only

Your code lives only in `src/uplink/radio/` and `src/uplink/cockpit/` (plus
their web files: `src/uplink/web/radio.*`, `mfd*`, `flightnum.*`, `vitfx.*`,
`hurt.*`) and your tests in `tests/uplink/radio/` and `tests/uplink/cockpit/`.
The app already looks for these four names (`src/uplink/plugs.py`); until a
file is there its module shows "not built yet" and nothing of it runs.

| File | Gives | What it is |
|---|---|---|
| `src/uplink/cockpit/telemetry.py` | `class Telemetry` | The game's gRPC `TelemetryStream` on `127.0.0.1` (from `toadlink.ps1`), as a shared feed |
| `src/uplink/cockpit/module.py` | `def start(ctx)` | The Cockpit module: screens, holograms |
| `src/uplink/radio/feed.py` | `class RadioFeed` | Now playing, live calls and stations from your media server |
| `src/uplink/radio/module.py` | `def start(ctx)` | The Radio module |

**A feed** (`Telemetry`, `RadioFeed`) is made with no arguments and does
nothing until `start()`. Between `start()` and `stop()` it may own one thread
(or a socket); `stop()` ends it before returning and can be called twice. It
gives `latest()` (the newest frame: a JSON-able dict, or None), and
`listen(callback)` which returns `unlisten`. `RadioFeed` also gives
`stations()` (`[{"id", "name"}]`). Telemetry's `health`, `oxygen`, `fuel` are
whole per cent 0-100 when present. Copy `src/uplink/plugs_fake.py`: it is a
working feed of each kind.

**A module's** `start(ctx)` takes its feed with `ctx.service("telemetry")` or
`ctx.service("radio_feed")` (Cockpit also gets `game_watch`) and returns a
handle with `stop()`. To show things on the Toad Uplink page, give the handle
`attach_page(page)`: push with `page.link.models.set(name, model)`, take
presses with `page.link.router.register(action, "radio" or "cockpit", handler)`,
and return a `close()` that unregisters them. Callbacks from your feed's
thread must not touch the page directly: post to the GUI thread (a queued Qt
signal, as `src/uplink/party_sink.py` does).

**Addresses stay out of the repo.** The radio's address is `UPLINK_RADIO_URL`
(`src/uplink/radio/config.py`, read from the environment or a git-ignored
`.env`). Telemetry is only ever `127.0.0.1`. Anything else needs a new
setting the maintainer adds; never write an address, token or id in code.

**No new hosts, dependencies, timers or polls** without an issue the
maintainer approved. Now playing should be pushed by your server if it can;
if it can't, say so in an issue and the maintainer sets the pace.

### Check before every pull request

```
python scripts/uplink/check_plug.py radio      # or: cockpit
python -m pytest tests/uplink/test_plugs.py tests/uplink/radio tests/uplink/cockpit
python scripts/guardrails/check_scope.py --base origin/main
```

`check_plug.py` runs the same contract CI runs (`tests/uplink/test_plugs.py`
checks your files as soon as they exist): nothing started before `start()`,
frames that are JSON, no thread left after `stop()`, no personal data or
addresses in the logs, nothing left on the page after `close()`.

### Pull requests

One section per pull request (radio or cockpit), at most 30 files, from a
branch of your own, never to `main` directly. Something you need from shared
code (a new service, a setting, a host) is an issue for the maintainer, not
an edit. Your agent reads RULES.md and this page and stays inside these
folders.

## 2. The 3D models: an upload script, no keys

The models are not in the repo. They live in ASOP's private bucket (ASOP
v1.78.0) and you put them there yourself (ASOP v1.79.0):

```
python scripts/uplink/upload_models.py D:\path\to\api\models --dry-run
python scripts/uplink/upload_models.py D:\path\to\api\models
```

It signs you in to ASOP in the browser (once per run, signed out again at
the end), reads Toad's `api\models` layout (`ships\*.thm`,
`ships\*.parts.json`, `pilot\pilot.glb`, `pilot\items\*.glb`,
`pilot\rig\*.glb`, `gear\*.glb`), uploads only new or changed files (16 MB
each at most), then sends the new model list. Only Discord accounts ASOP
lists as model uploaders may do this (`MODELS_UPLOADERS` on ASOP's server,
set by the maintainer); `--dry-run` shows what would go up and changes
nothing.

## 3. Pictures

No screen uses picture ids yet. They come with the gear and Cockpit screens;
when one does, the maintainer adds the same kind of upload path for them.
