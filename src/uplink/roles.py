"""Discord roles from ASOP, mapped to what the app lets a player do (merge chunk 6).

Toad Uplink signed people in with its own ``/link`` code and decided who they
were from their Discord roles in one server: a member role made them a toad,
an ally role made them a guest from that org (an ally role wins), and the
server's managers could close anyone's help call. Here the sign-in is ASOP's,
and the same decisions are made from what ASOP says:

- ``GET /api/desktop/roles`` (scope ``roles:read``): the player's own roles in
  each of their ASOP servers (``fetch_roles``). Asked on sign-in and when the
  notice stream says to; kept in memory only, never saved.
- ``GET /api/desktop/me``: their tier per server (``asop_home.Access``).

``RoleRules`` says which roles count, by role name or id. It is data the
caller loads (an org's own settings), never written in code: role ids are
Discord ids. With no rules, anyone ASOP lists in a server may use the app,
as a member of that server.

A server ASOP couldn't give roles for (``serversUnavailable``) is left out,
so a busy Discord never takes a player's access away mid-session: the caller
keeps the last ``Permissions`` until a full answer comes.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Mapping

from src.utils import asop_home

ROLES_PATH = "/roles"
ROLES_SCOPE = "roles:read"
NAME_MAX = 100


@dataclass(frozen=True)
class Role:
    id: str
    name: str


@dataclass(frozen=True)
class RoleList:
    servers: Mapping[str, tuple[Role, ...]]  # guildId -> the player's roles, highest first
    servers_unavailable: bool = False


def _role(raw) -> Role | None:
    if not isinstance(raw, dict):
        return None
    rid, name = raw.get("id"), raw.get("name")
    if not isinstance(rid, str) or not rid or len(rid) > 32 or not isinstance(name, str):
        return None
    return Role(rid, name[:NAME_MAX])


def parse_roles(data) -> RoleList | None:
    """The answer's data, or None when it isn't one. Malformed rows are left out."""
    if not isinstance(data, dict) or not isinstance(data.get("servers"), list):
        return None
    servers = {}
    for s in data["servers"]:
        if not isinstance(s, dict) or not isinstance(s.get("guildId"), str):
            continue
        raw = s.get("roles") if isinstance(s.get("roles"), list) else []
        servers[s["guildId"]] = tuple(r for r in map(_role, raw) if r is not None)
    return RoleList(servers, data.get("serversUnavailable") is True)


def fetch_roles(token: str, request) -> RoleList:
    """``GET /roles``. Raises as *request* does; a sign-in from before ASOP
    v1.73.0 gets 403 ``missing_scope`` and must sign in again."""
    data = request("GET", ROLES_PATH, token=token)
    roles = parse_roles(data)
    if roles is None:
        raise ValueError("ASOP sent roles the app can't read")
    return roles


@dataclass(frozen=True)
class RoleRules:
    """Which roles count, per server, by role id or name (names ignore case).

    ``member_roles``: holders are the server's own members. ``ally_roles``:
    role -> org name, for guests from an ally (an ally role wins over a member
    role, as in Toad Uplink). With neither set for a server, everyone there counts
    as a member."""

    member_roles: Mapping[str, frozenset] = field(default_factory=dict)
    ally_roles: Mapping[str, Mapping[str, str]] = field(default_factory=dict)

    @classmethod
    def from_json(cls, data) -> "RoleRules":
        """``{"<guildId>": {"member": [...], "allies": {"<role>": "<org>"}}}``;
        anything else in the file is ignored."""
        members, allies = {}, {}
        for gid, rule in (data or {}).items() if isinstance(data, dict) else ():
            if not isinstance(rule, dict):
                continue
            m = rule.get("member")
            if isinstance(m, list):
                members[gid] = frozenset(_key(x) for x in m if isinstance(x, str))
            a = rule.get("allies")
            if isinstance(a, dict):
                allies[gid] = {_key(k): v for k, v in a.items() if isinstance(v, str)}
        return cls(members, allies)


def _key(text: str) -> str:
    return text.strip().casefold()


@dataclass(frozen=True)
class ServerStanding:
    guild_id: str
    org: str  # the server's tag for its members, else the ally's org name
    ally: bool
    officer: bool  # event creator or manager there (ASOP's tier)


@dataclass(frozen=True)
class Permissions:
    standings: tuple[ServerStanding, ...] = ()

    @property
    def can_use(self) -> bool:
        return bool(self.standings)

    @property
    def officer(self) -> bool:
        """Officer buttons show only to an officer of some server."""
        return any(s.officer for s in self.standings)

    def officer_in(self, guild_id: str) -> bool:
        return any(s.officer for s in self.standings if s.guild_id == guild_id)


def standing(server: asop_home.ServerAccess, roles: tuple[Role, ...],
             rules: RoleRules) -> ServerStanding | None:
    """The player's standing in one server, or None when no role there counts."""
    held = {_key(r.id) for r in roles} | {_key(r.name) for r in roles}
    officer = server.tier >= asop_home.T4_ORGANIZER
    allies = rules.ally_roles.get(server.guild_id) or {}
    for role in roles:  # highest first: the top ally role names the org
        org = allies.get(_key(role.id)) or allies.get(_key(role.name))
        if org:
            return ServerStanding(server.guild_id, org, True, officer)
    members = rules.member_roles.get(server.guild_id)
    if members is None and not allies:
        return ServerStanding(server.guild_id, server.tag or server.name, False, officer)
    if (members and held & members) or officer:
        return ServerStanding(server.guild_id, server.tag or server.name, False, officer)
    return None


def permissions(access: asop_home.Access, roles: RoleList, rules: RoleRules) -> Permissions:
    """What the player may do, from ``/me`` and ``/roles``. A server missing
    from either answer is left out (never guessed)."""
    out = []
    for server in access.servers:
        if server.guild_id not in roles.servers:
            continue
        s = standing(server, roles.servers[server.guild_id], rules)
        if s is not None:
            out.append(s)
    return Permissions(tuple(out))
