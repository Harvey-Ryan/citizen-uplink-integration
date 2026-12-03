# Usability script: 5 timed tasks, before and after

For Ryan to run with org members. About 15 minutes per person. Run the
**before** round on the current release (3.0.1-asop.2) and the **after** round
on the redesign build, with different people or at least a week apart, so
nobody is timing a path they just learned.

## Setup (once)
- A test Discord server with ASOP, Event Bot and Loot on, and three roles
  mapped in ASOP: a viewer role, an event-creator role, and Manage Server
  for the officer.
- In it: one op starting in 20 to 30 minutes with 3 of 4 slots filled, one
  op tomorrow, one finished loot session from today where the participant
  won one item and one item is not delivered.
- Two helper accounts with the app running, presence sharing on (after round)
  and Star Citizen (or any program renamed `StarCitizen.exe`) running.
- Participant's PC: the app installed and signed in (before round: signed in
  from the Overlay tab; after round: through the Login screen), Star Citizen
  running in borderless windowed mode, the participant in game (or on the
  main menu), the app on a second monitor or minimised.
- Give the participant the role each task names (tasks 1 to 3 viewer, 4
  event creator, 5 Manage Server). Change roles between tasks, not during.

## Protocol
- Read each task aloud exactly as written. Start the timer when you finish
  reading. Stop it when the participant says the answer out loud.
- Don't help. If they ask, say "do what you'd normally do". Stop at
  3 minutes and record "not done".
- Any route counts, including the website. Write down which route they used.
- After each task ask: "How sure are you of that answer, 1 to 5?"

## Tasks

| # | Role | Read aloud | Correct answer | Before: likely route | After: designed route |
|---|---|---|---|---|---|
| 1 | Viewer | "You're in game. When does your next op start, and where do you meet?" | Start time (or "in N min") and muster point | Start overlay → drawer → Events tab, or website | Home (0 clicks) or drawer hotkey → Home |
| 2 | Viewer | "Did you win anything in today's loot roll? If so, what?" | The item they won | Website loot page (not in the app) | Home → Loot rolls, "You" badge |
| 3 | Viewer | "Name two people from the org who are in the game right now." | Both helper accounts | Discord member list or voice channels (not in the app) | Home → In game now |
| 4 | Event creator | "Your op is short a pilot. Is it full, and who could you ask who's online now?" | "3/4, not full" plus a name from task 3 | Website roster + Discord | Home → Events fill `3/4` + In game now |
| 5 | Officer | "Is any loot from today still not delivered? Which item?" | The undelivered item | Website loot session | Home → Loot rolls, "Not delivered" badge |

## Recording sheet (one row per participant per task)

| Participant | Round | Task | Seconds | Done? | Correct? | Route used | Confidence 1–5 | Notes |
|---|---|---|---|---|---|---|---|---|

## What to compare
- Median seconds per task, before vs after. The goal is under 10 s for
  tasks 1 to 3 after, from the moment the task is read.
- Completion rate and wrong answers per task.
- Routes: how many after-round answers came from Home or the drawer, versus
  the website or Discord.
- Confidence: a drop on any task means a state is unclear; check the notes.

## Also note (not timed)
- Stale or offline data: pull the network cable for 6 minutes mid-session,
  then ask task 1 again. Do they notice the data is old? (After: the
  freshness line turns into the stale form.)
- Lower rank: before task 2, remove the viewer role. Do they understand why
  loot is hidden and who to ask? (After: the locked state names the role.)
