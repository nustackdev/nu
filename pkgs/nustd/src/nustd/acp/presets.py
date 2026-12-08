"""bind() and the presets: give an Agent a command to spawn, for the span of a tree."""

from __future__ import annotations

from typing import TYPE_CHECKING

from nu.context import Provide
from nu.lang import UNSET, Unset

from . import CLAUDE, CODEX, GEMINI, OPENCODE
from .fabric import DEFAULT_PERMISSIONS, AcpFabric
from .refs import agent_name


if TYPE_CHECKING:
    from nu.lang import DictArg, ListArg, StrArg

    from .refs import AgentRef


__all__ = ["CLAUDE", "CODEX", "GEMINI", "OPENCODE", "bind", "claude", "codex", "gemini", "opencode"]


def bind(
    agent: AgentRef | StrArg,
    *,
    command: ListArg[str],
    cwd: StrArg | Unset = UNSET,
    mcp_servers: ListArg[dict] | Unset = UNSET,
    env: DictArg[str, str] | Unset = UNSET,
    permissions: StrArg = DEFAULT_PERMISSIONS,
) -> Provide:
    """Run any ACP Agent under ``agent``'s name: spawned on enter, stopped on exit.

    Args:
        agent: the Agent the fabric binds under, its ``AgentRef`` or its name.
        command: the Agent's command line, argv style.
        cwd: the default ``cwd`` of new_session, load and resume, and where
            the process starts; left out (or None), the current directory.
            A per-call ``cwd`` wins.
        mcp_servers: the default ACP McpServer dicts of new_session, load and
            resume. A per-call list wins, an empty one included.
        env: set for the Agent on top of this process's environment, such as
            an API key.
        permissions: ``"allow_once"``, ``"allow_always"``, ``"reject_once"``
            (the default) or ``"reject_always"`` answers every request
            inside the fabric with the option of that kind, and yields
            nothing. When a request offers no option of that kind, the
            other kind of the same leaning is taken (``allow_once`` for
            ``allow_always`` and back, the same for reject); offering
            neither, the request is answered ``cancelled``. ``"ask"`` yields
            each request through ``prompt`` and ``updates`` and holds the
            turn until ``answer_permission`` runs: opt in only where
            something answers, such as an agent cell, or a reader like
            ``nu.Collect`` waits forever. A request that arrives after
            ``cancel`` or ``close`` is answered ``cancelled`` under any
            policy.

    Notes:
        - Async only: run the tree with ``nu.arun``.
        - Any argument may be a term, such as a slot read from a store: it
          is evaluated when the bracket opens, and checked then, a plain
          value the same as a computed one.
        - The Agent's capabilities gate what is sent: a method, argument or
          Content Block it did not advertise raises ``AcpError`` (-32601)
          before anything goes out.

    Raises:
        TypeError: when the bracket opens, for a name that is not a non-empty
            ``str``, or a ``command`` that is a ``str`` rather than argv.
        ValueError: when the bracket opens, for an empty ``command`` or a
            ``permissions`` that is none of ``PERMISSIONS``.

    Example:
        nu.With(nustd.acp.bind(Goose, command=["goose", "acp"]), body=...)
    """
    given = {"cwd": cwd, "mcp_servers": mcp_servers, "env": env}
    spec = {
        "command": command,
        "permissions": permissions,
        **{key: value for key, value in given.items() if value is not UNSET},
    }
    return Provide(AcpFabric, kwargs=spec, tag=agent_name(agent))


def claude(
    agent: AgentRef | StrArg,
    *,
    cwd: StrArg | Unset = UNSET,
    mcp_servers: ListArg[dict] | Unset = UNSET,
    env: DictArg[str, str] | Unset = UNSET,
    permissions: StrArg = DEFAULT_PERMISSIONS,
) -> Provide:
    """Claude Code, through the ``claude-agent-acp`` adapter; see ``bind`` for the kwargs.

    Notes:
        - Runs through ``npx``, so Node must be on PATH. The adapter uses the
          machine's Claude login, or ``ANTHROPIC_API_KEY`` passed in ``env``.
    """
    return bind(
        agent,
        command=list(CLAUDE),
        cwd=cwd,
        mcp_servers=mcp_servers,
        env=env,
        permissions=permissions,
    )


def codex(
    agent: AgentRef | StrArg,
    *,
    cwd: StrArg | Unset = UNSET,
    mcp_servers: ListArg[dict] | Unset = UNSET,
    env: DictArg[str, str] | Unset = UNSET,
    permissions: StrArg = DEFAULT_PERMISSIONS,
) -> Provide:
    """Codex, through the ``codex-acp`` adapter; see ``bind`` for the kwargs.

    Notes:
        - Runs through ``npx``, so Node must be on PATH. The adapter uses the
          machine's Codex login, or ``OPENAI_API_KEY`` passed in ``env``.
    """
    return bind(
        agent,
        command=list(CODEX),
        cwd=cwd,
        mcp_servers=mcp_servers,
        env=env,
        permissions=permissions,
    )


def gemini(
    agent: AgentRef | StrArg,
    *,
    cwd: StrArg | Unset = UNSET,
    mcp_servers: ListArg[dict] | Unset = UNSET,
    env: DictArg[str, str] | Unset = UNSET,
    permissions: StrArg = DEFAULT_PERMISSIONS,
) -> Provide:
    """Gemini CLI, which speaks ACP itself; see ``bind`` for the kwargs."""
    return bind(
        agent,
        command=list(GEMINI),
        cwd=cwd,
        mcp_servers=mcp_servers,
        env=env,
        permissions=permissions,
    )


def opencode(
    agent: AgentRef | StrArg,
    *,
    cwd: StrArg | Unset = UNSET,
    mcp_servers: ListArg[dict] | Unset = UNSET,
    env: DictArg[str, str] | Unset = UNSET,
    permissions: StrArg = DEFAULT_PERMISSIONS,
) -> Provide:
    """OpenCode, which speaks ACP itself; see ``bind`` for the kwargs."""
    return bind(
        agent,
        command=list(OPENCODE),
        cwd=cwd,
        mcp_servers=mcp_servers,
        env=env,
        permissions=permissions,
    )
