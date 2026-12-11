# Chunk 12: Cockpit (Telemetry), as-is

**Owner.** AntyChrist delivers the Telemetry API and routing; this chunk gives
it a home. Section: cockpit.

**Goal.** Cockpit, Flight, On foot, Ground, MFD screens and holograms behave
exactly as in pack 30.

**Design.** The game's gRPC `TelemetryStream` reader (in `toadlink.ps1` today)
becomes the `Telemetry` shared service, opened only when the LIVE DATA switch
in USER.cfg is on and a Cockpit view or a live help call/party needs it.
Screen files move as they are. Rendering at most 30 fps, paused when hidden.

**Done when.** Side by side with pack 30, the screens show the same numbers.

**Status.** Socket ready (`src/uplink/plugs.py`, guide in `docs/uplink/ANTY.md`): the app looks for `src/uplink/cockpit/telemetry.py` (`Telemetry`) and `src/uplink/cockpit/module.py` (`start`). Waiting on Anty's code.
