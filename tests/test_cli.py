"""CLI smoke tests for kash-longtail-py."""

from __future__ import annotations

import io
import json
from contextlib import redirect_stdout
import unittest

from kash_longtail import __version__
from kash_longtail.cli import main


class TestCli(unittest.TestCase):
    def _run_json(self, argv: list[str]) -> dict:
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = main(argv)
        self.assertEqual(rc, 0)
        return json.loads(buf.getvalue())

    def test_offline_commands(self) -> None:
        snipe = self._run_json(["snipe", "--n", "10", "--seed", "20", "--rebate", "0.90", "--json"])
        self.assertTrue(snipe["exact"]["zero_sum_exact"])
        self.assertGreater(snipe["exact"]["seed_recovery_pct"], 67.0)

        ss = self._run_json(["split-sell", "--seed", "1000", "--buy", "100000", "--chunks", "16", "--json"])
        self.assertGreater(ss["report"]["gain_bps"], 10.0)
        self.assertTrue(ss["tx_v1"]["fits_v1_limit"])

        reb = self._run_json(["rebate", "--rebate", "0.90", "--json"])
        self.assertGreater(reb["structural_edge_bps"], 175.0)

        v1 = self._run_json(["pack-v1", "--preset", "basket-12", "--tx-version", "v1", "--json"])
        self.assertEqual(__version__, "0.1.5")
        self.assertTrue(v1["fits_v1_limit"])
        self.assertFalse(v1["fits_v0_limit"])
        self.assertEqual(v1["v1_wire_bytes"], 1650)
        self.assertEqual(v1["wire_inspection"]["version_byte"], 0x81)
        self.assertEqual(
            v1["monolith_release"]["binary_sha256"],
            "149d0cf6b56fea4af90b5761ba199a1356bdd3a24a8c8b074406ed218dc4ec84",
        )
        self.assertEqual(v1["monolith_release"]["lean_theorems"], 459)
        self.assertEqual(v1["monolith_release"]["web_url"], "https://staccgoldmine.fun")

        for preset, expected_bytes, expected_accts, expected_ixs in [
            ("pol-coin-26-27", 400, 7, 2),
            ("snapshot-01", 320, 5, 1),
            ("toro-init", 314, 6, 1),
            ("lending-withdraw", 387, 8, 1),
            ("w5-16", 1402, 9, 16),
        ]:
            pv = self._run_json(["pack-v1", "--preset", preset, "--tx-version", "v1", "--json"])
            self.assertEqual(pv["v1_wire_bytes"], expected_bytes)
            self.assertEqual(pv["num_addresses"], expected_accts)
            self.assertEqual(pv["num_instructions"], expected_ixs)
            self.assertEqual(pv["wire_inspection"]["version_byte"], 0x81)

        cm = self._run_json(["create-market", "--template", "5", "--n", "100", "--seed", "20", "--json"])
        self.assertEqual(cm["compute_unit_limit"], 300_000)
        self.assertEqual(cm["v1_wire_bytes"], 582)
        self.assertTrue(cm["fits_v1_limit"])

        dl = self._run_json(["design-ladder", "--topic", "SOL Milestone Ladder", "--n", "10", "--days", "7", "--json"])
        self.assertEqual(dl["recommended_template_id"], 5)
        self.assertGreater(dl["w9_genesis_recovery_pct"], 67.0)

        nx = self._run_json(["nxn", "--nodes", "8", "--capital", "1000", "--json"])
        self.assertEqual(nx["edges"], 28)
        self.assertTrue(nx["inside_kash_outer_band"])
        self.assertTrue(nx["below_tax_choke"])

    def test_live_readonly_mainnet_scan(self) -> None:
        data = self._run_json(["scan", "--limit", "3", "--json"])
        self.assertEqual(data["count"], 3)
        self.assertGreater(data["next_market_id"], 1000)

    def test_live_readonly_caps_and_standalone_routing(self) -> None:
        c_live = self._run_json(["caps", "--json"])
        self.assertTrue(c_live["kash_live"])
        self.assertEqual(c_live["monolith_program_id"], "62c8kgj1MYxCsXqVkxBuTcdKZaBu5rwvkrH1uRpLAiHm")
        self.assertIn(c_live["probe_method"], ("get-capabilities-0x00", "executable-fallback", "none"))
        self.assertEqual(c_live["protocol_config_pda"], "3sfxQh1CJWFrxAGY9z5fVkS38xxMArPHq4aFgZQ6rKXs")

        # Verify live 6 modular sBPFv3 programs via --standalone against live mainnet
        c_mod = self._run_json([
            "caps",
            "--program-id",
            "none",
            "--standalone",
            (
                "wrap=6LkXTywAym1ZEM229yGMN3zXAMtgyDf5cZHVVbFtyTNm,"
                "tranche=DrWbq9vYZwRJXEr9XZ2K2V2qaZAxxQdTWrdgwhfZPAzL,"
                "lending=Hn4eSdQBRFm8WbGBR9Hjnhqe5wsSR3ciFqXccQa6WExV,"
                "perp=GuF6t23vMVp2aNahBynLtWCs44Zkkfz6QdvxaJ3vGdmR,"
                "longtail=826BVFL3MTKJgc81BbLhdQYBYYgDRzTBXJCTnoBpUX4H,"
                "blender_venue=34xEGh8xQdeovFrvP4owSYFsSFWRXyPbfeRe23qHWsbT"
            ),
            "--json",
        ])
        self.assertTrue(c_mod["kash_live"])
        self.assertEqual(c_mod["live_count"], 6)

        p_st = self._run_json([
            "pack-v1",
            "--preset",
            "basket-12",
            "--program-id",
            "none",
            "--standalone",
            "longtail=826BVFL3MTKJgc81BbLhdQYBYYgDRzTBXJCTnoBpUX4H",
            "--json",
        ])
        self.assertTrue(p_st["target_resolution"]["live"])
        self.assertEqual(p_st["target_resolution"]["mode"], "standalone")
        self.assertFalse(p_st["target_resolution"]["use_monolith_prefix"])
        self.assertEqual(p_st["v1_wire_bytes"], 1649)


if __name__ == "__main__":
    unittest.main()
