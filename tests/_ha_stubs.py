"""Minimal Home Assistant stand-ins so store.py and websocket_api.py import
without Home Assistant installed (it isn't, on dev machines or in CI).

load("store") / load("websocket_api") imports the module from
custom_components/earn_keep as part of a synthetic `earn_keep` package, so its
relative imports work but the package __init__ (which needs HA) never runs.
"""

import asyncio
import importlib
import json
import sys
import types
from pathlib import Path

PKG_DIR = Path(__file__).parents[1] / "custom_components" / "earn_keep"


class FakeStore:
    """homeassistant.helpers.storage.Store, kept in memory per key."""

    disk: dict = {}

    def __init__(self, hass, version, key):
        self.key = key

    async def async_load(self):
        data = FakeStore.disk.get(self.key)
        # A JSON round trip, as on disk.
        return None if data is None else json.loads(json.dumps(data))

    async def async_save(self, data):
        FakeStore.disk[self.key] = json.loads(json.dumps(data))


class FakeHass:
    def __init__(self):
        self.data = {}

    async def async_add_executor_job(self, fn, *args):
        return fn(*args)


class FakeConnection:
    def __init__(self, is_admin=False):
        self.user = types.SimpleNamespace(is_admin=is_admin)
        self.results, self.errors = [], []

    def send_result(self, msg_id, result=None):
        self.results.append((msg_id, result))

    def send_error(self, msg_id, code, message):
        self.errors.append((msg_id, code, message))


def _install():
    if "homeassistant" in sys.modules:
        return

    def mod(name, **attrs):
        m = types.ModuleType(name)
        m.__dict__.update(attrs)
        sys.modules[name] = m
        return m

    def identity(fn):
        return fn

    def websocket_command(schema):
        def wrap(fn):
            fn.schema = schema
            return fn
        return wrap

    ws = mod(
        "homeassistant.components.websocket_api",
        websocket_command=websocket_command,
        async_response=identity,
        async_register_command=lambda hass, fn: None,
    )
    mod("homeassistant")
    mod("homeassistant.components", websocket_api=ws)
    mod("homeassistant.core", HomeAssistant=object, callback=identity)
    mod("homeassistant.helpers")
    mod("homeassistant.helpers.dispatcher", async_dispatcher_send=lambda *a, **k: None)
    mod("homeassistant.helpers.storage", Store=FakeStore)
    try:
        import voluptuous  # noqa: F401
    except ImportError:
        class _Key(str):
            def __new__(cls, key, default=None):
                return str.__new__(cls, key)
        mod("voluptuous", Required=_Key, Optional=_Key, Coerce=lambda t: t,
            Any=lambda *a: a, In=lambda c: c, All=lambda *a: a)

    pkg = types.ModuleType("earn_keep")
    pkg.__path__ = [str(PKG_DIR)]
    sys.modules["earn_keep"] = pkg


def load(name):
    _install()
    return importlib.import_module(f"earn_keep.{name}")


def run(coro):
    return asyncio.run(coro)
