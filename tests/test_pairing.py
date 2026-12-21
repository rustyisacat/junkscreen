import json, stat, tempfile, unittest
from pathlib import Path

from junk import pairing


class PairingTest(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.folder = Path(d.name) / "cfg"

    def make(self, code="123456"):
        return pairing.Pairing(self.folder, code)

    def test_code_gives_a_token_that_outlives_the_run(self):
        ok, token = self.make().check({"code": "123 456"})
        self.assertTrue(ok and token)
        self.assertEqual(self.make("999999").check({"token": token}), (True, None))
        self.assertEqual(self.make().check({"token": token + "x"}), (False, None))

    def test_five_wrong_codes_stop_pairing_but_not_paired_devices(self):
        p = self.make()
        token = p.check({"code": "123456"})[1]
        for _ in range(5):
            self.assertFalse(p.check({"code": "000000"})[0])
        self.assertFalse(p.check({"code": "123456"})[0])
        self.assertTrue(p.check({"token": token})[0])

    def test_junk_is_refused(self):
        for hello in ({}, {"code": 123456}, {"token": None}, {"token": ["a"]}, {"code": "é"}):
            self.assertFalse(self.make().check(hello)[0], hello)

    def test_stored_privately_and_hashed(self):
        token = self.make().check({"code": "123456"})[1]
        path = self.folder / "devices.json"
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        self.assertNotIn(token, path.read_text())
        self.assertEqual(len(json.loads(path.read_text())), 1)

    def test_forget(self):
        p = self.make()
        token = p.check({"code": "123456"})[1]
        p.forget()
        self.assertFalse(p.check({"token": token})[0])

    def test_certificate_is_made_once_and_private(self):
        cert, key = pairing.certificate(self.folder)
        first = cert.read_bytes()
        self.assertEqual(stat.S_IMODE(key.stat().st_mode), 0o600)
        self.assertEqual(pairing.certificate(self.folder)[0].read_bytes(), first)


if __name__ == "__main__":
    unittest.main()
