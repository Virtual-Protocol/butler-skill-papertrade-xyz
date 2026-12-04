"""`scripts/vault.mjs`, run by the helper for real, against `tests/dev-signer.mjs`'s vault."""
import json
import os
import pathlib
import shutil
import tempfile
import unittest

import fakes
from fakes import OWNER, pt, s

DEV_SIGNER = str(pathlib.Path(__file__).resolve().parent / "dev-signer.mjs")
REAL_VAULT = pt._vault


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class Vault(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.saved = {k: os.environ.get(k) for k in ("PAPERTRADE_SIGNER", "DEV_SIGNER_VAULT", "DEV_VAULT_PENDING",
                                                     "BEVO_SIGNER")}
        os.environ["PAPERTRADE_SIGNER"] = DEV_SIGNER
        os.environ["DEV_SIGNER_VAULT"] = os.path.join(self.tmp.name, "vault.json")
        os.environ.pop("DEV_VAULT_PENDING", None)
        self.env = fakes.Env()
        pt._vault = REAL_VAULT

    def tearDown(self):
        self.env.close()
        for k, v in self.saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self.tmp.cleanup()

    def test_a_new_key_is_kept_under_the_wallet_and_never_printed(self):
        made = pt._new_session(OWNER)
        with open(os.environ["DEV_SIGNER_VAULT"]) as f:
            items = json.load(f)
        self.assertEqual(list(items), [f"papertrade.{OWNER}"])
        item = items[f"papertrade.{OWNER}"]
        self.assertEqual(item["kind"], "venue_credentials")
        self.assertNotIn(OWNER[2:], item["label"])
        stored = json.loads(item["value"])["session"]
        self.assertEqual(s.address_of(stored["key"]), made["address"])
        pt._SESSIONS.clear()
        self.assertEqual(pt._session(OWNER)["address"], made["address"])
        self.assertEqual(pt._new_session(OWNER)["address"], made["address"])  # never a second key

    def test_a_vault_waiting_for_the_phone_is_said(self):
        os.environ["DEV_VAULT_PENDING"] = "1"
        with self.assertRaises(pt.Refused) as e:
            pt._session(OWNER)
        self.assertIn("restored", str(e.exception))

    def test_no_signer_is_a_refusal(self):
        os.environ.pop("PAPERTRADE_SIGNER")
        os.environ.pop("BEVO_SIGNER", None)
        with self.assertRaises(pt.Refused) as e:
            pt._session(OWNER)
        self.assertIn("no vault", str(e.exception))


if __name__ == "__main__":
    unittest.main()
