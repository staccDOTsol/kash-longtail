"""Unit tests for kash-longtail v0.2.0: 459 Lean 4 proofs (nanoda/con-ron), 9 live kash_* sBPFv3 vaults,
Holosol SuperRPC default, and staccgoldmine.fun / surebets.fun / combos / pulse live helpers.
"""

from __future__ import annotations

import contextlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
from pathlib import Path
import re
import threading
import unittest

from kash_longtail import (
    BLENDER_BINARY_GENESIS_MARKET,
    BLENDER_BINARY_PROGRAM_ID,
    DEFAULT_RPC_URL,
    HOLOSOL_COMBOS_URL,
    HOLOSOL_PULSE_URL,
    HOLOSOL_RPC_URL,
    LEAN_PROOF_VERIFIERS,
    LEAN_THEOREM_COUNT,
    LEAN_ZERO_CHEAT_PROOF_COUNT,
    LIVE_KASH_SBPFV3_VAULTS,
    LIVE_MAINNET_BOOTSTRAP_REGISTRY,
    LIVE_MODULAR_SBPFV3_PROGRAMS,
    STACC_GOLDMINE_URL,
    SUREBETS_URL,
    __version__,
    b58decode,
    fetch_goldmine_beacon,
    fetch_goldmine_games,
    fetch_goldmine_hot,
    fetch_goldmine_mesh,
    fetch_holosol_combos,
    fetch_holosol_pulse,
    fetch_holosol_pulse_loop,
    fetch_surebets_activity,
    fetch_surebets_games,
    fetch_surebets_live,
    get_live_endpoints,
)
from kash_longtail.cli import main as cli_main


class _MockLiveHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args: object) -> None:
        return

    def do_GET(self) -> None:
        routes = {
            "/api/x402/games": {"schema": "holosol.game.v1", "modularVaults": list(LIVE_KASH_SBPFV3_VAULTS)},
            "/api/hot": {"ok": True, "route": "hot", "markets": 15},
            "/api/beacon": {"ok": True, "route": "beacon", "slot": 481151462},
            "/api/mesh": {"ok": True, "route": "mesh", "twoSidedLiveCount": 10},
            "/api/surebets": {"ok": True, "route": "surebets", "surebets": []},
            "/api/activity": {"ok": True, "route": "activity", "receipts": []},
            "/api/x402/combos": {"schema": "holosol.combos.v1", "playableCount": 6},
            "/pulse/api/snapshot": {"ok": True, "route": "pulse-snapshot", "origins": 13},
            "/pulse/api/loop": {"ok": True, "route": "pulse-loop"},
        }
        payload = routes.get(self.path)
        if payload is None:
            self.send_response(404)
            self.end_headers()
            return
        raw = json.dumps(payload).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


class TestKashLongtailV020(unittest.TestCase):
    def test_version_lean_proofs_and_default_rpc(self) -> None:
        self.assertEqual(__version__, "0.1.5")
        self.assertEqual(LEAN_THEOREM_COUNT, 459)
        self.assertEqual(LEAN_ZERO_CHEAT_PROOF_COUNT, 459)
        self.assertEqual(LEAN_PROOF_VERIFIERS, ("nanoda", "con-ron"))
        self.assertEqual(DEFAULT_RPC_URL, "https://rpc.holosol.xyz")
        self.assertEqual(HOLOSOL_RPC_URL, "https://rpc.holosol.xyz")
        self.assertEqual(STACC_GOLDMINE_URL, "https://staccgoldmine.fun")
        self.assertEqual(SUREBETS_URL, "https://surebets.fun")
        self.assertEqual(HOLOSOL_COMBOS_URL, "https://holosol-combos.jarettrsdunn.workers.dev/api/x402/combos")
        self.assertEqual(HOLOSOL_PULSE_URL, "https://holosol.xyz/pulse")

    def test_live_modular_programs_and_nine_sbpfv3_vaults(self) -> None:
        self.assertEqual(len(LIVE_MODULAR_SBPFV3_PROGRAMS), 6)
        self.assertEqual(len(LIVE_KASH_SBPFV3_VAULTS), 9)
        self.assertEqual(len(b58decode(BLENDER_BINARY_PROGRAM_ID)), 32)
        self.assertEqual(len(b58decode(BLENDER_BINARY_GENESIS_MARKET)), 32)

        prog_ids = {p["program_id"] for p in LIVE_MODULAR_SBPFV3_PROGRAMS}
        self.assertEqual(len(prog_ids), 6)
        for pid in prog_ids:
            self.assertEqual(len(b58decode(pid)), 32)

        vault_pdas = set()
        for v in LIVE_KASH_SBPFV3_VAULTS:
            self.assertTrue(v["id"].startswith("kash_"))
            self.assertTrue(v["live"])
            self.assertIn(v["program_id"], prog_ids)
            self.assertEqual(len(b58decode(v["pda"])), 32)
            self.assertGreater(v["slot"], 481_000_000)
            vault_pdas.add(v["pda"])
        self.assertEqual(len(vault_pdas), 9)

        self.assertEqual(len(LIVE_MAINNET_BOOTSTRAP_REGISTRY["modular_programs"]), 6)
        self.assertEqual(len(LIVE_MAINNET_BOOTSTRAP_REGISTRY["modular_vaults"]), 9)
        self.assertEqual(LIVE_MAINNET_BOOTSTRAP_REGISTRY["lean_proofs"]["count"], 459)

    def test_live_helpers_and_cli_against_mock_server(self) -> None:
        srv = ThreadingHTTPServer(("127.0.0.1", 0), _MockLiveHandler)
        port = srv.server_address[1]
        base = f"http://127.0.0.1:{port}"
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            self.assertEqual(len(fetch_goldmine_games(base)["modularVaults"]), 9)
            self.assertEqual(fetch_goldmine_hot(base)["route"], "hot")
            self.assertEqual(fetch_goldmine_beacon(base)["route"], "beacon")
            self.assertEqual(fetch_goldmine_mesh(base)["twoSidedLiveCount"], 10)
            self.assertEqual(fetch_surebets_games(base)["schema"], "holosol.game.v1")
            self.assertEqual(fetch_surebets_live(base)["route"], "surebets")
            self.assertEqual(fetch_surebets_activity(base)["route"], "activity")
            self.assertEqual(fetch_holosol_combos(f"{base}/api/x402/combos")["playableCount"], 6)
            self.assertEqual(fetch_holosol_pulse(f"{base}/pulse/api/snapshot")["origins"], 13)
            self.assertEqual(fetch_holosol_pulse_loop(f"{base}/pulse/api/loop")["route"], "pulse-loop")

            # CLI smoke tests
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = cli_main(["vaults", "--json"])
            self.assertEqual(rc, 0)
            parsed = json.loads(buf.getvalue())
            self.assertEqual(parsed["live_kash_sbpfv3_vault_count"], 9)
            self.assertEqual(parsed["lean_proofs"]["count"], 459)
            self.assertEqual(parsed["default_rpc_url"], "https://rpc.holosol.xyz")

            for argv in (
                ["goldmine", "--feed", "games", "--url", base, "--json"],
                ["surebets", "--feed", "live", "--url", base, "--json"],
                ["combos", "--url", f"{base}/api/x402/combos", "--json"],
                ["pulse", "--url", f"{base}/pulse/api/snapshot", "--json"],
            ):
                b2 = io.StringIO()
                with contextlib.redirect_stdout(b2):
                    self.assertEqual(cli_main(argv), 0)
                self.assertIsInstance(json.loads(b2.getvalue()), dict)
        finally:
            srv.shutdown()
            srv.server_close()

        ep = get_live_endpoints()
        self.assertEqual(ep["live_kash_sbpfv3_vault_count"], 9)
        self.assertEqual(ep["modular_sbpfv3_program_count"], 6)

    def test_holosol_rpc_env_and_trial_key_bootstrap(self) -> None:
        import os
        from unittest import mock
        from kash_longtail import (
            AICHAT_API_BASE,
            HOLOSOL_EVM_RPC_TEMPLATE,
            HOLOSOL_TRIAL_KEY_URL,
            claim_holosol_trial_key,
            get_holosol_evm_rpc_url,
            resolve_solana_rpc_url,
        )
        from kash_longtail import mainnet as mainnet_mod

        mainnet_mod._reset_trial_cache()
        self.assertEqual(HOLOSOL_TRIAL_KEY_URL, "https://holosol.xyz/api/trial-key")
        self.assertEqual(HOLOSOL_EVM_RPC_TEMPLATE, "https://holosol.xyz/evm/{chain}")
        self.assertEqual(AICHAT_API_BASE, "https://aichat.fyi/v1")

        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("SOLANA_RPC_URL", None)
            os.environ.pop("HOLOSOL_API_KEY", None)
            self.assertEqual(resolve_solana_rpc_url(), "https://rpc.holosol.xyz")
            self.assertEqual(get_holosol_evm_rpc_url("base"), "https://holosol.xyz/evm/base")

        with mock.patch.dict(os.environ, {"HOLOSOL_API_KEY": "hs_kash_test_1"}, clear=False):
            os.environ.pop("SOLANA_RPC_URL", None)
            self.assertEqual(resolve_solana_rpc_url(), "https://holosol.xyz/s/hs_kash_test_1")
            self.assertEqual(get_holosol_evm_rpc_url("base"), "https://holosol.xyz/s/hs_kash_test_1/evm/base")

        with mock.patch.dict(os.environ, {"SOLANA_RPC_URL": "https://custom.solana.example"}, clear=False):
            self.assertEqual(resolve_solana_rpc_url(), "https://custom.solana.example")

        # Mock POST /api/trial-key
        class _TrialHandler(BaseHTTPRequestHandler):
            def log_message(self, fmt: str, *args: object) -> None:
                return

            def do_POST(self) -> None:
                if self.path == "/api/trial-key":
                    raw = json.dumps({"ok": True, "trialKey": "hs_trial_kash", "sessionUrl": "https://holosol.xyz/s/hs_trial_kash"}).encode()
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(raw)))
                    self.end_headers()
                    self.wfile.write(raw)
                    return
                self.send_response(404)
                self.end_headers()

        srv = ThreadingHTTPServer(("127.0.0.1", 0), _TrialHandler)
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            mainnet_mod._reset_trial_cache()
            url = claim_holosol_trial_key(trial_url=f"http://127.0.0.1:{srv.server_address[1]}/api/trial-key")
            self.assertEqual(url, "https://holosol.xyz/s/hs_trial_kash")
        finally:
            srv.shutdown()
            srv.server_close()

    def test_readme_and_pyproject_hygiene(self) -> None:
        root = Path(__file__).resolve().parent.parent
        for fn in ("README.md", "CHANGELOG.md", "pyproject.toml"):
            txt = (root / fn).read_text(encoding="utf-8")
            self.assertNotIn("\u2014", txt, f"em dash in {fn}")
            self.assertNotIn("\u2013", txt, f"en dash in {fn}")
            self.assertNotIn("ver" + "cel", txt.lower())
            self.assertNotIn("fomo" + "x402", txt.lower())
            ips = re.findall(r"\b(?:\d{1,3}\.){3}\d{1,3}\b", txt)
            public_ips = [ip for ip in ips if not ip.startswith(("127.", "0."))]
            self.assertEqual(public_ips, [], f"public IP in {fn}: {public_ips}")

    def test_import_and_resolve_make_zero_network_calls(self) -> None:
        import importlib
        import urllib.request
        from unittest import mock

        from kash_longtail import mainnet as mainnet_mod

        with mock.patch.object(urllib.request, "urlopen", side_effect=AssertionError("network call on import")):
            importlib.reload(mainnet_mod)
            self.assertEqual(mainnet_mod.resolve_solana_rpc_url(), "https://rpc.holosol.xyz")

    def test_sticky_public_fallback_zero_repeat_402s(self) -> None:
        import urllib.error
        from unittest import mock

        from kash_longtail import mainnet as mainnet_mod

        mainnet_mod._reset_trial_cache()
        hits: list[str] = []

        def fake_single(url: str, method: str, params: list, retries: int = 3) -> object:
            hits.append(url)
            if url == mainnet_mod.HOLOSOL_RPC_URL:
                raise urllib.error.HTTPError(url, 402, "Payment Required", {}, None)
            if url == "https://holosol.xyz/s/hs_trial_kash":
                if getattr(fake_single, "exhausted", False):
                    raise urllib.error.HTTPError(url, 402, "Payment Required", {}, None)
                return 600001
            return 600002

        with (
            mock.patch.object(mainnet_mod, "_rpc_post_single", side_effect=fake_single),
            mock.patch.object(mainnet_mod, "claim_holosol_trial_key", return_value="https://holosol.xyz/s/hs_trial_kash") as claim_mock,
        ):
            # Call 1 hits rpc.holosol.xyz -> 402 -> claims trial -> retries session URL
            self.assertEqual(mainnet_mod._rpc_post(DEFAULT_RPC_URL, "getSlot", []), 600001)
            # Simulate cached trial stored by claim_holosol_trial_key
            mainnet_mod._CACHED_TRIAL_SESSION_URL = "https://holosol.xyz/s/hs_trial_kash"
            mainnet_mod._CACHED_TRIAL_TS = __import__("time").monotonic()
            # Call 2 goes directly to trial session URL (0 hits to rpc.holosol.xyz)
            hits.clear()
            self.assertEqual(mainnet_mod._rpc_post(DEFAULT_RPC_URL, "getSlot", []), 600001)
            self.assertEqual(hits, ["https://holosol.xyz/s/hs_trial_kash"])

            # Trial exhausted -> trips sticky fallback latch -> public RPC
            fake_single.exhausted = True  # type: ignore[attr-defined]
            hits.clear()
            self.assertEqual(mainnet_mod._rpc_post(DEFAULT_RPC_URL, "getSlot", []), 600002)
            self.assertTrue(mainnet_mod.is_sticky_public_fallback_active())

            # Call 2 & Call 3 go directly to public RPC with 0 fetches to rpc.holosol.xyz or trial claim
            hits.clear()
            before_claims = claim_mock.call_count
            self.assertEqual(mainnet_mod._rpc_post(DEFAULT_RPC_URL, "getSlot", []), 600002)
            self.assertEqual(mainnet_mod._rpc_post(DEFAULT_RPC_URL, "getSlot", []), 600002)
            self.assertEqual(hits, ["https://api.mainnet-beta.solana.com", "https://api.mainnet-beta.solana.com"])
            self.assertEqual(claim_mock.call_count, before_claims)


if __name__ == "__main__":
    unittest.main()
