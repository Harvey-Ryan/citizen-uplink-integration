# App layout: one page per job

Ryan's report: "Tools and Overlay tabs on the dashboard show the same thing."
The rail had three items (Tools, Overlay, Help) that all opened the same
tabbed screen. In Simple mode all three showed the Simple page, so the
Overlay settings and the help documents could not be reached at all. Several
controls were also offered twice.

## What was duplicated

| Place | Same as |
|---|---|
| Rail Overlay and Help items | jumps into Tools on its Overlay and About tabs |
| Toolbar Overlay button | the Overlay page's Start Overlay button |
| Toolbar Help and Tutorial buttons | the rail's Help item |
| Overlay tab's ASOP Terminal box (sign in, two switches) | Login and the Account page |
| Drawer section switches | the "Overlay tabs" box listing the same tabs for hotkeys |
| More > Switch to Simple, Simple page's Switch to Advanced | two halves of one setting |

## The layout now

The rail, top to bottom: **Home**, **Overlay**, **Game text**, then **Account**
and **Help** at the bottom. Ctrl+1..4 open Home, Overlay, Game text and
Account. Every item is a page of its own in both modes (`app_shell.PAGES`).

- **Overlay** (`overlay_tab.OverlayTab`, placed with `AppShell.replace_page`):
  Start Overlay, the scan decoder, and the drawer. The drawer's sections are
  one table (`_section_table`): a row per section with its name, a Shown
  switch and, for an overlay tab (Events, Loot, Trades, Jobs), its hotkey box
  with Set and Clear. The usage switch and Export sit under the drawer box.
- **Game text** (was Tools): the String Editor, Config, Enhancements and
  Blueprint Tracker tabs. The Simple | Advanced switch is in its header
  (`MainWindow._build_mode_switch`), the one place the mode is picked.
- **Account**: who is signed in, the servers, and every switch that shares
  something with ASOP: Show me as in game, Share my owned blueprints, Show
  ASOP alerts on the overlay (`AccountView.LINK_SWITCHES`, saved by
  `MainWindow._on_account_option`).
- **Help** (`help_page.HelpPage`): Guide (HELP.md), FAQ, Log, About and Legal
  as tabs, and Start the tour.

The toolbar keeps Apply, Editor and More. Its Overlay, Help and Tutorial
buttons are hidden (kept as objects, since older code and tests name them).

## Rules kept

- Update paths and overlay alert logic are unchanged.
- Overlay and Help keep the Tools look (`APP_STYLED`); MainWindow
  retranslates and restyles them.
- A page that is its own frame hands focus to the rail item, not to its
  unnamed scroll area (`AppShell._keep_focus_named`).
