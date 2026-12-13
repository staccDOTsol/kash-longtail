"""Locked-LP + 6-Edge 12Nqk2jy Orca POL + 12-Leg Kash N x N Arb Induction Graph.

Exact Python parity mirror of sdk/src/programs/mesh.ts. Ranks all 15 closed
arbitrage cycles strictly by stacc fee capture velocity across:
  - 3 permanently locked boundary LP pools (96.63% to 100% stacc fee share):
    Meteora DAMM v1 8Pnv6wtW (USDC/SOL, 100%), GMHYkP8i (USDT/SOL, 99.86%),
    Raydium LockCPMM HMbiYcA9 (WSOL/JAR, 96.63%).
  - 6 grandfathered 12Nqk2jy 0%-DAO-cut Orca POL CLMM pools (WSOL, USDC, USDT,
    JAR, toro-kSH, bKSH-PUMP) paired with HQUDtkKd (20 bp T22 transfer fee).
  - 12 live Kash Pump.fun creator markets (#1153..#1180) + flagship #1153 toro-kSH.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence

from .registry import (
    LIVE_BASKET_PUMP_LEGS,
    LIVE_MAINNET_BOOTSTRAP_REGISTRY,
    LOCKED_BOUNDARY_LP_POOLS,
    ORCA_POL_MESH_CONFIG,
    ORCA_POL_MESH_EDGES,
)


def _js_round(value: float) -> int:
    """Match JavaScript Math.round half-up tie breaking."""
    return int(math.floor(value + 0.5))


def _js_round2(value: float) -> float:
    return math.floor(value * 100.0 + 0.5) / 100.0


def estimate_optimal_orca_fee_rate(
    volatility_bps_per_hour: float,
    locked_pool_tvl_usd: float,
    t22_fee_bps: float = 20.0,
) -> Dict[str, Any]:
    """Recommend an Orca set_fee_rate parameter (in hundredths of a basis point,
    range 100..60_000 where 10_000 = 100 bps) for stacc's grandfathered
    12Nqk2jy 0%-DAO-cut WhirlpoolsConfig.
    """
    vol = max(10.0, min(2000.0, float(volatility_bps_per_hour)))
    t22 = max(0.0, float(t22_fee_bps))
    target_bps = _js_round(vol * 0.55 - t22 * 0.25)
    if locked_pool_tvl_usd >= 5_000:
        target_bps = max(30, target_bps)
    clamped_bps = max(25, min(250, target_bps))
    regime = "surge" if vol >= 220 else ("active" if vol >= 80 else "calm")
    return {
        "fee_rate_hundredths_bps": clamped_bps * 100,
        "fee_bps": clamped_bps,
        "regime": regime,
    }


def _edge_by_key(key: str) -> Dict[str, Any]:
    for edge in ORCA_POL_MESH_EDGES:
        if edge["key"] == key:
            return edge
    raise ValueError(f"Missing Orca POL edge: {key}")


def _locked_by_id(pool_id: str) -> Dict[str, Any]:
    for pool in LOCKED_BOUNDARY_LP_POOLS:
        if pool["id"] == pool_id:
            return pool
    raise ValueError(f"Missing locked boundary pool: {pool_id}")


def _score_cycle(
    *,
    cycle_id: str,
    name: str,
    hops: Sequence[Dict[str, Any]],
    locked_pool: Optional[Dict[str, Any]],
    base_daily_volume_usd: float,
    volatility_bps_per_hour: float,
    suggested_trade_usd: float,
) -> Dict[str, Any]:
    total_fee_bps = 0.0
    stacc_weighted_bps = 0.0
    t22_burn_bps = 0.0
    orca_pool_addresses: List[str] = []

    for h in hops:
        total_fee_bps += float(h["fee_bps"]) + float(h["t22_fee_bps"])
        stacc_weighted_bps += (float(h["fee_bps"]) * float(h["stacc_fee_share_bps"])) / 10_000.0 + float(h["t22_fee_bps"])
        t22_burn_bps += float(h["t22_fee_bps"])
        if h["venue"] == "orca-12nqk2jy":
            orca_pool_addresses.append(str(h["pool"]))

    stacc_effective_fee_capture_bps = _js_round2(stacc_weighted_bps)
    velocity = _js_round2(base_daily_volume_usd * (stacc_effective_fee_capture_bps / 10_000.0))
    optimal = estimate_optimal_orca_fee_rate(
        volatility_bps_per_hour=volatility_bps_per_hour,
        locked_pool_tvl_usd=float(locked_pool["tvl_usd"]) if locked_pool is not None else 1_000.0,
        t22_fee_bps=t22_burn_bps,
    )

    return {
        "id": cycle_id,
        "name": name,
        "hops": list(hops),
        "locked_pool_id": locked_pool["id"] if locked_pool is not None else None,
        "locked_pool_address": locked_pool["pool"] if locked_pool is not None else None,
        "orca_pool_addresses": orca_pool_addresses,
        "total_fee_bps": _js_round2(total_fee_bps),
        "stacc_effective_fee_capture_bps": stacc_effective_fee_capture_bps,
        "t22_burn_bps": int(t22_burn_bps) if float(t22_burn_bps).is_integer() else t22_burn_bps,
        "estimated_daily_arb_volume_usd": _js_round(base_daily_volume_usd),
        "fee_capture_velocity_usd_per_day": velocity,
        "recommended_orca_fee_rate_hundredths_bps": optimal["fee_rate_hundredths_bps"],
        "suggested_trade_usd": suggested_trade_usd,
    }


def build_locked_lp_arb_mesh(
    *,
    orca_fee_bps: Optional[float] = None,
    volatility_bps_per_hour: float = 90.0,
    daily_turnover_multiple: float = 1.5,
    tick_spacing: int = 256,
) -> Dict[str, Any]:
    """Construct and rank all 15 closed arbitrage cycles across stacc's 3 locked
    boundary LP pools, 6-edge 12Nqk2jy Orca POL mesh, flagship #1153 toro-kSH,
    and 12-leg bKSH-PUMP Kash basket, sorted by fee_capture_velocity_usd_per_day descending.
    """
    ts = 64 if int(tick_spacing) == 64 else 256
    eff_orca_fee_bps = float(orca_fee_bps) if orca_fee_bps is not None else (50.0 if ts == 64 else 100.0)
    vol = float(volatility_bps_per_hour)
    turn = float(daily_turnover_multiple)

    def pool_addr(key: str) -> str:
        edge = _edge_by_key(key)
        return str(edge["whirlpool_ts64"] if ts == 64 else edge["whirlpool_ts256"])

    p_usdc_sol = _locked_by_id("meteora-usdc-sol")
    p_usdt_sol = _locked_by_id("meteora-usdt-sol")
    p_wsol_jar = _locked_by_id("raydium-wsol-jar")

    wrap_1153_vault = LIVE_MAINNET_BOOTSTRAP_REGISTRY["stack1_market_1153"]["wrap_yes_20bp"]["vault"]
    basket_vault = LIVE_MAINNET_BOOTSTRAP_REGISTRY["stack2_basket_pump"]["vault"]

    cycles: List[Dict[str, Any]] = [
        # 1. Primary 100%-locked Meteora USDC/SOL <-> Orca USDC/HQUD <-> Orca WSOL/HQUD
        _score_cycle(
            cycle_id="tri-8pnv-usdc-wsol-pol",
            name="8Pnv6wtW USDC/SOL <-> Orca USDC/HQUD <-> Orca WSOL/HQUD",
            locked_pool=p_usdc_sol,
            base_daily_volume_usd=p_usdc_sol["tvl_usd"] * turn * 1.4,
            volatility_bps_per_hour=vol,
            suggested_trade_usd=250,
            hops=[
                {
                    "venue": "meteora-damm-v1",
                    "pool": p_usdc_sol["pool"],
                    "in_symbol": "USDC",
                    "out_symbol": "WSOL",
                    "fee_bps": p_usdc_sol["pool_fee_bps"],
                    "stacc_fee_share_bps": p_usdc_sol["stacc_fee_share_bps"],
                    "t22_fee_bps": 0,
                },
                {
                    "venue": "orca-12nqk2jy",
                    "pool": pool_addr("wsol"),
                    "in_symbol": "WSOL",
                    "out_symbol": "HQUD",
                    "fee_bps": eff_orca_fee_bps,
                    "stacc_fee_share_bps": 10_000,
                    "t22_fee_bps": 20,
                },
                {
                    "venue": "orca-12nqk2jy",
                    "pool": pool_addr("usdc"),
                    "in_symbol": "HQUD",
                    "out_symbol": "USDC",
                    "fee_bps": eff_orca_fee_bps,
                    "stacc_fee_share_bps": 10_000,
                    "t22_fee_bps": 20,
                },
            ],
        ),
        # 2. Primary 96.63%-locked Raydium WSOL/JAR (660 bp JAR T22) <-> Orca JAR/HQUD <-> Orca WSOL/HQUD
        _score_cycle(
            cycle_id="tri-hmbi-wsol-jar-pol",
            name="HMbiYcA9 WSOL/JAR <-> Orca JAR/HQUD <-> Orca WSOL/HQUD",
            locked_pool=p_wsol_jar,
            base_daily_volume_usd=p_wsol_jar["tvl_usd"] * turn * 0.9,
            volatility_bps_per_hour=vol * 1.6,
            suggested_trade_usd=200,
            hops=[
                {
                    "venue": "raydium-lock-cpmm",
                    "pool": p_wsol_jar["pool"],
                    "in_symbol": "WSOL",
                    "out_symbol": "JAR",
                    "fee_bps": p_wsol_jar["pool_fee_bps"],
                    "stacc_fee_share_bps": p_wsol_jar["stacc_fee_share_bps"],
                    "t22_fee_bps": 660,
                },
                {
                    "venue": "orca-12nqk2jy",
                    "pool": pool_addr("jar"),
                    "in_symbol": "JAR",
                    "out_symbol": "HQUD",
                    "fee_bps": eff_orca_fee_bps,
                    "stacc_fee_share_bps": 10_000,
                    "t22_fee_bps": 20,
                },
                {
                    "venue": "orca-12nqk2jy",
                    "pool": pool_addr("wsol"),
                    "in_symbol": "HQUD",
                    "out_symbol": "WSOL",
                    "fee_bps": eff_orca_fee_bps,
                    "stacc_fee_share_bps": 10_000,
                    "t22_fee_bps": 20,
                },
            ],
        ),
        # 3. Primary 99.86%-locked Meteora USDT/SOL <-> Orca USDT/HQUD <-> Orca WSOL/HQUD
        _score_cycle(
            cycle_id="tri-gmhy-usdt-wsol-pol",
            name="GMHYkP8i USDT/SOL <-> Orca USDT/HQUD <-> Orca WSOL/HQUD",
            locked_pool=p_usdt_sol,
            base_daily_volume_usd=p_usdt_sol["tvl_usd"] * turn * 1.3,
            volatility_bps_per_hour=vol,
            suggested_trade_usd=250,
            hops=[
                {
                    "venue": "meteora-damm-v1",
                    "pool": p_usdt_sol["pool"],
                    "in_symbol": "USDT",
                    "out_symbol": "WSOL",
                    "fee_bps": p_usdt_sol["pool_fee_bps"],
                    "stacc_fee_share_bps": p_usdt_sol["stacc_fee_share_bps"],
                    "t22_fee_bps": 0,
                },
                {
                    "venue": "orca-12nqk2jy",
                    "pool": pool_addr("wsol"),
                    "in_symbol": "WSOL",
                    "out_symbol": "HQUD",
                    "fee_bps": eff_orca_fee_bps,
                    "stacc_fee_share_bps": 10_000,
                    "t22_fee_bps": 20,
                },
                {
                    "venue": "orca-12nqk2jy",
                    "pool": pool_addr("usdt"),
                    "in_symbol": "HQUD",
                    "out_symbol": "USDT",
                    "fee_bps": eff_orca_fee_bps,
                    "stacc_fee_share_bps": 10_000,
                    "t22_fee_bps": 20,
                },
            ],
        ),
        # 4. Dual Locked-LP Stable Quad
        _score_cycle(
            cycle_id="quad-8pnv-gmhy-stable-pol",
            name="8Pnv6wtW USDC/SOL <-> GMHYkP8i SOL/USDT <-> Orca USDT/USDC POL",
            locked_pool=p_usdc_sol,
            base_daily_volume_usd=(p_usdc_sol["tvl_usd"] + p_usdt_sol["tvl_usd"]) * turn * 0.85,
            volatility_bps_per_hour=vol,
            suggested_trade_usd=300,
            hops=[
                {
                    "venue": "meteora-damm-v1",
                    "pool": p_usdc_sol["pool"],
                    "in_symbol": "USDC",
                    "out_symbol": "WSOL",
                    "fee_bps": p_usdc_sol["pool_fee_bps"],
                    "stacc_fee_share_bps": p_usdc_sol["stacc_fee_share_bps"],
                    "t22_fee_bps": 0,
                },
                {
                    "venue": "meteora-damm-v1",
                    "pool": p_usdt_sol["pool"],
                    "in_symbol": "WSOL",
                    "out_symbol": "USDT",
                    "fee_bps": p_usdt_sol["pool_fee_bps"],
                    "stacc_fee_share_bps": p_usdt_sol["stacc_fee_share_bps"],
                    "t22_fee_bps": 0,
                },
                {
                    "venue": "orca-12nqk2jy",
                    "pool": pool_addr("usdt"),
                    "in_symbol": "USDT",
                    "out_symbol": "HQUD",
                    "fee_bps": eff_orca_fee_bps,
                    "stacc_fee_share_bps": 10_000,
                    "t22_fee_bps": 20,
                },
                {
                    "venue": "orca-12nqk2jy",
                    "pool": pool_addr("usdc"),
                    "in_symbol": "HQUD",
                    "out_symbol": "USDC",
                    "fee_bps": eff_orca_fee_bps,
                    "stacc_fee_share_bps": 10_000,
                    "t22_fee_bps": 20,
                },
            ],
        ),
        # 5. Locked USDC/SOL + Locked WSOL/JAR Dual Boundary Cascade
        _score_cycle(
            cycle_id="quad-8pnv-hmbi-usdc-jar-pol",
            name="8Pnv6wtW USDC/SOL <-> HMbiYcA9 WSOL/JAR <-> Orca JAR/USDC POL",
            locked_pool=p_wsol_jar,
            base_daily_volume_usd=p_wsol_jar["tvl_usd"] * turn * 0.65,
            volatility_bps_per_hour=vol * 1.4,
            suggested_trade_usd=150,
            hops=[
                {
                    "venue": "meteora-damm-v1",
                    "pool": p_usdc_sol["pool"],
                    "in_symbol": "USDC",
                    "out_symbol": "WSOL",
                    "fee_bps": p_usdc_sol["pool_fee_bps"],
                    "stacc_fee_share_bps": p_usdc_sol["stacc_fee_share_bps"],
                    "t22_fee_bps": 0,
                },
                {
                    "venue": "raydium-lock-cpmm",
                    "pool": p_wsol_jar["pool"],
                    "in_symbol": "WSOL",
                    "out_symbol": "JAR",
                    "fee_bps": p_wsol_jar["pool_fee_bps"],
                    "stacc_fee_share_bps": p_wsol_jar["stacc_fee_share_bps"],
                    "t22_fee_bps": 660,
                },
                {
                    "venue": "orca-12nqk2jy",
                    "pool": pool_addr("jar"),
                    "in_symbol": "JAR",
                    "out_symbol": "HQUD",
                    "fee_bps": eff_orca_fee_bps,
                    "stacc_fee_share_bps": 10_000,
                    "t22_fee_bps": 20,
                },
                {
                    "venue": "orca-12nqk2jy",
                    "pool": pool_addr("usdc"),
                    "in_symbol": "HQUD",
                    "out_symbol": "USDC",
                    "fee_bps": eff_orca_fee_bps,
                    "stacc_fee_share_bps": 10_000,
                    "t22_fee_bps": 20,
                },
            ],
        ),
        # 6. Flagship #1153 toro-kSH 20 bp Burn Triangle
        _score_cycle(
            cycle_id="tri-1153-toro-ksh-usdc-pol",
            name="Kash #1153 toro-kSH <-> Orca toro-kSH/HQUD <-> Orca USDC/HQUD",
            locked_pool=None,
            base_daily_volume_usd=2_400 * turn,
            volatility_bps_per_hour=vol * 1.3,
            suggested_trade_usd=100,
            hops=[
                {
                    "venue": "kash-monolith",
                    "pool": wrap_1153_vault,
                    "in_symbol": "USDC",
                    "out_symbol": "toro-kSH",
                    "fee_bps": 100,
                    "stacc_fee_share_bps": 9_000,
                    "t22_fee_bps": 20,
                },
                {
                    "venue": "orca-12nqk2jy",
                    "pool": pool_addr("toro-ksh"),
                    "in_symbol": "toro-kSH",
                    "out_symbol": "HQUD",
                    "fee_bps": eff_orca_fee_bps,
                    "stacc_fee_share_bps": 10_000,
                    "t22_fee_bps": 20,
                },
                {
                    "venue": "orca-12nqk2jy",
                    "pool": pool_addr("usdc"),
                    "in_symbol": "HQUD",
                    "out_symbol": "USDC",
                    "fee_bps": eff_orca_fee_bps,
                    "stacc_fee_share_bps": 10_000,
                    "t22_fee_bps": 20,
                },
            ],
        ),
        # 7. 12-Leg bKSH-PUMP Basket NAV Arb Triangle
        _score_cycle(
            cycle_id="tri-bksh-pump-12leg-usdc-pol",
            name="0x06 12-Leg bKSH-PUMP <-> Orca bKSH-PUMP/HQUD <-> Orca USDC/HQUD",
            locked_pool=None,
            base_daily_volume_usd=3_200 * turn,
            volatility_bps_per_hour=vol * 1.25,
            suggested_trade_usd=120,
            hops=[
                {
                    "venue": "kash-monolith",
                    "pool": basket_vault,
                    "in_symbol": "USDC",
                    "out_symbol": "bKSH-PUMP",
                    "fee_bps": 100,
                    "stacc_fee_share_bps": 9_000,
                    "t22_fee_bps": 0,
                },
                {
                    "venue": "orca-12nqk2jy",
                    "pool": pool_addr("bksh-pump"),
                    "in_symbol": "bKSH-PUMP",
                    "out_symbol": "HQUD",
                    "fee_bps": eff_orca_fee_bps,
                    "stacc_fee_share_bps": 10_000,
                    "t22_fee_bps": 20,
                },
                {
                    "venue": "orca-12nqk2jy",
                    "pool": pool_addr("usdc"),
                    "in_symbol": "HQUD",
                    "out_symbol": "USDC",
                    "fee_bps": eff_orca_fee_bps,
                    "stacc_fee_share_bps": 10_000,
                    "t22_fee_bps": 20,
                },
            ],
        ),
        # 8. Cross-Prediction Pair: toro-kSH #1153 <-> bKSH-PUMP via HQUD hub
        _score_cycle(
            cycle_id="tri-toro-ksh-bksh-pump-pol",
            name="toro-kSH #1153 <-> Orca HQUD <-> bKSH-PUMP 12-Leg Basket",
            locked_pool=None,
            base_daily_volume_usd=1_800 * turn,
            volatility_bps_per_hour=vol * 1.4,
            suggested_trade_usd=75,
            hops=[
                {
                    "venue": "orca-12nqk2jy",
                    "pool": pool_addr("toro-ksh"),
                    "in_symbol": "toro-kSH",
                    "out_symbol": "HQUD",
                    "fee_bps": eff_orca_fee_bps,
                    "stacc_fee_share_bps": 10_000,
                    "t22_fee_bps": 40,
                },
                {
                    "venue": "orca-12nqk2jy",
                    "pool": pool_addr("bksh-pump"),
                    "in_symbol": "HQUD",
                    "out_symbol": "bKSH-PUMP",
                    "fee_bps": eff_orca_fee_bps,
                    "stacc_fee_share_bps": 10_000,
                    "t22_fee_bps": 20,
                },
                {
                    "venue": "kash-monolith",
                    "pool": basket_vault,
                    "in_symbol": "bKSH-PUMP",
                    "out_symbol": "toro-kSH",
                    "fee_bps": 50,
                    "stacc_fee_share_bps": 9_000,
                    "t22_fee_bps": 20,
                },
            ],
        ),
        # 9. Locked USDT/SOL + Locked WSOL/JAR Cross-Boundary Cascade
        _score_cycle(
            cycle_id="quad-gmhy-hmbi-usdt-jar-pol",
            name="GMHYkP8i USDT/SOL <-> HMbiYcA9 WSOL/JAR <-> Orca JAR/USDT POL",
            locked_pool=p_usdt_sol,
            base_daily_volume_usd=p_usdt_sol["tvl_usd"] * turn * 0.55,
            volatility_bps_per_hour=vol * 1.35,
            suggested_trade_usd=150,
            hops=[
                {
                    "venue": "meteora-damm-v1",
                    "pool": p_usdt_sol["pool"],
                    "in_symbol": "USDT",
                    "out_symbol": "WSOL",
                    "fee_bps": p_usdt_sol["pool_fee_bps"],
                    "stacc_fee_share_bps": p_usdt_sol["stacc_fee_share_bps"],
                    "t22_fee_bps": 0,
                },
                {
                    "venue": "raydium-lock-cpmm",
                    "pool": p_wsol_jar["pool"],
                    "in_symbol": "WSOL",
                    "out_symbol": "JAR",
                    "fee_bps": p_wsol_jar["pool_fee_bps"],
                    "stacc_fee_share_bps": p_wsol_jar["stacc_fee_share_bps"],
                    "t22_fee_bps": 660,
                },
                {
                    "venue": "orca-12nqk2jy",
                    "pool": pool_addr("jar"),
                    "in_symbol": "JAR",
                    "out_symbol": "HQUD",
                    "fee_bps": eff_orca_fee_bps,
                    "stacc_fee_share_bps": 10_000,
                    "t22_fee_bps": 20,
                },
                {
                    "venue": "orca-12nqk2jy",
                    "pool": pool_addr("usdt"),
                    "in_symbol": "HQUD",
                    "out_symbol": "USDT",
                    "fee_bps": eff_orca_fee_bps,
                    "stacc_fee_share_bps": 10_000,
                    "t22_fee_bps": 20,
                },
            ],
        ),
        # 10. Locked 8Pnv6wtW + Kash #1153 WSOL-to-Prediction Arb
        _score_cycle(
            cycle_id="quad-8pnv-wsol-toro-ksh-pol",
            name="8Pnv6wtW USDC/SOL <-> Orca WSOL/HQUD <-> toro-kSH #1153",
            locked_pool=p_usdc_sol,
            base_daily_volume_usd=2_100 * turn,
            volatility_bps_per_hour=vol * 1.2,
            suggested_trade_usd=100,
            hops=[
                {
                    "venue": "meteora-damm-v1",
                    "pool": p_usdc_sol["pool"],
                    "in_symbol": "USDC",
                    "out_symbol": "WSOL",
                    "fee_bps": p_usdc_sol["pool_fee_bps"],
                    "stacc_fee_share_bps": p_usdc_sol["stacc_fee_share_bps"],
                    "t22_fee_bps": 0,
                },
                {
                    "venue": "orca-12nqk2jy",
                    "pool": pool_addr("wsol"),
                    "in_symbol": "WSOL",
                    "out_symbol": "HQUD",
                    "fee_bps": eff_orca_fee_bps,
                    "stacc_fee_share_bps": 10_000,
                    "t22_fee_bps": 20,
                },
                {
                    "venue": "orca-12nqk2jy",
                    "pool": pool_addr("toro-ksh"),
                    "in_symbol": "HQUD",
                    "out_symbol": "toro-kSH",
                    "fee_bps": eff_orca_fee_bps,
                    "stacc_fee_share_bps": 10_000,
                    "t22_fee_bps": 40,
                },
            ],
        ),
        # 11. Locked 8Pnv6wtW + 12-Leg bKSH-PUMP WSOL-to-Basket Arb
        _score_cycle(
            cycle_id="quad-8pnv-wsol-bksh-pump-pol",
            name="8Pnv6wtW USDC/SOL <-> Orca WSOL/HQUD <-> bKSH-PUMP 12-Leg",
            locked_pool=p_usdc_sol,
            base_daily_volume_usd=2_600 * turn,
            volatility_bps_per_hour=vol * 1.15,
            suggested_trade_usd=120,
            hops=[
                {
                    "venue": "meteora-damm-v1",
                    "pool": p_usdc_sol["pool"],
                    "in_symbol": "USDC",
                    "out_symbol": "WSOL",
                    "fee_bps": p_usdc_sol["pool_fee_bps"],
                    "stacc_fee_share_bps": p_usdc_sol["stacc_fee_share_bps"],
                    "t22_fee_bps": 0,
                },
                {
                    "venue": "orca-12nqk2jy",
                    "pool": pool_addr("wsol"),
                    "in_symbol": "WSOL",
                    "out_symbol": "HQUD",
                    "fee_bps": eff_orca_fee_bps,
                    "stacc_fee_share_bps": 10_000,
                    "t22_fee_bps": 20,
                },
                {
                    "venue": "orca-12nqk2jy",
                    "pool": pool_addr("bksh-pump"),
                    "in_symbol": "HQUD",
                    "out_symbol": "bKSH-PUMP",
                    "fee_bps": eff_orca_fee_bps,
                    "stacc_fee_share_bps": 10_000,
                    "t22_fee_bps": 20,
                },
            ],
        ),
    ]

    # 12..15. Individual Kash Creator Leg Basket-NAV Arbs (#1161, #1162, #1163, #1164)
    for leg in LIVE_BASKET_PUMP_LEGS[1:5]:
        mid = leg["market_id"]
        cycles.append(
            _score_cycle(
                cycle_id=f"leg-{mid}-bksh-pump-arb",
                name=f"Kash #{mid} kSH <-> 0x06 bKSH-PUMP <-> Orca HQUD",
                locked_pool=None,
                base_daily_volume_usd=900 * turn,
                volatility_bps_per_hour=vol * 1.1,
                suggested_trade_usd=50,
                hops=[
                    {
                        "venue": "kash-lmsr",
                        "pool": leg["ksh_mint"],
                        "in_symbol": "USDC",
                        "out_symbol": f"kSH-{mid}",
                        "fee_bps": 100,
                        "stacc_fee_share_bps": 9_000,
                        "t22_fee_bps": 0,
                    },
                    {
                        "venue": "kash-monolith",
                        "pool": basket_vault,
                        "in_symbol": f"kSH-{mid}",
                        "out_symbol": "bKSH-PUMP",
                        "fee_bps": 0,
                        "stacc_fee_share_bps": 10_000,
                        "t22_fee_bps": 0,
                    },
                    {
                        "venue": "orca-12nqk2jy",
                        "pool": pool_addr("bksh-pump"),
                        "in_symbol": "bKSH-PUMP",
                        "out_symbol": "HQUD",
                        "fee_bps": eff_orca_fee_bps,
                        "stacc_fee_share_bps": 10_000,
                        "t22_fee_bps": 20,
                    },
                ],
            )
        )

    cycles.sort(key=lambda c: c["fee_capture_velocity_usd_per_day"], reverse=True)

    return {
        "monolith_program_id": LIVE_MAINNET_BOOTSTRAP_REGISTRY["monolith"]["program_id"],
        "orca_config": ORCA_POL_MESH_CONFIG["whirlpools_config"],
        "fee_authority": ORCA_POL_MESH_CONFIG["fee_authority"],
        "locked_tvl_usd": sum(int(p["tvl_usd"]) for p in LOCKED_BOUNDARY_LP_POOLS),
        "cycle_count": len(cycles),
        "cycles": cycles,
    }
