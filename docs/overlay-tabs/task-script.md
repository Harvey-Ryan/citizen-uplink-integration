# In-game task script: overlay tabs

For org members testing the ASOP Overlay tabs (Events, Loot, Trades, Jobs).
About 20 minutes, in one play session. A facilitator (on voice) reads each
task and notes the answers; the player stays in game. Spec: `spec.md` §1
(the questions each tab answers) and §5 (the usage counts).

## Before you start (player)

1. Install the tester build. On the Overlay tab, ASOP Terminal: press
   **Sign in** and approve it on ASOP's website. If you signed in before
   this build, sign out and in again: the tabs need the new permissions,
   and a tab says "Sign in again to show …" until you do.
2. Overlay tab, Drawer: keep **Events**, **Loot**, **Trades** and **Jobs**
   ticked. If a ticked tab is missing from the drawer, ASOP has the tabs
   switched off for now; tell the facilitator and skip its tasks.
3. Overlay tab, Overlay tabs: tick **Count how I use the overlay tabs
   (stays on this PC)**.
4. Overlay tab, Overlay tabs > **Tab hotkeys**: for each tab you want, press
   **Set**, then the keys together. A tab's hotkey opens the drawer on that
   tab, and closes it when that tab is open. Pick chords Star Citizen does
   not use for you, without an F key (Ctrl+Shift+L, say), and avoid
   Ctrl+Alt with a digit (it types @ or # on many keyboards). Note which
   ones you chose.
5. Press **Start Overlay**, launch Star Citizen in borderless windowed mode
   and get to a quiet spot (hangar, station). In game, hold F to use the
   mouse in the drawer.

## Tasks (facilitator reads; note time from "go" to the spoken answer)

Do not alt-tab unless you can't find the answer in the overlay. If you do,
say so; that's useful, not a failure.

| # | Tab | Task (read aloud) | Correct when the player says... | Time (s) | Alt-tabbed? | Hotkey or click? |
|---|---|---|---|---|---|---|
| 1 | Events | "When is your next op, and are you signed up?" | Start time or "it has started", and their status from Next op (In: role, Maybe, Waitlist #n, Not signed up) | | | |
| 2 | Events | "Where do we meet for it, and what is the objective?" | The Muster line and the Objective line, or "none set" | | | |
| 3 | Events | "Is there a role with room?" | A role from Roles with room ("n open"), or "all full" | | | |
| 4 | Loot | "Did you win anything this week?" | Item(s) from Your wins (7 days), or "nothing" | | | |
| 5 | Loot | "What dropped in your last op, and who got it?" | Items and winners from Last op | | | |
| 6 | Loot | (only during a snake draft) "Is it your turn? Pick something." | Picks through the confirm row; reads back "Picked. Ref …" | | | |
| 7 | Trades | "Has anyone asked to buy something you listed?" | A buyer and item from Requests on your listings, or "no" | | | |
| 8 | Trades | "Did anyone reply to one of your trades?" | Yes/no from the "n unread" badge | | | |
| 9 | Trades | "What happened to a trade you asked for?" | Its status from Your requests (Pending, Accepted, Declined, Cancelled) | | | |
| 10 | Jobs | "Is there a job you could take right now? What does it pay?" | Title and reward from Open jobs you can take, or "none open" | | | |
| 11 | Jobs | (if a job is open) "Take it, then leave it again." | Takes and leaves through the confirm rows; reads back "Taken. Ref …" and "Left. Ref …" | | | |
| 12 | Jobs | "Which jobs are you crewing, and are they still on?" | Rows from Crewing, or "none" | | | |
| 13 | Any | "Without looking: how fresh is what you just saw?" then look | Matches the "Updated … ago" line under the first panel title | | | |
| 14 | Any | "Close the drawer using only the keyboard." | Presses the open tab's hotkey (or the drawer hotkey) | | | |

A pick, take or leave can be refused, for example "Picking from the overlay
is off on ASOP right now" or "That job is full". Note the words shown; a
clear refusal is a pass for the task.

Officers and event creators only (they see the Not delivered panel): add
"Is any loot still not delivered, and to whom?" on the Loot tab.

Posters only (with a job of their own): add "Who took your job, and is it
full?" on the Jobs tab (Your jobs).

## Afterwards (player, 2 minutes)

1. Overlay tab > **Export usage summary**, save the file (it suggests
   `tab_usage_summary.csv` in the logs folder) and send it to the
   facilitator. It holds counts per day only: no names, ids or messages.
2. Answer:
   - Which tab would you keep open most? Which would you never open?
   - Was anything hard to read over the game (snow, bright sky)?
   - Did a hotkey clash with a game control?
   - One thing you still had to alt-tab for.

## What the facilitator sends back

The filled table, the four answers, the CSV, and the player's role in each
of their ASOP servers (member, viewer, event creator, manager). Results feed
the tab cuts in the spec (§1): a question nobody could answer, or nobody
needed, is a candidate to drop.
