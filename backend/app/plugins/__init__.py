"""Optional plugins: folders in this package, switched on by HERDRWEB_PLUGINS=<id>,<id>.

A plugin's `__init__.py` has a `router` (fastapi.APIRouter), served at /api/x/<id>. It is code you chose to install,
not a sandbox. What this loader promises is that a broken one never costs you the terminal:
  * anything wrong while loading is reported in /api/health, and the app starts without that plugin;
  * routes and their dependencies must be plain `def`. An `async def` that blocks would freeze every live terminal,
    because the terminal bridge runs on the same event loop. Plain ones run in a thread pool.
"""
from __future__ import annotations

import importlib
import inspect
import logging
import re
from pathlib import Path

from fastapi import APIRouter, FastAPI
from fastapi.routing import APIRoute

log = logging.getLogger("herdr-web.plugins")
_ID = re.compile(r"^[a-z][a-z0-9_]{0,31}$")


class Refused(Exception):
    """The plugin was understood and turned down."""


def _is_async(fn) -> bool:
    fn = inspect.unwrap(fn)
    if not (inspect.isfunction(fn) or inspect.ismethod(fn) or inspect.isclass(fn)):
        fn = getattr(fn, "func", None) or getattr(fn, "__call__", fn)     # functools.partial, callable object
    return inspect.iscoroutinefunction(fn) or inspect.isasyncgenfunction(fn)


def _calls(dependant):
    if dependant.call is not None:
        yield dependant.call
    for d in dependant.dependencies:
        yield from _calls(d)


def _check(router) -> None:
    if not isinstance(router, APIRouter):
        raise Refused("it has no `router`")
    if router.on_startup or router.on_shutdown:
        raise Refused("startup and shutdown handlers are not supported")
    for r in router.routes:
        nested = getattr(r, "original_router", None)          # FastAPI >= 0.137 keeps an included router whole
        if isinstance(nested, APIRouter):
            _check(nested)
            for d in getattr(getattr(r, "include_context", None), "dependencies", None) or []:
                if _is_async(d.dependency):
                    raise Refused(f"a nested router depends on `async def {getattr(d.dependency, '__name__', '?')}`; use a plain `def`")
            continue
        if not isinstance(r, APIRoute):
            raise Refused(f"only plain HTTP routes are supported: {getattr(r, 'path', r)}")
        for fn in _calls(r.dependant):
            if _is_async(fn):
                raise Refused(f"{r.path or '/'} uses `async def {getattr(fn, '__name__', '?')}`; use a plain `def`")


def load(app: FastAPI, ids: list[str], package: str = __name__) -> list[dict]:
    """Mount each plugin; returns [{id, ok, error, rev}] in the order given. Never raises."""
    out: list[dict] = []
    for pid in dict.fromkeys(ids):
        entry = {"id": pid, "ok": False, "error": None, "rev": None}
        out.append(entry)
        try:
            if not _ID.match(pid):
                raise Refused("not a valid plugin id")
            mod = importlib.import_module(f"{package}.{pid}")
            router = getattr(mod, "router", None)
            _check(router)
            rev = Path(mod.__file__).with_name("REVISION") if mod.__file__ else None
            if rev and rev.is_file():
                entry["rev"] = rev.read_text().strip()[:80]
            app.include_router(router, prefix=f"/api/x/{pid}")
            entry["ok"] = True
        except (Exception, SystemExit) as e:   # an import can fail in any way; none may stop the app
            entry["error"] = f"{type(e).__name__}: {e}"[:300] if not isinstance(e, Refused) else str(e)[:300]
            log.error("plugin %s not loaded: %s", pid, entry["error"])
    return out
