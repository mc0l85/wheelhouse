"""Plugin loader: a good one is served, and nothing a bad one does while loading reaches the core."""
import sys
import textwrap

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import main, plugins

GOOD = "from fastapi import APIRouter\nrouter = APIRouter()\n@router.get('')\ndef r(): return {'hi': 1}\n"
BAD = {
    "import_error": ("raise RuntimeError('boom')", "RuntimeError: boom"),
    "syntax": ("def (", "SyntaxError"),
    "exits": ("import sys; sys.exit(3)", "SystemExit"),
    "no_router": ("x = 1", "no `router`"),
    "async_route": ("from fastapi import APIRouter\nrouter = APIRouter()\n@router.get('')\nasync def r(): return 1\n", "async def r"),
    "async_dep": ("from fastapi import APIRouter, Depends\nrouter = APIRouter()\nasync def d(): return 1\n"
                  "@router.get('')\ndef r(x=Depends(d)): return x\n", "async def d"),
    "async_router_dep": ("from fastapi import APIRouter, Depends\nasync def d(): return 1\nrouter = APIRouter(dependencies=[Depends(d)])\n"
                         "@router.get('')\ndef r(): return 1\n", "async def d"),
    "async_object": ("from fastapi import APIRouter\nrouter = APIRouter()\nclass C:\n  async def __call__(self): return 1\nrouter.get('')(C())\n", "async def"),
    "websocket": ("from fastapi import APIRouter\nrouter = APIRouter()\n@router.websocket('/w')\nasync def w(ws): pass\n", "plain HTTP"),
    "nested_async": ("from fastapi import APIRouter\nn = APIRouter()\n@n.get('/n')\nasync def r(): return 1\nrouter = APIRouter()\nrouter.include_router(n)\n", "async def r"),
    "nested_async_dep": ("from fastapi import APIRouter, Depends\nn = APIRouter()\n@n.get('/n')\ndef r(): return 1\nasync def d(): return 1\n"
                         "router = APIRouter()\nrouter.include_router(n, dependencies=[Depends(d)])\n", "async def d"),
    "startup": ("from fastapi import APIRouter\nrouter = APIRouter(on_startup=[lambda: None])\n", "startup"),
}


@pytest.fixture
def pkg(tmp_path, monkeypatch):
    root = tmp_path / "plugpkg"
    root.mkdir()
    (root / "__init__.py").write_text("")
    monkeypatch.syspath_prepend(str(tmp_path))

    def add(pid, code, rev=None):
        (root / pid).mkdir()
        (root / pid / "__init__.py").write_text(textwrap.dedent(code))
        if rev:
            (root / pid / "REVISION").write_text(rev + "\n")
    yield add
    for m in [m for m in sys.modules if m.split(".")[0] == "plugpkg"]:
        del sys.modules[m]


def test_good_plugin_is_served_with_its_revision(pkg):
    pkg("good", GOOD, "abc123")
    app = FastAPI()
    assert plugins.load(app, ["good", "good"], "plugpkg") == [{"id": "good", "ok": True, "error": None, "rev": "abc123"}]
    assert TestClient(app).get("/api/x/good").json() == {"hi": 1}


def test_nested_router_is_served(pkg):
    pkg("nest", "from fastapi import APIRouter\nn = APIRouter()\n@n.get('/n')\ndef r(): return 7\nrouter = APIRouter()\nrouter.include_router(n)\n")
    app = FastAPI()
    assert plugins.load(app, ["nest"], "plugpkg")[0]["ok"]
    assert TestClient(app).get("/api/x/nest/n").json() == 7


@pytest.mark.parametrize("pid", BAD)
def test_bad_plugin_is_named_and_the_next_one_still_loads(pkg, pid):
    code, why = BAD[pid]
    pkg(pid, code)
    pkg("good", GOOD)
    app = FastAPI()
    bad, good = plugins.load(app, [pid, "good"], "plugpkg")
    assert not bad["ok"] and why in bad["error"] and good["ok"]
    assert TestClient(app).get(f"/api/x/{pid}").status_code == 404


@pytest.mark.parametrize("pid", ["../x", "a.b", "", "Upper", "missing"])
def test_odd_or_missing_ids(pid):
    entry, = plugins.load(FastAPI(), [pid])
    assert not entry["ok"] and entry["error"]


def test_none_by_default():
    c = TestClient(main.app)
    assert main.settings.plugins == []
    assert c.get("/api/health", headers={"host": "localhost"}).json()["plugins"] == []


def test_plugin_writes_pass_the_same_origin_gate(pkg):
    """/api/x/* sits under /api on purpose: that is the prefix the cross-site guard covers."""
    r = TestClient(main.app).post("/api/x/anything", headers={"host": "localhost", "origin": "https://evil.example"})
    assert r.status_code == 403


def test_default_view_is_passed_on(override_settings):
    c = TestClient(main.app, base_url="http://localhost")
    assert c.get("/api/health").json()["default_view"] == "terminal"
    override_settings(default_view="chat")
    assert c.get("/api/health").json()["default_view"] == "chat"


def test_plugin_helpers_respect_read_only(override_settings):
    from app import herdr
    with pytest.raises(herdr.WritesDisabled):
        herdr.need_writes()
    override_settings(enable_writes=True)
    herdr.need_writes()
