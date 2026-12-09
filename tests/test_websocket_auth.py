"""Tests that admin-only websocket commands refuse callers without a session.

Run from the repo root:  python3 -m unittest discover tests

_ha_stubs stands in for Home Assistant; the handlers are called directly.
"""

import unittest

from _ha_stubs import FakeConnection, FakeHass, FakeStore, load, run

ws = load("websocket_api")
store_mod = load("store")

ANNOUNCEMENT_CMDS = {
    ws.ws_add_announcement: {"name": "Bedtime"},
    ws.ws_update_announcement: {"announcement_id": "x", "updates": {}},
    ws.ws_delete_announcement: {"announcement_id": "x"},
    ws.ws_test_announcement: {"announcement_id": "x"},
}


class Boom:
    """A store that fails the test if a refused command reaches it."""

    def __getattr__(self, name):
        raise AssertionError(f"store.{name} reached without admin")


def call(handler, conn, hass, **fields):
    result = handler(hass, conn, {"id": 1, **fields})
    if hasattr(result, "__await__"):
        run(result)


class AnnouncementAuthTest(unittest.TestCase):
    def test_schemas_accept_admin_token(self):
        for handler in ANNOUNCEMENT_CMDS:
            self.assertIn("admin_token", [str(k) for k in handler.schema], handler.__name__)

    def test_non_admin_without_token_refused(self):
        for handler, fields in ANNOUNCEMENT_CMDS.items():
            hass = FakeHass()
            hass.data[ws.DOMAIN] = {"store": Boom()}
            conn = FakeConnection(is_admin=False)
            call(handler, conn, hass, **fields)
            self.assertEqual(conn.errors, [(1, "unauthorized", "Admin PIN required")], handler.__name__)
            self.assertEqual(conn.results, [])

    def test_bad_token_refused(self):
        hass = FakeHass()
        hass.data[ws.DOMAIN] = {"store": Boom()}
        conn = FakeConnection(is_admin=False)
        call(ws.ws_delete_announcement, conn, hass, announcement_id="x", admin_token="nope")
        self.assertEqual(conn.errors[0][1], "unauthorized")


class VerifyPinTest(unittest.TestCase):
    def setUp(self):
        FakeStore.disk.clear()
        self.hass = FakeHass()
        store = store_mod.EarnKeepStore(self.hass, entry_pin="2468")
        run(store.async_load())
        self.hass.data[ws.DOMAIN] = {"store": store}

    def verify(self, pin):
        conn = FakeConnection()
        call(ws.ws_verify_pin, conn, self.hass, pin=pin)
        return conn.results[0][1]

    def test_default_pin_no_longer_opens_admin(self):
        self.assertFalse(self.verify("1234")["valid"])

    def test_configured_pin_opens_admin_and_token_works(self):
        res = self.verify("2468")
        self.assertTrue(res["valid"])
        conn = FakeConnection(is_admin=False)
        self.hass.data[ws.DOMAIN]["store"] = Boom()
        # A valid token gets past the guard (and then reaches the store).
        with self.assertRaises(AssertionError):
            call(ws.ws_delete_announcement, conn, self.hass, announcement_id="x", admin_token=res["token"])
        self.assertEqual(conn.errors, [])


if __name__ == "__main__":
    unittest.main()
