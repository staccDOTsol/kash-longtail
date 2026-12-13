"""Console script kash-longtail-py: zero-key read-only Kash L2 CLI and 0x81 TransactionV1 4KB packer."""

from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Any, Dict, List, Optional

from . import __version__
from .capabilities import (
    MODULE_SPECS,
    VALID_MODULE_KEYS,
    ResolvedModuleTarget,
    discover_deployed_capabilities,
    resolve_module_target,
    resolve_protocol_config_target,
    resolve_renounced_pol_target,
)
from .curve import (
    BPS,
    WAD,
    buy,
    genesis,
    mul_div,
    sell,
    to_usdc,
    winning_payout_per_token_wad,
)
from .engines import (
    analytic_genesis_snipe,
    cancellation_crossover,
    creator_rebate_corridor,
    design_ladder_market,
    dispute_insurance_breakeven,
    genesis_snipe_exact,
    kset_cancel_crossover,
    kset_floor_wad,
    l1_vs_l2_distortion,
    levered_carry_apr_on_cost,
    nxn_induction_metrics,
    perp_manipulation_floor,
    post_freeze_carry_quote,
    simulate_kset_skewed_convexity,
    split_sell_rebate_report,
    unlevered_carry_apr,
)
from .live import (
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
from .mainnet import (
    DEFAULT_RPC_URL,
    fetch_creator_markets_mainnet,
    fetch_market_mainnet,
    rescue_scan_mainnet,
    scan_markets_mainnet,
)
from .mesh import (
    build_locked_lp_arb_mesh,
    estimate_optimal_orca_fee_rate,
)
from .registry import (
    LIVE_BASKET_PUMP_LEGS,
    LIVE_MAINNET_BOOTSTRAP_REGISTRY,
    LIVE_MAINNET_TOKEN_MINTS,
    LOCKED_BOUNDARY_LP_POOLS,
    ORCA_POL_MESH_CONFIG,
    ORCA_POL_MESH_EDGES,
    derive_orca_pol_mesh_pools,
)
from .txv1 import (
    ACTION_PRESET_MODULE_KEY,
    DEFAULT_DEADLINE,
    KASH_PROTOCOL_DEFAULT_PROGRAM_ID,
    KASH_PROTOCOL_MONOLITH_BYTES,
    KASH_PROTOCOL_MONOLITH_RENT_SOL_1X,
    KASH_PROTOCOL_MONOLITH_SHA256,
    LEAN_THEOREM_COUNT,
    STACC_GOLDMINE_URL,
    V0_MAX_TX_BYTES,
    V1_MAX_TX_BYTES,
    build_create_market_v1,
    build_orca_set_fee_rate_ix,
    derive_perp_market_pda,
    get_kash_protocol_program_id,
    inspect_transaction_v1_wire,
    pack_action_v1,
    pack_basket_mint_v1,
    pack_kset_mint_v1,
    pack_lending_withdraw_reserves_v1,
    pack_renounced_pol_coin_v1,
    pack_snapshot_market_frozen_v1,
    pack_toro_init_protocol_config_v1,
    pack_w5_split_sell_v1,
)
from .watch import (
    DEFAULT_LOCAL_SSE_URL,
    DEFAULT_SOLANA_WSS_URL,
    format_watch_event,
    watch_stream,
)


def _dump_json(obj: object) -> None:
    print(json.dumps(obj, indent=2, default=str))


def _cmd_scan(args: argparse.Namespace) -> int:
    res = scan_markets_mainnet(limit=args.limit, rpc_url=args.rpc)
    markets = res["markets"]
    if args.json:
        _dump_json(
            {
                "rpc_url": res["rpc_url"],
                "slot": res["slot"],
                "next_market_id": res["next_market_id"],
                "default_protocol_fee_bps": res["default_protocol_fee_bps"],
                "paused": res["paused"],
                "count": len(markets),
                "markets": [
                    {
                        "market_id": m.market_id,
                        "address": m.address,
                        "status": m.status,
                        "num_outcomes": m.num_outcomes,
                        "reserve_usdc": to_usdc(m.reserve_wad),
                        "volume_usdc": to_usdc(m.cumulative_volume_wad),
                        "lambda_wad": m.lambda_wad,
                        "skew_ratio_bps": m.skew_ratio_bps,
                        "max_ui_vs_l2_gap_bps": m.max_ui_vs_l2_gap_bps,
                        "unit_kset_floor_usdc": to_usdc(m.unit_kset_floor_wad),
                    }
                    for m in markets
                ],
            }
        )
        return 0

    print(
        f"Kash Mainnet Scan | slot={res['slot']} | nextId={res['next_market_id']} | "
        f"fee={res['default_protocol_fee_bps']}bps | paused={res['paused']} | markets={len(markets)}"
    )
    print(f"{'ID':>6}  {'Status':<9}  {'n':>3}  {'Reserve':>10}  {'Volume':>11}  {'Lambda':>8}  {'MaxGap':>8}  {'kSET/1':>8}")
    print("=" * 78)
    for m in markets:
        print(
            f"{m.market_id:>6}  {m.status:<9}  {m.num_outcomes:>3}  "
            f"${m.reserve_wad / WAD:>9.2f}  ${m.cumulative_volume_wad / WAD:>10.2f}  "
            f"{m.lambda_wad / WAD:>8.4f}  {m.max_ui_vs_l2_gap_bps:>5}bps  ${m.unit_kset_floor_wad / WAD:>7.4f}"
        )
    return 0


def _cmd_quote(args: argparse.Namespace) -> int:
    m = fetch_market_mainnet(args.market_id, rpc_url=args.rpc)
    curve = m.to_curve_market()
    if args.outcome < 0 or args.outcome >= m.num_outcomes:
        raise ValueError(f"outcome {args.outcome} out of range 0..{m.num_outcomes - 1}")
    if args.side == "buy":
        gross_usdc = int(args.amount) if args.raw else int(round(float(args.amount) * 1e6))
        nxt, tok = buy(curve, args.outcome, gross_usdc)
        win_pay = to_usdc(mul_div(tok, winning_payout_per_token_wad(nxt.reserve, nxt.supplies[args.outcome]), WAD))
        out = {
            "market_id": m.market_id,
            "side": "buy",
            "outcome": args.outcome,
            "gross_usdc": gross_usdc,
            "tokens_out_wad": tok,
            "lambda_after_wad": nxt.lam(),
            "post_buy_win_payout_usdc": win_pay,
            "winning_multiple": round(win_pay / gross_usdc, 4) if gross_usdc > 0 else 0.0,
        }
    else:
        tok_wad = int(args.amount) if args.raw else int(round(float(args.amount) * WAD))
        nxt, net_usdc = sell(curve, args.outcome, tok_wad)
        out = {
            "market_id": m.market_id,
            "side": "sell",
            "outcome": args.outcome,
            "tokens_in_wad": tok_wad,
            "net_usdc": net_usdc,
            "lambda_before_wad": curve.lam(),
            "lambda_after_wad": nxt.lam(),
        }
    if args.json:
        _dump_json(out)
    else:
        for k, v in out.items():
            print(f"{k}: {v}")
    return 0


def _cmd_kset(args: argparse.Namespace) -> int:
    m = fetch_market_mainnet(args.market_id, rpc_url=args.rpc)
    curve = m.to_curve_market()
    qty_wad = int(round(args.qty * WAD))
    ltv_bps = int(round(args.ltv * BPS))
    floor_wad = kset_floor_wad(curve.reserve, curve.aggregate, curve.n, qty_wad)
    sim = simulate_kset_skewed_convexity(curve, quantity_wad=qty_wad, ltv_bps=ltv_bps)
    cancel_x = kset_cancel_crossover(curve, quantity_wad=qty_wad)
    out = {
        "market_id": m.market_id,
        "n": curve.n,
        "ltv_bps": ltv_bps,
        "unconditional_floor_wad": floor_wad,
        "unconditional_floor_usdc": to_usdc(floor_wad),
        "gross_mint_cost_usdc": sim.gross_mint_cost_usdc,
        "post_mint_floor_usdc": sim.post_mint_floor_usdc,
        "max_safe_borrow_usdc": sim.max_safe_borrow_usdc,
        "net_equity_required_usdc": sim.net_equity_required_usdc,
        "effective_leverage_x": round(sim.effective_leverage_bps / BPS, 3),
        "floor_coverage_pct": round(sim.floor_coverage_bps / 100.0, 2),
        "max_underdog_multiple_x": round(sim.max_underdog_multiple_bps / BPS, 3),
        "cancel_bonus_vs_fav_pct": cancel_x["cancel_bonus_vs_fav_pct"],
    }
    if args.json:
        _dump_json(out)
    else:
        for k, v in out.items():
            print(f"{k}: {v}")
    return 0


def _cmd_distortion(args: argparse.Namespace) -> int:
    res = scan_markets_mainnet(limit=args.limit, rpc_url=args.rpc)
    ranked = []
    for m in res["markets"]:
        if m.status != "active" or m.halted or m.reserve_wad / WAD < args.min_reserve:
            continue
        d = l1_vs_l2_distortion(m.to_curve_market(), probe_usdc=5_000_000)
        for o in d["outcomes"]:
            if o["gap_bps"] > 0:
                ranked.append({"market_id": m.market_id, "n": m.num_outcomes, "reserve_usd": round(m.reserve_wad / WAD, 2), **o})
    ranked.sort(key=lambda r: r["gap_bps"], reverse=True)
    top = ranked[: args.top]
    if args.json:
        _dump_json({"slot": res["slot"], "ranked": top})
    else:
        print(f"Live Mainnet L1 vs L2 Distortion | slot={res['slot']} | top={len(top)}")
        for r in top:
            print(
                f"#{r['market_id']} out={r['outcome']}/{r['n']} res=${r['reserve_usd']:.2f} "
                f"P_UI={r['p_ui']*100:.2f}% L2_pi={r['l2_pi']*100:.2f}% gap=+{r['gap_bps']/100:.2f}pp "
                f"$5_mult={r['probe_multiple']:.2f}x"
            )
    return 0


def _cmd_carry(args: argparse.Namespace) -> int:
    m = fetch_market_mainnet(args.market_id, rpc_url=args.rpc)
    outcome = args.outcome if args.outcome is not None else max(range(m.num_outcomes), key=lambda i: m.supply_wad[i])
    q = post_freeze_carry_quote(
        reserve_wad=m.reserve_wad,
        winning_supply_wad=m.supply_wad[outcome],
        quantity_wad=int(round(args.qty * WAD)),
        discount_bps=args.discount_bps,
        lockup_hours=args.hours,
        borrow_apr_bps=int(round(args.borrow_apr * BPS)),
        dispute_insurance_bps=args.insurance_bps,
    )
    disc = args.discount_bps / BPS
    _, apr_u = unlevered_carry_apr(disc, float(args.hours))
    _, apr_l = levered_carry_apr_on_cost(disc, float(args.hours), args.ltv, args.borrow_apr)
    ins = dispute_insurance_breakeven(
        premium_rate=args.insurance_bps / BPS,
        cancel_prob=args.cancel_prob_bps / BPS,
        capital_share_pi=m.capital_shares_wad[outcome] / WAD,
    )
    out = {
        "market_id": m.market_id,
        "outcome": outcome,
        "quote": q,
        "unlevered_apr_pct": round(apr_u * 100.0, 2),
        "levered_cost_apr_pct": round(apr_l * 100.0, 2),
        "dispute_insurance": ins,
    }
    if args.json:
        _dump_json(out)
    else:
        print(f"Post-Freeze Carry | Market #{m.market_id} outcome={outcome} discount={args.discount_bps}bps window={args.hours}h")
        print(f"Par={q['par_redemption_usdc']/1e6:.4f} USDC | Bid={q['discounted_bid_usdc']/1e6:.4f} USDC | Net={q['net_carry_profit_usdc']/1e6:.4f} USDC")
        print(f"Unlevered APR={apr_u*100:.1f}% | Levered APR ({args.ltv*100:.0f}% LTV)={apr_l*100:.1f}%")
        print(f"Escrow solvency={ins['escrow_solvency_ratio']:.2f} | Cancel haircut={ins['cancel_haircut']*100:.2f}% | p_rev*={ins['breakeven_reversal_prob']*100:.3f}%")
    return 0


def _cmd_split_sell(args: argparse.Namespace) -> int:
    m0 = genesis(args.n, int(round(args.seed * 1e6)), fee_bps=args.fee_bps, sell_fee_bps=args.sell_fee_bps)
    m1, bought = buy(m0, 0, int(round(args.buy * 1e6)))
    exit_tok = int(bought * args.exit_frac)
    rep = split_sell_rebate_report(m1, 0, exit_tok, k_chunks=args.chunks, rebate_rate=args.rebate)
    tx_v1 = pack_w5_split_sell_v1(chunks=args.chunks, outcome=0, total_tokens_wad=exit_tok)
    out = {
        "report": rep,
        "tx_v1": {
            "version": "0x81",
            "total_bytes": tx_v1.total_bytes,
            "limit_bytes": V1_MAX_TX_BYTES,
            "v0_bytes": tx_v1.v0_equivalent_bytes,
            "fits_v1_limit": tx_v1.fits_v1_limit,
            "fits_v0_limit": tx_v1.fits_v0_limit,
        },
    }
    if args.json:
        _dump_json(out)
    else:
        print(f"W5 Split-Sell Self-Rebate (K={args.chunks}, exit={args.exit_frac*100:.0f}%, rebate={args.rebate*100:.0f}%)")
        print(f"Single-shot: ${rep['single_shot_net_usdc']/1e6:,.4f} | Split K={args.chunks}: ${rep['split_net_usdc']/1e6:,.4f} (+{rep['gain_bps']:.3f} bps, limit +{rep['continuous_limit_gain_bps']:.3f} bps)")
        print(f"0x81 TransactionV1 packing: {tx_v1.total_bytes} / {V1_MAX_TX_BYTES} B (v0 would be {tx_v1.v0_equivalent_bytes} / {V0_MAX_TX_BYTES} B, fitsV1={tx_v1.fits_v1_limit})")
    return 0


def _cmd_snipe(args: argparse.Namespace) -> int:
    exact = genesis_snipe_exact(args.n, int(round(args.seed * 1e6)), fee_bps=args.fee_bps, rebate_rate=args.rebate)
    ana = analytic_genesis_snipe(args.n, args.seed, fee_bps=args.fee_bps, rebate_rate=args.rebate)
    out = {"analytic": ana, "exact": exact}
    if args.json:
        _dump_json(out)
    else:
        print(f"W9 Optimal Genesis Snipe (n={args.n}, seed=${args.seed:.2f}, fee={args.fee_bps}bps, rebate={args.rebate*100:.0f}%)")
        print(f"Optimal Gross Buy X*: ${exact['gross_buy_usdc']/1e6:.4f} | Net Outlay: ${exact['net_outlay_usd']:.4f}")
        print(f"Net Profit: ${exact['net_profit_usd']:.4f} ({exact['seed_recovery_pct']:.2f}% seed recovery, {exact['roi_pct']:.2f}% ROI)")
        print(f"Zero-sum exact: {exact['zero_sum_exact']} | Treasury floor: ${ana['treasury_genesis_floor_usd']:.4f}")
    return 0


def _cmd_rebate(args: argparse.Namespace) -> int:
    cor = creator_rebate_corridor(args.rebate, args.fee_bps, args.sell_fee_bps, args.seed)
    if args.json:
        _dump_json(cor)
    else:
        for k, v in cor.items():
            print(f"{k}: {v}")
    return 0


def _cmd_cancel(args: argparse.Namespace) -> int:
    m = fetch_market_mainnet(args.market_id, rpc_url=args.rpc)
    curve = m.to_curve_market()
    prob_wad = int(round(args.win_prob * WAD))
    res = cancellation_crossover(curve.reserve, curve.aggregate, curve.supplies, args.outcome, WAD, prob_wad)
    kset_x = kset_cancel_crossover(curve, WAD)
    out = {"market_id": m.market_id, "single_leg": res, "kset": kset_x}
    if args.json:
        _dump_json(out)
    else:
        print(f"Cancel Crossover | Market #{m.market_id} outcome={args.outcome} win_prob={args.win_prob*100:.1f}%")
        print(f"Crossover threshold pi_i={res['crossover_win_prob_wad']/WAD*100:.3f}% | prefer_cancel={res['prefer_cancel']}")
        print(f"kSET cancel bonus vs favorite: {kset_x['cancel_bonus_vs_fav_pct']:+.2f}% (peak {(kset_x['theoretical_peak_ratio']-1)*100:+.2f}%)")
    return 0


def _cmd_creator(args: argparse.Namespace) -> int:
    markets = fetch_creator_markets_mainnet(args.creator_pubkey, rpc_url=args.rpc)
    cor = creator_rebate_corridor(args.rebate)
    tot_res = sum(m.reserve_wad for m in markets) / WAD
    tot_seed = sum(m.genesis_leg_wad for m in markets) / WAD
    tot_vol = sum(m.cumulative_volume_wad for m in markets) / WAD
    tot_fees_owed = sum(m.fees_owed_usdc for m in markets) / 1e6
    est_earnings = tot_vol * 0.01 * args.rebate
    out = {
        "creator": args.creator_pubkey,
        "market_count": len(markets),
        "zero_volume_count": sum(1 for m in markets if m.cumulative_volume_wad == 0),
        "total_reserve_usd": round(tot_res, 4),
        "total_seed_usd": round(tot_seed, 4),
        "cumulative_volume_usd": round(tot_vol, 4),
        "uncollected_fees_owed_usd": round(tot_fees_owed, 4),
        "estimated_creator_earnings_usd": round(est_earnings, 4),
        "portfolio_fee_only_net_usd": round(est_earnings - tot_seed, 4),
        "rebate_corridor": cor,
    }
    if args.json:
        _dump_json(out)
    else:
        print(f"Creator Reconciliation | {args.creator_pubkey} | markets={len(markets)} (zero_vol={out['zero_volume_count']})")
        print(f"Reserves=${tot_res:.2f} (seeds=${tot_seed:.2f}) | Volume=${tot_vol:.2f} | Uncollected=${tot_fees_owed:.2f}")
        print(f"Est Earnings (${args.rebate*100:.0f}%)=${est_earnings:.2f} | Net=${est_earnings - tot_seed:+.2f} | Break-even=${cor['breakeven_volume_usd']:.2f}")
    return 0


_PRESET_MODULE_KEY: Dict[str, Optional[str]] = {
    "w5-16": None,
    "basket-12": "longtail",
    "kset-10": "tranche",
    "pol-coin-26-27": "bridge",
    "snapshot-01": "longtail",
    "toro-init": "toro",
    "lending-withdraw": "lending",
    **ACTION_PRESET_MODULE_KEY,
}

_ALL_ACTION_PRESETS: List[str] = list(ACTION_PRESET_MODULE_KEY.keys())
_ALL_PACK_V1_PRESETS: List[str] = [
    "w5-16",
    "basket-12",
    "kset-10",
    "pol-coin-26-27",
    "snapshot-01",
    "toro-init",
    "lending-withdraw",
    *_ALL_ACTION_PRESETS,
]


def _parse_standalone_ids(flag_raw: Optional[str]) -> Dict[str, str]:
    out: Dict[str, str] = {}
    env_raw = os.environ.get("STANDALONE_IDS_JSON", "").strip()
    if env_raw:
        try:
            parsed = json.loads(env_raw)
            if isinstance(parsed, dict):
                for k, v in parsed.items():
                    if k in VALID_MODULE_KEYS and isinstance(v, str) and v.strip():
                        out[k] = v.strip()
        except Exception:
            pass
    if flag_raw and flag_raw.strip():
        for part in flag_raw.split(","):
            trimmed = part.strip()
            if not trimmed:
                continue
            if "=" not in trimmed:
                raise ValueError(f"Invalid --standalone entry {trimmed!r}; expected KEY=PUBKEY")
            key, val = trimmed.split("=", 1)
            key = key.strip()
            val = val.strip()
            if key not in VALID_MODULE_KEYS:
                raise ValueError(f"Unknown module key {key!r}; valid keys: {', '.join(s.key for s in MODULE_SPECS)}")
            out[key] = val
    return out


def _resolve_preset_target(caps: Dict[str, Any], preset: str) -> Optional[ResolvedModuleTarget]:
    if preset in ("pol-coin-26-27", "pol-init", "pol-transfer"):
        return resolve_renounced_pol_target(caps)
    if preset == "toro-init":
        return resolve_protocol_config_target(caps)
    key = _PRESET_MODULE_KEY.get(preset)
    if not key:
        return None
    return resolve_module_target(caps, key)


def _discover_caps_cli(rpc_url: str, program_id_arg: Optional[str], standalone_ids: Dict[str, str]) -> Dict[str, Any]:
    if program_id_arg is None:
        return discover_deployed_capabilities(rpc_url=rpc_url, standalone_program_ids=standalone_ids)
    trimmed = program_id_arg.strip()
    if trimmed.lower() == "none":
        return discover_deployed_capabilities(rpc_url=rpc_url, monolith_program_id=None, standalone_program_ids=standalone_ids)
    return discover_deployed_capabilities(rpc_url=rpc_url, monolith_program_id=trimmed, standalone_program_ids=standalone_ids)


def _cmd_caps(args: argparse.Namespace) -> int:
    standalone_ids = _parse_standalone_ids(args.standalone)
    caps = _discover_caps_cli(args.rpc, args.program_id, standalone_ids)
    if args.json:
        _dump_json(caps)
        return 0
    print(f"Dynamic On-Chain Capability Probe | RPC: {caps['rpc_url']}")
    print(f"Kash Mainnet:    {'LIVE' if caps['kash_live'] else 'OFFLINE'} ({caps['kash_program_id']})")
    print(
        f"Monolith Target: {caps['monolith_program_id'] or 'not configured'} | "
        f"deployed={caps['monolith_deployed']} | probe={caps['probe_method']}"
    )
    print(
        f"Bitmask & Flags: mask=0x{caps['module_mask']:04x} | abi=v{caps['abi_version']} | "
        f"flags=0x{caps['flags']:x} | live={caps['live_count']}/{caps['total_modules']} | "
        f"slimCfg={caps['has_slim_protocol_config']} | protoCfgInit={caps['protocol_config_initialized']}"
    )
    print(f"{'ID':<4}  {'Module':<14}  {'Status':<6}  {'Mode':<10}  {'Prefix':<6}  Program ID")
    print("=" * 84)
    for m in caps["modules"]:
        pref = f"0x{m['prefix_byte']:02x}" if m["prefix_byte"] is not None else "direct"
        st = "LIVE" if m["live"] else "STAGED"
        print(f"{m['id']:<4}  {m['key']:<14}  {st:<6}  {m['mode']:<10}  {pref:<6}  {m['program_id']}")
    return 0


def _cmd_pack_v1(args: argparse.Namespace) -> int:
    standalone_ids = _parse_standalone_ids(args.standalone)
    use_live_caps = bool(args.live_caps or standalone_ids)
    caps: Optional[Dict[str, Any]] = None
    target: Optional[ResolvedModuleTarget] = None
    if use_live_caps:
        caps = _discover_caps_cli(args.rpc, args.program_id, standalone_ids)
        target = _resolve_preset_target(caps, args.preset)

    raw_prog_arg = None if (args.program_id and args.program_id.strip().lower() == "none") else args.program_id
    prog_id = target.program_id if target is not None else get_kash_protocol_program_id(raw_prog_arg)
    use_prefix = target.use_monolith_prefix if target is not None else True

    if args.preset == "w5-16":
        tx = pack_w5_split_sell_v1(chunks=args.chunks)
    elif args.preset == "basket-12":
        tx = pack_basket_mint_v1(legs=args.legs, protocol_program_id=prog_id, use_monolith_prefix=use_prefix)
    elif args.preset == "pol-coin-26-27":
        tx = pack_renounced_pol_coin_v1(protocol_program_id=prog_id, use_monolith_prefix=use_prefix)
    elif args.preset == "snapshot-01":
        tx = pack_snapshot_market_frozen_v1(protocol_program_id=prog_id, use_monolith_prefix=use_prefix)
    elif args.preset == "toro-init":
        tx = pack_toro_init_protocol_config_v1(protocol_program_id=prog_id, use_monolith_prefix=use_prefix)
    elif args.preset == "lending-withdraw":
        tx = pack_lending_withdraw_reserves_v1(protocol_program_id=prog_id, use_monolith_prefix=use_prefix)
    elif args.preset == "kset-10":
        tx = pack_kset_mint_v1(num_outcomes=args.outcomes, protocol_program_id=prog_id, use_monolith_prefix=use_prefix)
    else:
        kset_outcomes = getattr(args, "kset_outcomes", None)
        eff_outcomes = kset_outcomes if kset_outcomes is not None else (2 if args.preset in ("kset-mint", "kset-redeem") and getattr(args, "outcomes", 10) == 10 else getattr(args, "outcomes", 2))
        tx = pack_action_v1(
            args.preset,
            fee_payer=getattr(args, "payer", None),
            market_id=getattr(args, "market_id", 1153),
            outcome=getattr(args, "outcome", 0),
            num_outcomes=eff_outcomes,
            amount_usdc=getattr(args, "amount_usdc", 10_000_000),
            units=getattr(args, "units", 1_000_000),
            transfer_fee_bps=getattr(args, "transfer_fee_bps", 20),
            exit_mode=getattr(args, "exit_mode", 1),
            side=getattr(args, "side", "long"),
            leverage_bps=getattr(args, "leverage_bps", 20_000),
            coin_id=getattr(args, "coin_id", 1),
            basket_id=getattr(args, "basket_id", 1),
            legs=getattr(args, "legs", 12),
            edge=getattr(args, "edge", "wsol"),
            tick_spacing=getattr(args, "tick_spacing", 256),
            fee_rate_hundredths_bps=getattr(args, "fee_rate", 10_000),
            deadline=getattr(args, "deadline", DEFAULT_DEADLINE),
            collateral_mint=getattr(args, "collateral_mint", None),
            collateral_vault_source=getattr(args, "collateral_vault_source", None),
            borrower=getattr(args, "borrower", None),
            destination_token_account=getattr(args, "dest", None),
            protocol_program_id=prog_id,
            use_monolith_prefix=use_prefix,
        )
    insp = inspect_transaction_v1_wire(tx.unsigned_tx_bytes)
    selected_limit = V1_MAX_TX_BYTES if args.tx_version == "v1" else V0_MAX_TX_BYTES
    selected_bytes = tx.total_bytes if args.tx_version == "v1" else tx.v0_equivalent_bytes
    monolith_release = {
        "binary_sha256": KASH_PROTOCOL_MONOLITH_SHA256,
        "binary_bytes": KASH_PROTOCOL_MONOLITH_BYTES,
        "rent_sol_1x": KASH_PROTOCOL_MONOLITH_RENT_SOL_1X,
        "lean_theorems": LEAN_THEOREM_COUNT,
        "web_url": STACC_GOLDMINE_URL,
    }
    target_resolution = (
        {
            "id": target.id,
            "module_key": target.key,
            "live": target.live,
            "mode": target.mode,
            "program_id": target.program_id,
            "prefix_byte": target.prefix_byte,
            "use_monolith_prefix": target.use_monolith_prefix,
            "probe_method": caps["probe_method"] if caps else "none",
            "module_mask": caps["module_mask"] if caps else 0,
            "live_count": caps["live_count"] if caps else 0,
        }
        if target is not None
        else None
    )
    out = {
        "preset": args.preset,
        "tx_version": args.tx_version,
        "wire_bytes": selected_bytes,
        "limit_bytes": selected_limit,
        "v1_wire_bytes": tx.total_bytes,
        "v1_limit_bytes": V1_MAX_TX_BYTES,
        "v0_wire_bytes": tx.v0_equivalent_bytes,
        "v0_limit_bytes": V0_MAX_TX_BYTES,
        "fits_v1_limit": tx.fits_v1_limit,
        "fits_v0_limit": tx.fits_v0_limit,
        "num_addresses": tx.num_addresses,
        "num_instructions": tx.num_instructions,
        "config_mask_hex": hex(tx.config_mask),
        "target_resolution": target_resolution,
        "monolith_release": monolith_release,
        "wire_inspection": insp,
        "unsigned_tx_base64": tx.unsigned_tx_base64,
    }
    if args.json:
        _dump_json(out)
    else:
        print(f"SIMD-0385 0x81 TransactionV1 Packer | preset={args.preset} | requested={args.tx_version}")
        if target is not None:
            pref_txt = f"prefix 0x{target.prefix_byte:02x}" if target.use_monolith_prefix and target.prefix_byte is not None else "direct unprefixed"
            print(f"Dynamic Target: {'LIVE' if target.live else 'STAGED'} ({target.mode}, {pref_txt}) -> {target.program_id}")
        print(f"v1 wire size:  {tx.total_bytes} / {V1_MAX_TX_BYTES} B (fits={tx.fits_v1_limit}, prefix=0x{insp['version_byte']:02x}, configMask={hex(tx.config_mask)})")
        print(f"v0 wire size:  {tx.v0_equivalent_bytes} / {V0_MAX_TX_BYTES} B (fits={tx.fits_v0_limit}, no ALTs)")
        print(f"Accounts:      {tx.num_addresses} deduplicated | Instructions: {tx.num_instructions} | Signers: {tx.num_signers}")
        print(f"Monolith:      {KASH_PROTOCOL_MONOLITH_BYTES:,} B ({KASH_PROTOCOL_MONOLITH_RENT_SOL_1X} SOL 1x rent) | sha256={KASH_PROTOCOL_MONOLITH_SHA256[:16]}... | {STACC_GOLDMINE_URL}")
    return 0


def _cmd_create_market(args: argparse.Namespace) -> int:
    import hashlib
    import time

    resolve_ts = args.resolve_time if args.resolve_time is not None else int(time.time()) + args.days * 86_400
    meta32 = hashlib.sha256(args.title.encode("utf-8")).digest()
    built = build_create_market_v1(
        template_id=args.template,
        num_outcomes=args.n,
        resolve_time=resolve_ts,
        seed_usdc=int(round(args.seed * 1e6)),
        metadata_hash=meta32,
        creator=args.creator,
    )
    tx = built["tx"]
    out = {
        "template_id": built["template_id"],
        "num_outcomes": built["num_outcomes"],
        "resolve_time": built["resolve_time"],
        "seed_usdc": built["seed_usdc"],
        "compute_unit_limit": built["compute_unit_limit"],
        "metadata_hash_hex": built["metadata_hash_hex"],
        "warnings": built["warnings"],
        "tx_version": args.tx_version,
        "v1_wire_bytes": tx.total_bytes,
        "v1_limit_bytes": V1_MAX_TX_BYTES,
        "v0_wire_bytes": tx.v0_equivalent_bytes,
        "fits_v1_limit": tx.fits_v1_limit,
        "unsigned_tx_base64": tx.unsigned_tx_base64,
    }
    if args.json:
        _dump_json(out)
    else:
        print(f"Unsigned Kash create_market | template={args.template} n={args.n} seed=${args.seed:.2f} CU={built['compute_unit_limit']}")
        print(f"0x81 TransactionV1: {tx.total_bytes} / {V1_MAX_TX_BYTES} B (v0: {tx.v0_equivalent_bytes} / {V0_MAX_TX_BYTES} B)")
        for w in built["warnings"]:
            print(f"Advisory: {w}")
    return 0


def _cmd_design_ladder(args: argparse.Namespace) -> int:
    plan = design_ladder_market(args.topic, num_outcomes=args.n, horizon_days=args.days, seed_usd=args.seed, rebate_rate=args.rebate)
    if args.json:
        _dump_json(plan)
    else:
        for k, v in plan.items():
            print(f"{k}: {v}")
    return 0


def _cmd_nxn(args: argparse.Namespace) -> int:
    rep = nxn_induction_metrics(
        nodes=args.nodes,
        capital_usd=args.capital,
        range_mult=args.range_mult,
        burn_fee_bps=args.burn_bps,
        pool_fee_bps=args.pool_fee_bps,
        exogenous_shock_bps=args.shock_bps,
        sovereign_share=args.sovereign_share,
        hubs=args.hubs,
        grandfathered_orca_config=args.grandfathered_orca_config,
    )
    if args.json:
        _dump_json(rep)
    else:
        print(f"Active N x N Hub-Mesh Induction | V={rep['nodes']} nodes ({rep['edges']} pools) + H={rep['hubs']} hubs (+{rep['hub_mesh_extra_edges']} edges, ~{rep['est_hub_pool_rent_sol']} SOL rent)")
        print(f"CLMM kappa={rep['clmm_depth_multiplier_kappa']}x | EffDepth/Pool=${rep['effective_depth_per_pool_usd']} | Feedback={rep['geometric_feedback_multiplier']}x | Retention={rep['protocol_fee_retention_pct']}%")
        print(f"Edge={rep['edge_friction_bps']}bps (2-hop={rep['two_hop_hub_bps']}bps, tri={rep['triangular_friction_bps']}bps) | InsideKashBand={rep['inside_kash_outer_band']} | BelowChoke={rep['below_tax_choke']}")
        print(f"Est Induced Vol/Shock=${rep['est_induced_volume_per_shock_usd']} | Est Burn/Shock=${rep['est_burn_per_shock_usd']}")
    return 0


def _cmd_arb_beacon(args: argparse.Namespace) -> int:
    res = scan_markets_mainnet(limit=args.limit, rpc_url=args.rpc)
    opportunities = []
    for m in res["markets"]:
        if m.status != "active" or m.halted:
            continue
        if m.max_ui_vs_l2_gap_bps >= 300:
            dist = l1_vs_l2_distortion(m.to_curve_market(), probe_usdc=5_000_000)
            top = max(dist["outcomes"], key=lambda o: o["gap_bps"])
            opportunities.append(
                {
                    "surface": "kash_l1_vs_l2_underdog",
                    "market_id": m.market_id,
                    "outcome": top["outcome"],
                    "gap_bps": top["gap_bps"],
                    "probe_5_mult": top["probe_multiple"],
                    "v1_bundle_bytes": pack_kset_mint_v1(min(24, m.num_outcomes)).total_bytes,
                }
            )
        if m.cumulative_volume_wad == 0 and m.genesis_leg_wad > 0:
            sn = analytic_genesis_snipe(m.num_outcomes, m.genesis_leg_wad / WAD, fee_bps=m.protocol_fee_bps, rebate_rate=args.rebate)
            opportunities.append(
                {
                    "surface": "w9_genesis_salvage",
                    "market_id": m.market_id,
                    "n": m.num_outcomes,
                    "recovery_pct": sn["seed_recovery_pct"],
                    "profit_usd": sn["profit_opt"],
                }
            )
    opportunities.sort(key=lambda x: x.get("gap_bps", x.get("recovery_pct", 0) * 10), reverse=True)
    out = {
        "slot": res["slot"],
        "scanned": len(res["markets"]),
        "v1_presets_bytes": {
            "w5_16_split_sell": pack_w5_split_sell_v1(16).total_bytes,
            "basket_12_pump": pack_basket_mint_v1(12).total_bytes,
            "kset_10_mint": pack_kset_mint_v1(10).total_bytes,
        },
        "opportunities": opportunities[: args.top],
    }
    if args.json:
        _dump_json(out)
    else:
        print(f"Live Read-Only N x N Arb Beacon | slot={res['slot']} | opportunities={len(out['opportunities'])}")
        print(f"0x81 4KB Bundle Sizes: W5-16={out['v1_presets_bytes']['w5_16_split_sell']}B | Basket-12={out['v1_presets_bytes']['basket_12_pump']}B | kSET-10={out['v1_presets_bytes']['kset_10_mint']}B")
        for opp in out["opportunities"]:
            print(f"  {opp}")
    return 0


def _cmd_registry(args: argparse.Namespace) -> int:
    reg: Dict[str, Any] = dict(LIVE_MAINNET_BOOTSTRAP_REGISTRY)
    reg["token_mints"] = dict(LIVE_MAINNET_TOKEN_MINTS)
    if args.verify_pdas:
        reg["derived_orca_pools"] = derive_orca_pol_mesh_pools(tick_spacing=args.tick_spacing)
    if args.json:
        _dump_json(reg)
        return 0
    mon = LIVE_MAINNET_BOOTSTRAP_REGISTRY["monolith"]
    s1 = LIVE_MAINNET_BOOTSTRAP_REGISTRY["stack1_market_1153"]
    s2 = LIVE_MAINNET_BOOTSTRAP_REGISTRY["stack2_basket_pump"]
    s3 = LIVE_MAINNET_BOOTSTRAP_REGISTRY["stack3_pol_coin"]
    locked_tvl = sum(int(p["tvl_usd"]) for p in LOCKED_BOUNDARY_LP_POOLS)
    print(f"Live Mainnet Bootstrapped Registry | Monolith: {mon['program_id']} (slot {mon['deploy_slot']}, mask=0x{mon['verified_capabilities_mask']:04x})")
    print(f"ProtocolConfig: {mon['protocol_config']} | ProgramData: {mon['program_data']}")
    print(f"Stack 1 (#1153): toro-kSH={s1['wrap_yes_20bp']['mint']} | kSET={s1['kset']['mint']} | Perp={s1['perp_yes']['market']}")
    print(f"Stack 2 (bKSH-PUMP): vault={s2['vault']} | mint={s2['mint']} | legs={len(LIVE_BASKET_PUMP_LEGS)}")
    print(f"Stack 3 (POL Coin):  mint={s3['mint']} | vault={s3['vault']} | fee={s3['transfer_fee_bps']}bps | renounced={s3['renounced']}")
    print(f"Locked Boundary LP Pools ({len(LOCKED_BOUNDARY_LP_POOLS)}, TVL=${locked_tvl:,}):")
    for p in LOCKED_BOUNDARY_LP_POOLS:
        print(f"  {p['id']:<18} {p['pool']} share={p['stacc_fee_share_bps']/100:.2f}% tvl=${p['tvl_usd']:,}")
    print(f"Orca 12Nqk2jy POL Mesh (config={ORCA_POL_MESH_CONFIG['whirlpools_config']}, ts={args.tick_spacing}):")
    ts_key = "whirlpool_ts64" if args.tick_spacing == 64 else "whirlpool_ts256"
    for e in ORCA_POL_MESH_EDGES:
        print(f"  {e['key']:<10} {e['quote_symbol']:<10} whirlpool={e[ts_key]} t22={e['quote_transfer_fee_bps']}+{e['pol_transfer_fee_bps']}bps")
    return 0


def _cmd_arb_mesh(args: argparse.Namespace) -> int:
    mesh = build_locked_lp_arb_mesh(
        orca_fee_bps=args.orca_fee_bps,
        volatility_bps_per_hour=args.vol_bps,
        daily_turnover_multiple=args.turnover,
        tick_spacing=args.tick_spacing,
    )
    top_cycles = mesh["cycles"][: args.top]
    out = {**mesh, "cycles": top_cycles}
    if args.json:
        _dump_json(out)
        return 0
    print(
        f"Locked-LP + 6-Edge Orca POL + 12-Leg Kash Arb Mesh | ts={args.tick_spacing} "
        f"| lockedTVL=${mesh['locked_tvl_usd']:,} | cycles={mesh['cycle_count']}"
    )
    print(f"{'#':>2}  {'Cycle ID':<32}  {'Vel $/d':>9}  {'EffBps':>7}  {'T22':>5}  {'Vol $/d':>9}  {'RecFee':>7}")
    print("=" * 82)
    for idx, c in enumerate(top_cycles, 1):
        print(
            f"{idx:>2}  {c['id']:<32}  ${c['fee_capture_velocity_usd_per_day']:>8.2f}  "
            f"{c['stacc_effective_fee_capture_bps']:>7.2f}  {c['t22_burn_bps']:>5}  "
            f"${c['estimated_daily_arb_volume_usd']:>8,}  {c['recommended_orca_fee_rate_hundredths_bps']:>7}"
        )
    return 0


def _cmd_orca_fee_rate(args: argparse.Namespace) -> int:
    matched_edge = next((e for e in ORCA_POL_MESH_EDGES if e["key"] == args.edge), None)
    if matched_edge is None:
        raise ValueError(f"Unknown Orca POL edge: {args.edge!r}")
    linked_id = matched_edge["linked_locked_pool_id"]
    linked_pool = next((p for p in LOCKED_BOUNDARY_LP_POOLS if p["id"] == linked_id), None)
    tvl_usd = float(args.tvl_usd) if args.tvl_usd is not None else float(linked_pool["tvl_usd"] if linked_pool else 1_000.0)
    t22_bps = (
        float(args.t22_bps)
        if args.t22_bps is not None
        else float(matched_edge["quote_transfer_fee_bps"] + matched_edge["pol_transfer_fee_bps"])
    )
    est = estimate_optimal_orca_fee_rate(
        volatility_bps_per_hour=args.vol_bps,
        locked_pool_tvl_usd=tvl_usd,
        t22_fee_bps=t22_bps,
    )
    fee_rate = int(args.fee_rate) if args.fee_rate is not None else int(est["fee_rate_hundredths_bps"])
    whirlpool = str(matched_edge["whirlpool_ts64"] if args.tick_spacing == 64 else matched_edge["whirlpool_ts256"])
    fee_auth = args.fee_authority or str(ORCA_POL_MESH_CONFIG["fee_authority"])
    ix = build_orca_set_fee_rate_ix(
        whirlpools_config=str(ORCA_POL_MESH_CONFIG["whirlpools_config"]),
        whirlpool=whirlpool,
        fee_authority=fee_auth,
        fee_rate_hundredths_bps=fee_rate,
    )
    tx = pack_action_v1(
        "orca-fee-rate",
        fee_payer=fee_auth,
        edge=args.edge,
        tick_spacing=args.tick_spacing,
        fee_rate_hundredths_bps=fee_rate,
    )
    insp = inspect_transaction_v1_wire(tx.unsigned_tx_bytes)
    out = {
        "edge": args.edge,
        "quote_symbol": matched_edge["quote_symbol"],
        "tick_spacing": args.tick_spacing,
        "whirlpools_config": ORCA_POL_MESH_CONFIG["whirlpools_config"],
        "whirlpool": whirlpool,
        "fee_authority": fee_auth,
        "volatility_bps_per_hour": args.vol_bps,
        "locked_pool_tvl_usd": tvl_usd,
        "t22_fee_bps": t22_bps,
        "estimate": est,
        "selected_fee_rate_hundredths_bps": fee_rate,
        "ix_data_bytes": len(ix.data),
        "ix_data_hex": ix.data.hex(),
        "ix_accounts": len(ix.keys),
        "tx_version": args.tx_version,
        "v1_wire_bytes": tx.total_bytes,
        "v0_wire_bytes": tx.v0_equivalent_bytes,
        "fits_v1_limit": tx.fits_v1_limit,
        "wire_inspection": insp,
        "unsigned_tx_base64": tx.unsigned_tx_base64,
    }
    if args.json:
        _dump_json(out)
        return 0
    print(f"Orca 12Nqk2jy SetFeeRate | edge={args.edge} ({matched_edge['quote_symbol']}/HQUD) ts={args.tick_spacing}")
    print(f"Whirlpool: {whirlpool} | Authority: {fee_auth}")
    print(f"Regime={est['regime']} | Recommended={est['fee_bps']} bps ({est['fee_rate_hundredths_bps']}) | Selected={fee_rate}")
    print(f"Instruction: {len(ix.data)} B ({ix.data.hex()}) | {len(ix.keys)} accts | 0x81 v1: {tx.total_bytes} B (v0: {tx.v0_equivalent_bytes} B)")
    return 0


def _cmd_perp_probe(args: argparse.Namespace) -> int:
    source = "offline"
    market_id = args.market_id if args.market_id is not None else 1153
    outcome = args.outcome
    pi0_bps = args.pi0_bps
    fee_bps = args.fee_bps
    sell_fee_bps = args.sell_fee_bps
    reserve_wad = int(round(args.reserve_usd * WAD))

    if args.market_id is not None:
        m = fetch_market_mainnet(args.market_id, rpc_url=args.rpc)
        source = "mainnet"
        if outcome < 0 or outcome >= m.num_outcomes:
            raise ValueError(f"outcome {outcome} out of range 0..{m.num_outcomes - 1}")
        reserve_wad = m.reserve_wad
        pi0_bps = max(1, min(9998, (m.capital_shares_wad[outcome] * BPS) // WAD))
        fee_bps = m.protocol_fee_bps
        sell_fee_bps = m.sell_fee_bps

    pi1_bps = args.pi1_bps if args.pi1_bps > pi0_bps else min(9999, pi0_bps + 1_500)
    perp_oi_usdc = int(round(args.perp_oi_usd * 1e6))
    floor = perp_manipulation_floor(
        reserve_wad=reserve_wad,
        pi0_bps=pi0_bps,
        pi1_bps=pi1_bps,
        fee_bps=fee_bps,
        sell_fee_bps=sell_fee_bps,
        twap_slots=args.twap_slots,
        perp_oi_usdc=perp_oi_usdc,
    )
    reserve_usd = reserve_wad / WAD
    hard_min_reserve_usdc = 10_000
    perp_market_pda = derive_perp_market_pda(market_id, outcome, 0)
    init_tx = pack_action_v1("perp-init", market_id=market_id, outcome=outcome)
    out = {
        "source": source,
        "market_id": market_id,
        "outcome": outcome,
        "perp_market_pda": perp_market_pda,
        "reserve_usd": round(reserve_usd, 4),
        "hard_min_reserve_usdc": hard_min_reserve_usdc,
        "meets_hard_min_reserve": reserve_usd >= hard_min_reserve_usdc,
        "pi0_bps": pi0_bps,
        "pi1_bps": pi1_bps,
        "twap_slots": args.twap_slots,
        "perp_oi_usd": args.perp_oi_usd,
        "perp_init_v1_bytes": init_tx.total_bytes,
        "manipulation_floor": {
            **floor,
            "delta_r_usd": round(int(floor["delta_r_wad"]) / WAD, 4),
            "attacker_round_trip_burn_usd": round(int(floor["attacker_round_trip_burn_wad"]) / WAD, 4),
            "max_one_slot_twap_extract_usd": round(int(floor["max_one_slot_twap_extract_wad"]) / WAD, 4),
        },
    }
    if args.json:
        _dump_json(out)
        return 0
    mf = out["manipulation_floor"]
    print(f"0x04 Kash Perp Probe ({source}) | Market #{market_id} outcome={outcome} | Perp PDA={perp_market_pda}")
    print(f"Reserve=${out['reserve_usd']:,.2f} (hard min=${hard_min_reserve_usdc:,}, ok={out['meets_hard_min_reserve']}) | pi: {pi0_bps} -> {pi1_bps} bps")
    print(
        f"Attacker dR=${mf['delta_r_usd']:,.2f} | RT Burn=${mf['attacker_round_trip_burn_usd']:,.4f} | "
        f"1-Slot TWAP Max=${mf['max_one_slot_twap_extract_usd']:,.4f} | Unprofitable={mf['one_slot_attack_unprofitable']}"
    )
    return 0


def _cmd_watch(args: argparse.Namespace) -> int:
    if args.sse:
        mode = "sse"
    elif args.wss:
        mode = "wss"
    else:
        mode = "auto"

    count = 0
    try:
        for ev in watch_stream(
            mode=mode,
            sse_url=args.sse_url,
            wss_url=args.wss_url,
            monolith_program_id=args.program_id,
            max_events=args.max_events,
            duration_sec=args.duration_sec,
        ):
            count += 1
            if args.json:
                print(json.dumps(ev, separators=(",", ":"), default=str), flush=True)
            else:
                print(format_watch_event(ev), flush=True)
    except KeyboardInterrupt:
        return 0
    return 0


def _cmd_tx(args: argparse.Namespace) -> int:
    args.preset = args.action
    args.chunks = 16
    return _cmd_pack_v1(args)


def _cmd_rescue_scan(args: argparse.Namespace) -> int:
    rep = rescue_scan_mainnet(args.pubkey, rpc_url=args.rpc)
    if args.json:
        _dump_json(rep)
    else:
        print(f"Read-Only Solana Rescue Scan | {rep['pubkey']}")
        print(f"SOL Balance: {rep['sol_balance']:.6f} SOL")
        print(f"Open Deploy Buffers: {rep['open_buffers_count']} ({rep['open_buffers_sol']:.6f} SOL)")
        print(f"Live ProgramData:    {rep['live_program_data_count']} ({rep['live_program_data_sol']:.6f} SOL)")
        print(f"Closeable 0-ATAs:    {rep['closeable_zero_atas_count']} ({rep['closeable_zero_atas_sol']:.6f} SOL)")
        print(f"Kash Positions:      owned={rep['kash_positions_owned_count']} rent_payer={rep['kash_positions_rent_payer_count']}")
        print(f"Immediate Reclaim:   {rep['total_immediate_reclaimable_sol']:.6f} SOL")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="kash-longtail-py",
        description=(
            "Zero-key 0-wei bit-exact Python CLI for Kash Pythagorean L2 AMM, market creation, N x N arb induction, "
            "and SIMD-0385 0x81 TransactionV1 4KB packing (https://staccgoldmine.fun). Every reproducible edge is "
            "Lean 4 (318 theorems, 0 sorry) verified and open-sourced on purpose: searchers keep the arb edge; open "
            "fee surfaces capture the volume and permanent burn."
        ),
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_scan = sub.add_parser("scan", help="Live read-only Solana mainnet Kash market scanner")
    p_scan.add_argument("--limit", type=int, default=10)
    p_scan.add_argument("--rpc", default=DEFAULT_RPC_URL)
    p_scan.add_argument("--json", action="store_true")
    p_scan.set_defaults(func=_cmd_scan)

    p_q = sub.add_parser("quote", help="Bit-exact Pythagorean L2 buy/sell quote on live mainnet market")
    p_q.add_argument("market_id")
    p_q.add_argument("side", choices=["buy", "sell"])
    p_q.add_argument("outcome", type=int)
    p_q.add_argument("amount")
    p_q.add_argument("--raw", action="store_true")
    p_q.add_argument("--rpc", default=DEFAULT_RPC_URL)
    p_q.add_argument("--json", action="store_true")
    p_q.set_defaults(func=_cmd_quote)

    p_ks = sub.add_parser("kset", help="Unconditional lambda*q/sqrt(n) floor and skewed kSET convexity")
    p_ks.add_argument("market_id")
    p_ks.add_argument("--ltv", type=float, default=0.90)
    p_ks.add_argument("--qty", type=float, default=1.0)
    p_ks.add_argument("--rpc", default=DEFAULT_RPC_URL)
    p_ks.add_argument("--json", action="store_true")
    p_ks.set_defaults(func=_cmd_kset)

    p_dist = sub.add_parser("distortion", help="Rank biggest live L1 (P_UI) vs L2 (pi) gaps on mainnet")
    p_dist.add_argument("--limit", type=int, default=40)
    p_dist.add_argument("--min-reserve", type=float, default=20.0)
    p_dist.add_argument("--top", type=int, default=10)
    p_dist.add_argument("--rpc", default=DEFAULT_RPC_URL)
    p_dist.add_argument("--json", action="store_true")
    p_dist.set_defaults(func=_cmd_distortion)

    p_car = sub.add_parser("carry", help="Post-freeze carry APR and dispute insurance calculator")
    p_car.add_argument("market_id")
    p_car.add_argument("--discount-bps", type=int, default=300)
    p_car.add_argument("--hours", type=int, default=24)
    p_car.add_argument("--outcome", type=int, default=None)
    p_car.add_argument("--qty", type=float, default=100.0)
    p_car.add_argument("--ltv", type=float, default=0.80)
    p_car.add_argument("--borrow-apr", type=float, default=0.10)
    p_car.add_argument("--insurance-bps", type=int, default=50)
    p_car.add_argument("--cancel-prob-bps", type=int, default=200)
    p_car.add_argument("--rpc", default=DEFAULT_RPC_URL)
    p_car.add_argument("--json", action="store_true")
    p_car.set_defaults(func=_cmd_carry)

    p_ss = sub.add_parser("split-sell", help="W5 geometric split-sell self-rebate simulator and 0x81 packer")
    p_ss.add_argument("--n", type=int, default=2)
    p_ss.add_argument("--seed", type=float, default=1000.0)
    p_ss.add_argument("--buy", type=float, default=100000.0)
    p_ss.add_argument("--exit-frac", type=float, default=0.90)
    p_ss.add_argument("--chunks", type=int, default=16)
    p_ss.add_argument("--fee-bps", type=int, default=100)
    p_ss.add_argument("--sell-fee-bps", type=int, default=50)
    p_ss.add_argument("--rebate", type=float, default=0.0)
    p_ss.add_argument("--json", action="store_true")
    p_ss.set_defaults(func=_cmd_split_sell)

    p_sn = sub.add_parser("snipe", help="W9 optimal genesis snipe calculator")
    p_sn.add_argument("--n", type=int, default=10)
    p_sn.add_argument("--seed", type=float, default=20.0)
    p_sn.add_argument("--fee-bps", type=int, default=100)
    p_sn.add_argument("--rebate", type=float, default=0.0)
    p_sn.add_argument("--json", action="store_true")
    p_sn.set_defaults(func=_cmd_snipe)

    p_rb = sub.add_parser("rebate", help="Creator fee rebate corridor and break-even calculator")
    p_rb.add_argument("--rebate", type=float, default=0.90)
    p_rb.add_argument("--fee-bps", type=int, default=100)
    p_rb.add_argument("--sell-fee-bps", type=int, default=50)
    p_rb.add_argument("--seed", type=float, default=20.0)
    p_rb.add_argument("--json", action="store_true")
    p_rb.set_defaults(func=_cmd_rebate)

    p_can = sub.add_parser("cancel", help="Cancellation vs resolution crossover calculator")
    p_can.add_argument("market_id")
    p_can.add_argument("--outcome", type=int, default=0)
    p_can.add_argument("--win-prob", type=float, default=0.5)
    p_can.add_argument("--rpc", default=DEFAULT_RPC_URL)
    p_can.add_argument("--json", action="store_true")
    p_can.set_defaults(func=_cmd_cancel)

    p_cre = sub.add_parser("creator", help="Reconcile all live mainnet markets for a creator pubkey")
    p_cre.add_argument("creator_pubkey")
    p_cre.add_argument("--rebate", type=float, default=0.90)
    p_cre.add_argument("--rpc", default=DEFAULT_RPC_URL)
    p_cre.add_argument("--json", action="store_true")
    p_cre.set_defaults(func=_cmd_creator)

    p_v1 = sub.add_parser("pack-v1", help="Pack unsigned SIMD-0385 0x81 TransactionV1 (4,096 B) payload")
    p_v1.add_argument(
        "--preset",
        choices=_ALL_PACK_V1_PRESETS,
        default="basket-12",
    )
    p_v1.add_argument("--chunks", type=int, default=16)
    p_v1.add_argument("--legs", type=int, default=12)
    p_v1.add_argument("--outcomes", type=int, default=10)
    p_v1.add_argument("--payer", default=None)
    p_v1.add_argument("--market-id", type=int, default=1153)
    p_v1.add_argument("--outcome", type=int, default=0)
    p_v1.add_argument("--amount-usdc", type=int, default=10_000_000)
    p_v1.add_argument("--units", type=int, default=1_000_000)
    p_v1.add_argument("--transfer-fee-bps", type=int, default=20)
    p_v1.add_argument("--exit-mode", type=int, choices=[0, 1], default=1)
    p_v1.add_argument("--side", choices=["long", "short"], default="long")
    p_v1.add_argument("--leverage-bps", type=int, default=20_000)
    p_v1.add_argument("--coin-id", type=int, default=1)
    p_v1.add_argument("--basket-id", type=int, default=1)
    p_v1.add_argument("--edge", choices=[e["key"] for e in ORCA_POL_MESH_EDGES], default="wsol")
    p_v1.add_argument("--tick-spacing", type=int, choices=[256, 64], default=256)
    p_v1.add_argument("--fee-rate", type=int, default=10_000)
    p_v1.add_argument("--deadline", type=int, default=DEFAULT_DEADLINE)
    p_v1.add_argument("--collateral-mint", default=None)
    p_v1.add_argument("--collateral-vault-source", default=None)
    p_v1.add_argument("--borrower", default=None)
    p_v1.add_argument("--dest", default=None)
    p_v1.add_argument("--program-id", default=None, help="Unified kash_protocol monolith program ID (or KASH_PROTOCOL_PROGRAM_ID env)")
    p_v1.add_argument("--live-caps", action="store_true", help="Probe on-chain capabilities dynamically before packing")
    p_v1.add_argument("--standalone", default=None, help="Comma-separated standalone module IDs (e.g. wrap=PUBKEY,longtail=PUBKEY)")
    p_v1.add_argument("--rpc", default=DEFAULT_RPC_URL)
    p_v1.add_argument("--tx-version", choices=["v1", "v0"], default="v1")
    p_v1.add_argument("--json", action="store_true")
    p_v1.set_defaults(func=_cmd_pack_v1)

    p_tx = sub.add_parser("tx", help="Build and pack any 0.1.4 unsigned 0x81 TransactionV1 monolith or Orca action")
    p_tx.add_argument("action", choices=_ALL_ACTION_PRESETS)
    p_tx.add_argument("--payer", default=None)
    p_tx.add_argument("--market-id", type=int, default=1153)
    p_tx.add_argument("--outcome", type=int, default=0)
    p_tx.add_argument("--outcomes", dest="kset_outcomes", type=int, default=2)
    p_tx.add_argument("--amount-usdc", type=int, default=10_000_000)
    p_tx.add_argument("--units", type=int, default=1_000_000)
    p_tx.add_argument("--transfer-fee-bps", type=int, default=20)
    p_tx.add_argument("--exit-mode", type=int, choices=[0, 1], default=1)
    p_tx.add_argument("--side", choices=["long", "short"], default="long")
    p_tx.add_argument("--leverage-bps", type=int, default=20_000)
    p_tx.add_argument("--coin-id", type=int, default=1)
    p_tx.add_argument("--basket-id", type=int, default=1)
    p_tx.add_argument("--legs", type=int, default=12)
    p_tx.add_argument("--edge", choices=[e["key"] for e in ORCA_POL_MESH_EDGES], default="wsol")
    p_tx.add_argument("--tick-spacing", type=int, choices=[256, 64], default=256)
    p_tx.add_argument("--fee-rate", type=int, default=10_000)
    p_tx.add_argument("--deadline", type=int, default=DEFAULT_DEADLINE)
    p_tx.add_argument("--collateral-mint", default=None)
    p_tx.add_argument("--collateral-vault-source", default=None)
    p_tx.add_argument("--borrower", default=None)
    p_tx.add_argument("--dest", default=None)
    p_tx.add_argument("--program-id", default=None)
    p_tx.add_argument("--live-caps", action="store_true")
    p_tx.add_argument("--standalone", default=None)
    p_tx.add_argument("--rpc", default=DEFAULT_RPC_URL)
    p_tx.add_argument("--tx-version", choices=["v1", "v0"], default="v1")
    p_tx.add_argument("--json", action="store_true")
    p_tx.set_defaults(func=_cmd_tx)

    p_reg = sub.add_parser("registry", help="Inspect live mainnet bootstrapped monolith, locked LP, and Orca POL mesh registry")
    p_reg.add_argument("--tick-spacing", type=int, choices=[256, 64], default=256)
    p_reg.add_argument("--verify-pdas", action="store_true")
    p_reg.add_argument("--json", action="store_true")
    p_reg.set_defaults(func=_cmd_registry)

    p_mesh = sub.add_parser("arb-mesh", help="Rank all 15 Locked-LP + 6-Edge Orca POL + 12-Leg Kash closed arb cycles")
    p_mesh.add_argument("--tick-spacing", type=int, choices=[256, 64], default=256)
    p_mesh.add_argument("--orca-fee-bps", type=float, default=None)
    p_mesh.add_argument("--vol-bps", type=float, default=90.0)
    p_mesh.add_argument("--turnover", type=float, default=1.5)
    p_mesh.add_argument("--top", type=int, default=15)
    p_mesh.add_argument("--json", action="store_true")
    p_mesh.set_defaults(func=_cmd_arb_mesh)

    p_ofr = sub.add_parser("orca-fee-rate", help="Estimate optimal 12Nqk2jy Orca fee rate and pack unsigned set_fee_rate 0x81 tx")
    p_ofr.add_argument("--edge", choices=[e["key"] for e in ORCA_POL_MESH_EDGES], default="wsol")
    p_ofr.add_argument("--tick-spacing", type=int, choices=[256, 64], default=256)
    p_ofr.add_argument("--vol-bps", type=float, default=90.0)
    p_ofr.add_argument("--tvl-usd", type=float, default=None)
    p_ofr.add_argument("--t22-bps", type=float, default=None)
    p_ofr.add_argument("--fee-rate", type=int, default=None)
    p_ofr.add_argument("--fee-authority", default=None)
    p_ofr.add_argument("--tx-version", choices=["v1", "v0"], default="v1")
    p_ofr.add_argument("--json", action="store_true")
    p_ofr.set_defaults(func=_cmd_orca_fee_rate)

    p_pp = sub.add_parser("perp-probe", help="Probe 0x04 Kash perp manipulation floor and 10k USDC reserve guard")
    p_pp.add_argument("--market-id", type=int, default=None)
    p_pp.add_argument("--outcome", type=int, default=0)
    p_pp.add_argument("--reserve-usd", type=float, default=10_000.0)
    p_pp.add_argument("--pi0-bps", type=int, default=5_000)
    p_pp.add_argument("--pi1-bps", type=int, default=7_000)
    p_pp.add_argument("--fee-bps", type=int, default=100)
    p_pp.add_argument("--sell-fee-bps", type=int, default=50)
    p_pp.add_argument("--twap-slots", type=int, default=150)
    p_pp.add_argument("--perp-oi-usd", type=float, default=1_000.0)
    p_pp.add_argument("--rpc", default=DEFAULT_RPC_URL)
    p_pp.add_argument("--json", action="store_true")
    p_pp.set_defaults(func=_cmd_perp_probe)

    p_w = sub.add_parser("watch", help="Pure-stdlib real-time SSE and Solana RFC 6455 WSS event streamer")
    w_grp = p_w.add_mutually_exclusive_group()
    w_grp.add_argument("--auto", action="store_true", help="Try local beacon SSE first, then fallback to Solana wss:// (default)")
    w_grp.add_argument("--sse", action="store_true", help="Stream from SSE endpoint (local beacon or remote edge)")
    w_grp.add_argument("--wss", action="store_true", help="Stream directly from Solana mainnet wss:// via pure-stdlib RFC 6455")
    p_w.add_argument("--sse-url", default=None, help=f"Custom SSE URL (default {DEFAULT_LOCAL_SSE_URL})")
    p_w.add_argument("--wss-url", default=DEFAULT_SOLANA_WSS_URL, help=f"Solana WebSocket URL (default {DEFAULT_SOLANA_WSS_URL})")
    p_w.add_argument("--program-id", default=KASH_PROTOCOL_DEFAULT_PROGRAM_ID)
    p_w.add_argument("--max-events", type=int, default=0)
    p_w.add_argument("--duration-sec", type=float, default=0.0)
    p_w.add_argument("--json", action="store_true", help="Emit newline-delimited JSON (NDJSON)")
    p_w.set_defaults(func=_cmd_watch)

    p_caps = sub.add_parser("caps", help="Dynamic zero-key on-chain capability probe ([0x00] GET_CAPABILITIES KSHC)")
    p_caps.add_argument("--program-id", default=None, help="Monolith program ID to probe (or KASH_PROTOCOL_PROGRAM_ID env)")
    p_caps.add_argument("--standalone", default=None, help="Comma-separated standalone module IDs (e.g. wrap=PUBKEY,longtail=PUBKEY)")
    p_caps.add_argument("--rpc", default=DEFAULT_RPC_URL)
    p_caps.add_argument("--json", action="store_true")
    p_caps.set_defaults(func=_cmd_caps)

    p_cm = sub.add_parser("create-market", help="Unsigned 0x81 TransactionV1 kash_market::create_market builder")
    p_cm.add_argument("--template", type=int, default=5)
    p_cm.add_argument("--n", type=int, default=8)
    p_cm.add_argument("--days", type=int, default=7)
    p_cm.add_argument("--resolve-time", type=int, default=None)
    p_cm.add_argument("--seed", type=float, default=20.0)
    p_cm.add_argument("--title", default="Kash Multi-Outcome Ladder Market")
    p_cm.add_argument("--creator", default=None)
    p_cm.add_argument("--tx-version", choices=["v1", "v0"], default="v1")
    p_cm.add_argument("--json", action="store_true")
    p_cm.set_defaults(func=_cmd_create_market)

    p_dl = sub.add_parser("design-ladder", help="Multi-outcome Kash ladder market designer and template recommender")
    p_dl.add_argument("--topic", default="Milestone Date Ladder")
    p_dl.add_argument("--n", type=int, default=8)
    p_dl.add_argument("--days", type=int, default=7)
    p_dl.add_argument("--seed", type=float, default=20.0)
    p_dl.add_argument("--rebate", type=float, default=0.90)
    p_dl.add_argument("--json", action="store_true")
    p_dl.set_defaults(func=_cmd_design_ladder)

    p_nx = sub.add_parser("nxn", help="Active N x N complete-graph fee-surface arb induction calculator")
    p_nx.add_argument("--nodes", type=int, default=8)
    p_nx.add_argument("--hubs", type=int, default=2)
    p_nx.add_argument("--capital", type=float, default=1000.0)
    p_nx.add_argument("--range-mult", type=float, default=1.10)
    p_nx.add_argument("--burn-bps", type=float, default=20.0)
    p_nx.add_argument("--pool-fee-bps", type=float, default=1.0)
    p_nx.add_argument("--shock-bps", type=float, default=200.0)
    p_nx.add_argument("--sovereign-share", type=float, default=0.50)
    p_nx.add_argument("--grandfathered-orca-config", action="store_true")
    p_nx.add_argument("--json", action="store_true")
    p_nx.set_defaults(func=_cmd_nxn)

    p_ab = sub.add_parser("arb-beacon", help="Live read-only N x N arb opportunity stream and 0x81 4KB bundle sizes")
    p_ab.add_argument("--limit", type=int, default=30)
    p_ab.add_argument("--top", type=int, default=10)
    p_ab.add_argument("--rebate", type=float, default=0.90)
    p_ab.add_argument("--rpc", default=DEFAULT_RPC_URL)
    p_ab.add_argument("--json", action="store_true")
    p_ab.set_defaults(func=_cmd_arb_beacon)

    p_rs = sub.add_parser("rescue-scan", help="Read-only Solana rent, deploy buffer, 0-ATA, and Kash position recovery scan")
    p_rs.add_argument("pubkey")
    p_rs.add_argument("--rpc", default=DEFAULT_RPC_URL)
    p_rs.add_argument("--json", action="store_true")
    p_rs.set_defaults(func=_cmd_rescue_scan)

    def _cmd_vaults(args: argparse.Namespace) -> int:
        info = get_live_endpoints()
        if args.json:
            _dump_json(info)
        else:
            lp = info["lean_proofs"]
            print(
                f"kash-longtail v{__version__} | Lean 4 proofs={lp['count']} (sorry={lp['sorry']}, verifiers={','.join(lp['verifiers'])}) | "
                f"RPC={info['default_rpc_url']}"
            )
            print(f"Live modular sBPFv3 programs: {info['modular_sbpfv3_program_count']} | Live kash_* vaults: {info['live_kash_sbpfv3_vault_count']}")
            for v in info["modular_vaults"]:
                print(f"  {v['id']:<30} {v['kind']:<22} {v['pda']} (slot {v['slot']})")
        return 0

    def _cmd_goldmine(args: argparse.Namespace) -> int:
        fn = {
            "games": fetch_goldmine_games,
            "hot": fetch_goldmine_hot,
            "beacon": fetch_goldmine_beacon,
            "mesh": fetch_goldmine_mesh,
        }[args.feed]
        res = fn(base_url=args.url)
        _dump_json(res)
        return 0

    def _cmd_surebets(args: argparse.Namespace) -> int:
        fn = {
            "games": fetch_surebets_games,
            "live": fetch_surebets_live,
            "activity": fetch_surebets_activity,
        }[args.feed]
        res = fn(base_url=args.url)
        _dump_json(res)
        return 0

    def _cmd_combos(args: argparse.Namespace) -> int:
        res = fetch_holosol_combos(url=args.url)
        _dump_json(res)
        return 0

    def _cmd_pulse(args: argparse.Namespace) -> int:
        res = fetch_holosol_pulse_loop(url=args.url) if args.loop else fetch_holosol_pulse(url=args.url)
        _dump_json(res)
        return 0

    p_vl = sub.add_parser("vaults", help="Inspect 6 live modular sBPFv3 programs, 9 kash_* vaults, 459 Lean proofs, and live endpoints")
    p_vl.add_argument("--json", action="store_true")
    p_vl.set_defaults(func=_cmd_vaults)

    p_gm = sub.add_parser("goldmine", help="Fetch live staccgoldmine.fun JSON feeds (games, hot, beacon, mesh)")
    p_gm.add_argument("--feed", choices=["games", "hot", "beacon", "mesh"], default="games")
    p_gm.add_argument("--url", default=STACC_GOLDMINE_URL)
    p_gm.add_argument("--json", action="store_true")
    p_gm.set_defaults(func=_cmd_goldmine)

    p_sb = sub.add_parser("surebets", help="Fetch live surebets.fun verifiable surebets and blender_binary feeds")
    p_sb.add_argument("--feed", choices=["games", "live", "activity"], default="live")
    p_sb.add_argument("--url", default="https://surebets.fun")
    p_sb.add_argument("--json", action="store_true")
    p_sb.set_defaults(func=_cmd_surebets)

    p_cb = sub.add_parser("combos", help="Fetch live Holosol x402 combos graph from holosol-combos worker")
    p_cb.add_argument("--url", default="https://holosol-combos.jarettrsdunn.workers.dev/api/x402/combos")
    p_cb.add_argument("--json", action="store_true")
    p_cb.set_defaults(func=_cmd_combos)

    p_pl = sub.add_parser("pulse", help="Fetch live Holosol Pulse ecosystem telemetry snapshot or loop")
    p_pl.add_argument("--loop", action="store_true")
    p_pl.add_argument("--url", default=None)
    p_pl.add_argument("--json", action="store_true")
    def _cmd_pulse_wrapped(args: argparse.Namespace) -> int:
        if args.loop:
            res = fetch_holosol_pulse_loop(url=args.url or "https://holosol.xyz/pulse/api/loop")
        else:
            res = fetch_holosol_pulse(url=args.url or "https://holosol.xyz/pulse/api/snapshot")
        _dump_json(res)
        return 0
    p_pl.set_defaults(func=_cmd_pulse_wrapped)

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
