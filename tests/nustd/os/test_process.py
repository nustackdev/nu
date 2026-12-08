"""``nustd.os``: the process a tree runs in, real or bound."""

from __future__ import annotations

import multiprocessing
import os
import pickle
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path, PurePath

import pytest

import nu
import nustd
from nustd.os import FakeProcess


def faked(body: nu.Nu, **kwargs: object) -> nu.Nu:
    return nu.Provide(FakeProcess, kwargs=kwargs, body=body)


# --- the real process ---------------------------------------------------------


def test_unbound_it_reads_this_process():
    assert nu.run(nustd.os.getcwd())[0] == str(Path.cwd())
    assert nu.run(nustd.os.getpid())[0] == os.getpid()
    assert nu.run(nustd.tempfile.gettempdir())[0] == tempfile.gettempdir()
    assert nu.run(nustd.os.environ())[0] == dict(os.environ)


def test_getenv_takes_a_default_only_when_given(monkeypatch):
    monkeypatch.delenv("NUSTD_OS_PROBE", raising=False)
    assert nu.run(nustd.os.getenv("NUSTD_OS_PROBE"))[0] is None
    assert nu.run(nustd.os.getenv("NUSTD_OS_PROBE", "fallback"))[0] == "fallback"


def test_putenv_and_unsetenv_change_os_environ(monkeypatch):
    monkeypatch.delenv("NUSTD_OS_PROBE", raising=False)
    nu.run(nustd.os.putenv("NUSTD_OS_PROBE", "on"))
    assert os.environ["NUSTD_OS_PROBE"] == "on"
    nu.run(nustd.os.unsetenv("NUSTD_OS_PROBE"))
    assert "NUSTD_OS_PROBE" not in os.environ


def test_chdir_moves_this_process(tmp_path, monkeypatch):
    monkeypatch.chdir(Path.cwd())
    nu.run(nustd.os.chdir(str(tmp_path)))
    assert nu.run(nustd.os.getcwd())[0] == str(tmp_path.resolve())


# --- a bound process ----------------------------------------------------------


def test_a_bound_fake_answers_every_read():
    env = {"HOME": "/home/ada", "LANG": "C"}
    body = nu.Tuple.of(
        nustd.os.getcwd(),
        nustd.os.getenv("LANG"),
        nustd.os.getpid(),
        nustd.tempfile.gettempdir(),
        nustd.os.environ(),
    )
    got = nu.run(faked(body, cwd="/srv", env=env, pid=7, tmp="/scratch"))[0]
    assert got == ("/srv", "C", 7, "/scratch", env)


def test_changes_to_a_fake_stay_in_the_fake(monkeypatch, capsys):
    monkeypatch.delenv("NUSTD_OS_PROBE", raising=False)
    body = (
        nustd.os.putenv("NUSTD_OS_PROBE", "inside")
        >> nustd.os.chdir("app")
        >> nu.print(nustd.os.getenv("NUSTD_OS_PROBE"), nustd.os.getcwd())
    )
    nu.run(faked(body, cwd="/srv"))
    assert capsys.readouterr().out == "inside /srv/app\n"
    assert "NUSTD_OS_PROBE" not in os.environ


def test_changes_are_writes_to_the_process():
    write = nustd.os.chdir("/x")
    assert nu.tree.writes(write)
    assert not nu.tree.writes(nustd.os.getcwd())


# --- paths that depend on the process -----------------------------------------


def test_path_reads_the_bound_process():
    P = nustd.pathlib.Path
    body = nu.Tuple.of(
        P.cwd(),
        P.home(),
        P.of("~/notes").expanduser(),
        P.of("logs/a.txt").absolute(),
        P.of("/etc").absolute(),
    )
    got = nu.run(faked(body, cwd="/srv", env={"HOME": "/home/ada"}))[0]
    assert got == (
        PurePath("/srv"),
        PurePath("/home/ada"),
        PurePath("/home/ada/notes"),
        PurePath("/srv/logs/a.txt"),
        PurePath("/etc"),
    )


def test_expanduser_leaves_a_path_without_a_tilde():
    assert nu.run(faked(nustd.pathlib.Path.of("a/~b").expanduser()))[0] == PurePath("a/~b")


def test_parents_and_left_division():
    P = nustd.pathlib.Path
    assert nu.run(P.of("/a/b/c").parents())[0] == [PurePath("/a/b"), PurePath("/a"), PurePath("/")]
    assert nu.run("srv" / P.of("app"))[0] == PurePath("srv/app")


# --- in a worker --------------------------------------------------------------


def _ran(term: nu.Nu) -> object:
    return nu.run(term)[0]


def test_a_term_reads_the_worker_it_runs_in():
    term = nustd.os.getpid()
    assert pickle.loads(pickle.dumps(term)) is not None  # noqa: S301 - our own bytes
    with ProcessPoolExecutor(1, mp_context=multiprocessing.get_context("spawn")) as pool:
        theirs = pool.submit(_ran, term).result()
    assert theirs != os.getpid()


@pytest.mark.parametrize("name", ["getcwd", "getpid", "environ"])
def test_the_functions_mirror_python(name):
    assert callable(getattr(nustd.os, name))
