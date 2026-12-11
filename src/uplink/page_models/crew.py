"""The page's CREW BOARD (``panels.js``: ``crew``) from ASOP's Job Board.

ASOP's jobs take the place of Toad's #looking-for-crew posts. ``crew_model``
takes the Jobs tab answer Smart Citizen already reads (``asop_tabs.JobsTab``,
through ``tab_jobs.JobsFeed``) and the state of its "open" panel, and gives
the ``crew`` model: one post per job, jobs the player can take first (with
Join), then the jobs they crew (JOINED) and the ones they posted (YOURS).
Join takes the job on ASOP (``join_request``); leaving and posting stay on
ASOP's website for now.
"""

from __future__ import annotations

from typing import Optional

from src.utils import asop_home as h
from src.utils import asop_tabs as at

TITLE = "CREW BOARD"
MAX_POSTS = 12
EMPTY = "No crew jobs right now: jobs posted on ASOP's Job Board show up here."

# The open panel's state -> why the board shows no posts (None: show them).
WHY = {
    h.SIGNED_OUT: "Sign in to ASOP (Account) to see the Crew Board.",
    h.EXPIRED: "Your ASOP sign-in ended. Sign in again (Account).",
    h.NEEDS_SCOPE: "Sign in to ASOP again to see the Crew Board.",
    h.LOCKED: "None of your servers lets you see its Job Board yet.",
    h.LOADING: "Loading the Crew Board from ASOP...",
    h.ERROR: "ASOP can't be reached right now. The Crew Board shows again once it answers.",
}
_STATE = {h.READY: "green", h.EMPTY: "green", h.STALE: "amber", h.LOADING: "grey"}


def post_id(job: "at.Job") -> str:
    return f"{job.guild_id}/{job.id}"


def _post(job: "at.Job", *, can_join: bool) -> dict:
    by = " · ".join(x for x in (job.poster.username, job.guild_tag) if x)
    tags = [job.kind.title(), at.jobs_fill(job)]
    tags += [x for x in (job.reward, job.location) if x]
    return {
        "id": post_id(job),
        "head": job.title,
        "by": by,
        "when": job.when_text,
        "replies": 0,
        "tags": tags,
        "joined": job.mine == "crew",
        "mine": job.mine == "poster" or not can_join,
    }


def crew_model(data: Optional["at.JobsTab"], state: str, access=None,
               can_write: bool = True, on: bool = True) -> dict:
    """The ``crew`` model. *state* is the open panel's ``asop_home`` state
    (``JobsFeed.states()["open"].kind``); *can_write* offers Join."""
    model = {"title": TITLE, "on": on, "can": False, "why": "", "whyKey": "",
             "lfg": [], "empty": EMPTY, "state": _STATE.get(state, "red")}
    if not on:
        model.update(why="The Crew Board is switched off (Modules tab).", whyKey="", state="grey")
        return model
    why = WHY.get(state)
    if why is not None:
        model["why"] = why
        return model
    seen, posts = set(), []
    for panel in ("open", "crewing", "posted"):
        for job in at.jobs_rows(data, panel, access):
            if not job.is_open or post_id(job) in seen:
                continue
            seen.add(post_id(job))
            posts.append(_post(job, can_join=(panel == "open" and can_write
                                              and job.can_take and not job.full)))
    model["can"] = True
    model["lfg"] = posts[:MAX_POSTS]
    return model


def join_request(data: Optional["at.JobsTab"], arg) -> Optional[tuple[str, str]]:
    """The page's Join (act ``lfg``, arg ``{post, head}``) as ``(guild id,
    job id)`` of an open job the player can take, else None."""
    post = arg.get("post") if isinstance(arg, dict) else None
    if not isinstance(post, str) or data is None:
        return None
    for job in data.open:
        if post_id(job) == post and job.can_take and job.is_open and not job.full:
            return job.guild_id, job.id
    return None


__all__ = ["crew_model", "join_request", "post_id", "TITLE", "EMPTY", "MAX_POSTS"]
