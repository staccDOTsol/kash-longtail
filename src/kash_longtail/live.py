"""Pure-stdlib live endpoint helpers for staccgoldmine.fun, surebets.fun, Holosol Combos, and Holosol Pulse.

Zero external dependencies. Strictly read-only HTTP GET clients: never handles
private keys, never signs transactions, and never broadcasts to mainnet.
"""

from __future__ import annotations

import json
from typing import Any, Dict
import urllib.request

from .mainnet import DEFAULT_RPC_URL, KASH_MAINNET_PROGRAM_ID
from .registry import (
    BLENDER_BINARY_GENESIS_MARKET,
    BLENDER_BINARY_PROGRAM_ID,
    LIVE_KASH_SBPFV3_VAULTS,
    LIVE_MODULAR_SBPFV3_PROGRAMS,
)
from .txv1 import (
    HOLOSOL_COMBOS_URL,
    HOLOSOL_PULSE_LOOP_URL,
    HOLOSOL_PULSE_SNAPSHOT_URL,
    HOLOSOL_PULSE_URL,
    HOLOSOL_RPC_URL,
    LEAN_PROOF_VERIFIERS,
    LEAN_THEOREM_COUNT,
    STACC_GOLDMINE_URL,
    SUREBETS_URL,
)

USER_AGENT = "kash-longtail-py/0.3.0"


def _http_get_json(url: str, *, timeout: float = 15.0) -> Dict[str, Any]:
    req = urllib.request.Request(
        url,
        headers={
            "Accept": "application/json",
            "User-Agent": USER_AGENT,
        },
        method="GET",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8")
    parsed = json.loads(raw)
    if isinstance(parsed, dict):
        return parsed
    return {"data": parsed}


def fetch_goldmine_games(base_url: str = STACC_GOLDMINE_URL, *, timeout: float = 15.0) -> Dict[str, Any]:
    """Fetch live staccgoldmine.fun x402 scoreboard, modular sBPFv3 programs, and 9 live vault PDAs."""
    return _http_get_json(f"{base_url.rstrip('/')}/api/x402/games", timeout=timeout)


def fetch_goldmine_hot(base_url: str = STACC_GOLDMINE_URL, *, timeout: float = 15.0) -> Dict[str, Any]:
    """Fetch live Kash mainnet payout multipliers, reserve pots, and edge deltas."""
    return _http_get_json(f"{base_url.rstrip('/')}/api/hot", timeout=timeout)


def fetch_goldmine_beacon(base_url: str = STACC_GOLDMINE_URL, *, timeout: float = 15.0) -> Dict[str, Any]:
    """Fetch unsigned-tx Kash opportunity beacon + slot + capability readout."""
    return _http_get_json(f"{base_url.rstrip('/')}/api/beacon", timeout=timeout)


def fetch_goldmine_mesh(base_url: str = STACC_GOLDMINE_URL, *, timeout: float = 15.0) -> Dict[str, Any]:
    """Fetch live 10/10 2-sided POL + locked boundary LP mesh state."""
    return _http_get_json(f"{base_url.rstrip('/')}/api/mesh", timeout=timeout)


def fetch_surebets_games(base_url: str = SUREBETS_URL, *, timeout: float = 15.0) -> Dict[str, Any]:
    """Fetch surebets.fun holosol.game.v1 scoreboard and blender_binary pm-AMM metadata."""
    return _http_get_json(f"{base_url.rstrip('/')}/api/x402/games", timeout=timeout)


def fetch_surebets_live(base_url: str = SUREBETS_URL, *, timeout: float = 15.0) -> Dict[str, Any]:
    """Fetch live verifiable positive-EV surebets and Dutching splits."""
    return _http_get_json(f"{base_url.rstrip('/')}/api/surebets", timeout=timeout)


def fetch_surebets_activity(base_url: str = SUREBETS_URL, *, timeout: float = 15.0) -> Dict[str, Any]:
    """Fetch verified Solana mainnet atomic lock receipts from surebets.fun."""
    return _http_get_json(f"{base_url.rstrip('/')}/api/activity", timeout=timeout)


def fetch_holosol_combos(url: str = HOLOSOL_COMBOS_URL, *, timeout: float = 15.0) -> Dict[str, Any]:
    """Fetch live cross-venue Holosol x402 combos graph and playable strategies."""
    return _http_get_json(url, timeout=timeout)


def fetch_holosol_pulse(url: str = HOLOSOL_PULSE_SNAPSHOT_URL, *, timeout: float = 15.0) -> Dict[str, Any]:
    """Fetch live Holosol Pulse ecosystem telemetry snapshot across all origins."""
    return _http_get_json(url, timeout=timeout)


def fetch_holosol_pulse_loop(url: str = HOLOSOL_PULSE_LOOP_URL, *, timeout: float = 15.0) -> Dict[str, Any]:
    """Fetch live Holosol Pulse feedback loop metrics."""
    return _http_get_json(url, timeout=timeout)


def get_live_endpoints() -> Dict[str, Any]:
    """Return canonical offline summary of live endpoints, default RPC, 459 Lean proofs, and 9 sBPFv3 vaults."""
    return {
        "default_rpc_url": DEFAULT_RPC_URL,
        "holosol_rpc_url": HOLOSOL_RPC_URL,
        "staccgoldmine_url": STACC_GOLDMINE_URL,
        "surebets_url": SUREBETS_URL,
        "holosol_combos_url": HOLOSOL_COMBOS_URL,
        "holosol_pulse_url": HOLOSOL_PULSE_URL,
        "holosol_pulse_snapshot_url": HOLOSOL_PULSE_SNAPSHOT_URL,
        "holosol_pulse_loop_url": HOLOSOL_PULSE_LOOP_URL,
        "kash_mainnet_program_id": KASH_MAINNET_PROGRAM_ID,
        "blender_binary_program_id": BLENDER_BINARY_PROGRAM_ID,
        "blender_binary_genesis_market": BLENDER_BINARY_GENESIS_MARKET,
        "lean_proofs": {
            "count": LEAN_THEOREM_COUNT,
            "sorry": 0,
            "verifiers": list(LEAN_PROOF_VERIFIERS),
        },
        "modular_sbpfv3_program_count": len(LIVE_MODULAR_SBPFV3_PROGRAMS),
        "live_kash_sbpfv3_vault_count": len(LIVE_KASH_SBPFV3_VAULTS),
        "modular_programs": list(LIVE_MODULAR_SBPFV3_PROGRAMS),
        "modular_vaults": list(LIVE_KASH_SBPFV3_VAULTS),
    }
