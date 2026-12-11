# Third-party code shipped with the app

Kept outside `src/` as published, unchanged. The web host serves each folder
under its own made-up host name (`WebHost(extra_folders=...)`), so pages load
these files from the PC, never from the internet.

| Folder | What | Version | License | From |
|---|---|---|---|---|
| `three/` | three.js (`build/` and the `examples/jsm` files Toad Uplink's page uses) | r187 | MIT (`three/LICENSE`) | Toad Uplink pack 30's `member/screen/vendor/three`, as shipped |
| `fonts/bangers/` | Bangers, the comic-book title font of Toad Uplink's page | as shipped in pack 30 | SIL Open Font License 1.1 (`OFL.txt`) | Toad Uplink pack 30's `member/screen/fonts` |
