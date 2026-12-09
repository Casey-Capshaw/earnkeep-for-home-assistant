"""Tests for how the store keeps the admin PIN and the home link.

Run from the repo root:  python3 -m unittest discover tests

Home Assistant isn't installed on dev machines or in CI; _ha_stubs stands in
for the few pieces store.py needs (an in-memory Store).
"""

import json
import unittest

from _ha_stubs import FakeHass, FakeStore, load, run

store_mod = load("store")
auth = load("admin_auth")
KEY = "earn_keep.data"


def new_store(entry_pin=None):
    s = store_mod.EarnKeepStore(FakeHass(), entry_pin=entry_pin)
    run(s.async_load())
    return s


def saved_settings():
    return FakeStore.disk[KEY]["settings"]


class PinStorageTest(unittest.TestCase):
    def setUp(self):
        FakeStore.disk.clear()

    def test_fresh_install_uses_config_flow_pin(self):
        s = new_store(entry_pin="2468")
        self.assertTrue(auth.pin_matches("2468", s.admin_pin_hash))
        self.assertFalse(auth.pin_matches("1234", s.admin_pin_hash))
        self.assertFalse(s.public_settings()["pin_is_default"])

    def test_existing_file_without_pin_uses_config_flow_pin(self):
        # Files written before this fix: the PIN was dropped on every save.
        FakeStore.disk[KEY] = {"family": [], "settings": {"interest_rate": 5}}
        s = new_store(entry_pin="2468")
        self.assertTrue(auth.pin_matches("2468", s.admin_pin_hash))
        self.assertEqual(s.public_settings()["interest_rate"], 5)
        self.assertTrue(auth.is_pin_hash(saved_settings()["admin_pin_hash"]))

    def test_no_pin_anywhere_falls_back_to_default_and_flags_it(self):
        s = new_store()
        self.assertTrue(auth.pin_matches("1234", s.admin_pin_hash))
        self.assertTrue(s.public_settings()["pin_is_default"])

    def test_stored_form_is_a_hash_not_the_pin(self):
        new_store(entry_pin="2468")
        settings = saved_settings()
        self.assertNotIn("admin_pin", settings)
        self.assertTrue(auth.is_pin_hash(settings["admin_pin_hash"]))
        self.assertNotIn('"2468"', json.dumps(FakeStore.disk[KEY]))

    def test_legacy_plaintext_pin_is_hashed_on_load(self):
        FakeStore.disk[KEY] = {"family": [], "settings": {"admin_pin": "9753"}}
        # The stored PIN wins over the config-flow one.
        s = new_store(entry_pin="2468")
        self.assertTrue(auth.pin_matches("9753", s.admin_pin_hash))
        settings = saved_settings()
        self.assertNotIn("admin_pin", settings)
        self.assertTrue(auth.pin_matches("9753", settings["admin_pin_hash"]))

    def test_stored_hash_wins_over_config_flow_pin(self):
        new_store(entry_pin="2468")
        s = new_store(entry_pin="1111")
        self.assertTrue(auth.pin_matches("2468", s.admin_pin_hash))

    def test_changed_pin_survives_save_and_reload(self):
        s = new_store()
        run(s.update_settings({"admin_pin": "8642"}))
        self.assertFalse(s.public_settings()["pin_is_default"])
        reloaded = new_store()
        self.assertTrue(auth.pin_matches("8642", reloaded.admin_pin_hash))
        self.assertFalse(auth.pin_matches("1234", reloaded.admin_pin_hash))
        self.assertFalse(reloaded.public_settings()["pin_is_default"])

    def test_other_saves_keep_the_pin(self):
        s = new_store(entry_pin="2468")
        run(s.update_settings({"interest_rate": 7}))
        self.assertTrue(auth.pin_matches("2468", new_store().admin_pin_hash))

    def test_panel_never_sees_the_hash(self):
        s = new_store(entry_pin="2468")
        self.assertNotIn("admin_pin_hash", s.public_settings())
        self.assertNotIn("admin_pin_hash", s.get_data()["settings"])
        result = run(s.update_settings({"admin_pin": "8642"}))
        self.assertNotIn("admin_pin_hash", result)

    def test_empty_pin_refused(self):
        s = new_store(entry_pin="2468")
        for bad in ("", "   ", None):
            with self.assertRaises(ValueError):
                run(s.update_settings({"admin_pin": bad}))
        self.assertTrue(auth.pin_matches("2468", s.admin_pin_hash))


class HomeUrlTest(unittest.TestCase):
    def setUp(self):
        FakeStore.disk.clear()

    def test_allowed(self):
        for url in ("/", "/lovelace/0", "/wall-tablet/0?kiosk", "http://ha.local:8123/",
                    "https://example.com/dash", "HTTPS://example.com"):
            self.assertTrue(store_mod.is_safe_home_url(url), url)

    def test_refused(self):
        for url in ("javascript:alert(1)", "JavaScript:alert(1)", "data:text/html,x",
                    "//evil.example", "/\\evil.example", "\\\\evil.example",
                    "lovelace", "", " /x", "/a b", "https://", "http:/x", None, 5):
            self.assertFalse(store_mod.is_safe_home_url(url), url)

    def test_update_settings_validates(self):
        s = new_store()
        with self.assertRaises(ValueError):
            run(s.update_settings({"home_url": "javascript:alert(1)", "interest_rate": 9}))
        self.assertEqual(s.public_settings()["home_url"], "/")
        self.assertNotEqual(s.public_settings()["interest_rate"], 9)
        run(s.update_settings({"home_url": "  /lovelace/0  "}))
        self.assertEqual(s.public_settings()["home_url"], "/lovelace/0")


if __name__ == "__main__":
    unittest.main()
