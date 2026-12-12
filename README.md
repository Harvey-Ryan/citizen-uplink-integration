# ASOP Overlay

*ASOP · Toad Uplink*

Built on [Smart Citizen](https://github.com/Osiris-DevWorks/smart-citizen), created by Osiris DevWorks.

The desktop app for ASOP and Toad Uplink, for Star Citizen players and their orgs.

- **Toad Uplink**: your org's ops, the Crew Board, who is in game, parties and help calls, in Toad Uplink's own look.
- **ASOP sign-in**: one ASOP account for the app and the website; features follow your Discord roles.
- **Overlay**: optional windows over the game (borderless windowed): a mining scan decoder, a drawer that searches your blueprints and minerals, and ASOP alerts. Screen pixels, `Game.log`, which window is in front and an optional hotkey only: no injection, memory reads or input.
- **Game text**: enhanced in-game text (ship, component and weapon stats, mission details, blueprint tags, hauling routes, Toad Uplink's extras and game words), always built from your own `Data.p4k`, with automatic backups and one-click undo.
- **Themes**: Toad Uplink (default), the ship makers (Drake, Origin, RSI, Aegis, Anvil, MISC), ASOP, Light and Dark.
- **Light by design**: every module can be switched off, and a module that is off runs nothing in the background.
- **12 languages** for the app and the game text.

## Install

Get ASOP Overlay from ASOP. Installed copies update themselves from ASOP's signed update feed.

> **Windows may warn about the installer.** The app is not code-signed yet. On the SmartScreen prompt choose **More info → Run anyway**. If Smart App Control blocks it, allow it from its prompt.

## Develop

- Rules for anyone (person or agent) changing this repo: **[docs/uplink/RULES.md](docs/uplink/RULES.md)**. Read them first.
- How the app came together: [docs/uplink/MERGE.md](docs/uplink/MERGE.md). Radio and Cockpit hand-off: [docs/uplink/ANTY.md](docs/uplink/ANTY.md).
- Local setup: [docs/CONTRIBUTOR_GUIDE.md](docs/CONTRIBUTOR_GUIDE.md). Linux through Wine: [docs/LINUX.md](docs/LINUX.md).

## Credits

- **Destrokk**
- **AntyChrist**

Third-party credits: [dolkensp/unp4k](https://github.com/dolkensp/unp4k) (`unp4k.exe` / `unforge.exe`, a faster build), and the community translations of the game text: [Dymerz/StarCitizen-Localization](https://github.com/Dymerz/StarCitizen-Localization), [Thord82/Star_citizen_ES](https://github.com/Thord82/Star_citizen_ES), [stdblue/StarCitizenJapaneseResources](https://github.com/stdblue/StarCitizenJapaneseResources), [42Kit](https://ini.42kit.com/), [rjcncpt/StarCitizen-Deutsch-INI](https://github.com/rjcncpt/StarCitizen-Deutsch-INI), [스타 시티즌 유저 한국어 프로젝트](https://sc.galaxyhub.kr), [Orbit-Startech/StarCitizen-TCTP](https://github.com/Orbit-Startech/StarCitizen-TCTP) and [n1ghter/StarCitizenRu](https://github.com/n1ghter/StarCitizenRu).

## License

Licensed under the **Apache License, Version 2.0**: see [LICENSE](LICENSE), and [NOTICE](NOTICE) for attribution of the code it is built on and of bundled third-party software.

This is an unofficial community tool, not affiliated with Cloud Imperium Games or Roberts Space Industries. Star Citizen®, Roberts Space Industries® and Cloud Imperium® are registered trademarks of Cloud Imperium Rights LLC and Cloud Imperium Rights Ltd.
