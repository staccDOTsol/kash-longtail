"""Exact longtail, leverage, carry, cancellation, and creator-rebate calculators for Kash."""

from __future__ import annotations

from dataclasses import dataclass
import itertools
import math
from typing import Dict, List, Optional, Sequence, Tuple

from .curve import (
    BPS,
    DEFAULT_PROTOCOL_FEE_BPS,
    DEFAULT_SELL_FEE_BPS,
    MAX_OUTCOMES,
    USDC_TO_WAD,
    WAD,
    CurveMarket,
    buy,
    capital_shares,
    claim,
    isqrt,
    isqrt_ceil_wide,
    liquidity_coeff,
    marginal_price,
    marginal_prices_all,
    mul_div,
    mul_div_ceil,
    net_input_for_exact_tokens_wad,
    protocol_fee,
    replace_term,
    resolve_single,
    sell,
    sell_quote,
    term,
    to_usdc,
    ui_probabilities,
    weight,
    winning_payout_per_token_wad,
)

HOURS_PER_YEAR = 8_760
WRAP_VIRTUAL_SHARES = 1_000
WRAP_VIRTUAL_ASSETS_WAD = 1_000 * USDC_TO_WAD


# ===========================================================================
# 1. Unconditional kSET Floor & Skewed Convexity (W4)
# ===========================================================================


def kset_floor_wad(reserve_wad: int, aggregate_val: int, num_outcomes: int, quantity_wad: int = WAD) -> int:
    """Strict conservative kSET lower bound: floor(R * q / isqrt_ceil_wide(A * n))."""
    if num_outcomes < 2 or num_outcomes > MAX_OUTCOMES:
        raise ValueError(f"num_outcomes out of range: {num_outcomes}")
    if quantity_wad == 0 or reserve_wad == 0 or aggregate_val == 0:
        return 0
    denom = isqrt_ceil_wide(aggregate_val * num_outcomes)
    return (reserve_wad * quantity_wad) // denom


def kset_floor_from_lambda_wad(lambda_wad: int, num_outcomes: int, quantity_wad: int = WAD) -> int:
    """Conservative kSET floor derived directly from lambda_wad."""
    if num_outcomes < 2 or num_outcomes > MAX_OUTCOMES:
        raise ValueError(f"num_outcomes out of range: {num_outcomes}")
    if quantity_wad == 0 or lambda_wad == 0:
        return 0
    denom = isqrt_ceil_wide(num_outcomes * WAD * WAD)
    return (lambda_wad * quantity_wad) // denom


def multi_winner_kset_floor_wad(
    reserve_wad: int,
    aggregate_val: int,
    num_outcomes: int,
    k_winners: int,
    quantity_wad: int = WAD,
) -> int:
    """Multi-winner kSET floor for k winners out of n: <= R * q * sqrt(k / (n * A))."""
    if k_winners <= 0 or k_winners > num_outcomes:
        raise ValueError(f"k_winners must be in 1..{num_outcomes}, got {k_winners}")
    if quantity_wad == 0 or reserve_wad == 0 or aggregate_val == 0:
        return 0
    if k_winners == 1:
        return kset_floor_wad(reserve_wad, aggregate_val, num_outcomes, quantity_wad)
    denom = isqrt_ceil_wide(aggregate_val * num_outcomes * k_winners)
    return (reserve_wad * quantity_wad * k_winners) // denom


@dataclass(frozen=True)
class KsetSkewedConvexity:
    quantity_wad: int
    net_curve_cost_wad: int
    gross_mint_cost_usdc: int
    post_mint_floor_usdc: int
    max_safe_borrow_usdc: int
    net_equity_required_usdc: int
    effective_leverage_bps: int
    floor_coverage_bps: int
    outcome_payouts_usdc: Tuple[int, ...]
    max_underdog_multiple_bps: int
    skew_ratio_bps: int
    borrow_carry_cost_usdc: int


def simulate_kset_skewed_convexity(
    market: CurveMarket,
    quantity_wad: int = WAD,
    ltv_bps: int = 9_000,
    borrow_apr_bps: int = 1_200,
    hold_days: int = 30,
) -> KsetSkewedConvexity:
    n = market.n
    sim = market
    total_net_curve_wad = 0
    total_gross_usdc = 0
    for i in range(n):
        coeff = weight(n, i)
        net_wad = net_input_for_exact_tokens_wad(sim.aggregate, sim.reserve, coeff, sim.supplies[i], quantity_wad)
        net_usdc = mul_div_ceil(net_wad, 1, USDC_TO_WAD)
        gross_usdc = net_usdc if sim.fee_bps >= BPS else mul_div_ceil(net_usdc, BPS, BPS - sim.fee_bps)
        prev_res = sim.reserve
        sim, _ = buy(sim, i, gross_usdc)
        total_net_curve_wad += sim.reserve - prev_res
        total_gross_usdc += gross_usdc

    floor_wad = kset_floor_wad(sim.reserve, sim.aggregate, n, quantity_wad)
    floor_usdc = to_usdc(floor_wad)
    max_safe_borrow = mul_div(floor_usdc, ltv_bps, BPS)
    net_equity = total_gross_usdc - max_safe_borrow if total_gross_usdc > max_safe_borrow else 1
    eff_lev_bps = mul_div(total_gross_usdc, BPS, net_equity)
    floor_cov_bps = mul_div(floor_usdc, BPS, total_gross_usdc) if total_gross_usdc > 0 else 0
    payouts = tuple(to_usdc(mul_div(sim.reserve, quantity_wad, s)) if s > 0 else 0 for s in sim.supplies)
    max_payout = max(payouts) if payouts else 0
    borrow_carry = mul_div(max_safe_borrow * borrow_apr_bps, hold_days, BPS * 365)
    net_max_profit = max(0, max_payout - max_safe_borrow - borrow_carry)
    max_dog_mult_bps = mul_div(net_max_profit, BPS, net_equity)
    min_s = min(market.supplies)
    max_s = max(market.supplies)
    skew_bps = mul_div(max_s, BPS, min_s) if min_s > 0 else 0
    return KsetSkewedConvexity(
        quantity_wad=quantity_wad,
        net_curve_cost_wad=total_net_curve_wad,
        gross_mint_cost_usdc=total_gross_usdc,
        post_mint_floor_usdc=floor_usdc,
        max_safe_borrow_usdc=max_safe_borrow,
        net_equity_required_usdc=net_equity,
        effective_leverage_bps=eff_lev_bps,
        floor_coverage_bps=floor_cov_bps,
        outcome_payouts_usdc=payouts,
        max_underdog_multiple_bps=max_dog_mult_bps,
        skew_ratio_bps=skew_bps,
        borrow_carry_cost_usdc=borrow_carry,
    )


# ===========================================================================
# 2. L1 (P_UI) vs L2 (pi) Odds Distortion Analyzer
# ===========================================================================


def l1_vs_l2_distortion(market: CurveMarket, probe_usdc: int = 5_000_000) -> Dict[str, object]:
    """Compare L1 UI probabilities (s_i / sum s) against true L2 capital shares (w_i s_i^2 / A)."""
    prices = market.prices()
    probs = ui_probabilities(prices)
    shares = capital_shares(market.supplies)
    outcomes: List[Dict[str, object]] = []
    max_gap_bps = 0
    top_underdog_idx = 0
    top_underdog_gap = -10_000

    for i in range(market.n):
        p_ui = probs[i] / WAD
        pi = shares[i] / WAD
        gap_bps = int(round((p_ui - pi) * BPS))
        max_gap_bps = max(max_gap_bps, abs(gap_bps))
        if gap_bps > top_underdog_gap:
            top_underdog_gap = gap_bps
            top_underdog_idx = i
        probe_payout_usdc = 0
        probe_mult = 0.0
        if market.status == "active" and probe_usdc > 0:
            nxt, tok = buy(market, i, probe_usdc)
            probe_payout_usdc = to_usdc(mul_div(tok, winning_payout_per_token_wad(nxt.reserve, nxt.supplies[i]), WAD))
            probe_mult = probe_payout_usdc / probe_usdc
        outcomes.append(
            {
                "outcome": i,
                "p_ui": round(p_ui, 6),
                "l2_pi": round(pi, 6),
                "gap_bps": gap_bps,
                "marginal_multiple": round(1.0 / pi, 4) if pi > 0 else 0.0,
                "probe_usdc": probe_usdc,
                "probe_win_payout_usdc": probe_payout_usdc,
                "probe_multiple": round(probe_mult, 4),
            }
        )

    return {
        "n": market.n,
        "max_gap_bps": max_gap_bps,
        "top_underdog_outcome": top_underdog_idx,
        "top_underdog_gap_bps": top_underdog_gap,
        "outcomes": outcomes,
    }


# ===========================================================================
# 3. W5 Super-Additive Geometric Split-Sell Self-Rebate & Multi-Leg Unwind
# ===========================================================================


def split_sell_exact(
    market: CurveMarket,
    outcome: int,
    total_tokens_wad: int,
    k_chunks: int,
    geometric_norm: bool = True,
    rebate_rate: float = 0.0,
) -> Tuple[CurveMarket, int, float, int]:
    """Execute exact K-chunk split-sell on CurveMarket.

    Returns (final_market, total_onchain_net_usdc, creator_rebated_usd, final_lambda_wad).
    """
    if k_chunks < 1:
        raise ValueError("k_chunks must be >= 1")
    if k_chunks == 1:
        nxt, net = sell(market, outcome, total_tokens_wad)
        fee = nxt.fees_usdc - market.fees_usdc
        return nxt, net, (net + rebate_rate * fee) / 1e6, nxt.lam()

    s_start = market.supplies[outcome]
    s_end = s_start - total_tokens_wad
    coeff = weight(market.n, outcome)
    a0 = market.aggregate
    af = replace_term(a0, coeff, s_start, s_end)
    norm0 = math.sqrt(a0)
    normf = math.sqrt(af)
    alpha = normf / norm0

    targets: List[int] = []
    if geometric_norm:
        other_a = a0 - term(coeff, s_start)
        prev_s = s_start
        for k in range(1, k_chunks):
            target_norm = norm0 * (alpha ** (k / k_chunks))
            target_a = target_norm * target_norm
            rem_term = max(0.0, target_a - other_a)
            s_k = int(math.sqrt(rem_term * WAD / coeff))
            s_k = max(s_end, min(prev_s, s_k))
            dq = prev_s - s_k
            targets.append(dq)
            prev_s = s_k
        targets.append(prev_s - s_end)
    else:
        base = total_tokens_wad // k_chunks
        targets = [base] * (k_chunks - 1) + [total_tokens_wad - base * (k_chunks - 1)]

    cur = market
    total_net = 0
    total_creator_usd = 0.0
    for dq in targets:
        if dq <= 0:
            continue
        nxt, net = sell(cur, outcome, dq)
        fee = nxt.fees_usdc - cur.fees_usdc
        total_net += net
        total_creator_usd += (net + rebate_rate * fee) / 1e6
        cur = nxt
    return cur, total_net, total_creator_usd, cur.lam()


def split_sell_rebate_report(
    market: CurveMarket,
    outcome: int,
    tokens_wad: int,
    k_chunks: int = 16,
    rebate_rate: float = 0.0,
) -> Dict[str, object]:
    _, net_1, cre_1, lam_1 = split_sell_exact(market, outcome, tokens_wad, 1, True, rebate_rate)
    _, net_k, cre_k, lam_k = split_sell_exact(market, outcome, tokens_wad, k_chunks, True, rebate_rate)
    gain_bps = ((net_k / net_1) - 1.0) * BPS if net_1 > 0 else 0.0
    s0 = market.supplies[outcome]
    af = replace_term(market.aggregate, weight(market.n, outcome), s0, s0 - tokens_wad)
    alpha = math.sqrt(af / market.aggregate)
    phi_s = market.sell_fee_bps / BPS
    single_ratio = (1.0 - phi_s) * (1.0 - alpha)
    lim_ratio = 1.0 - (alpha ** (1.0 - phi_s))
    lim_gain_bps = (lim_ratio / single_ratio - 1.0) * BPS if single_ratio > 0 else 0.0
    return {
        "k_chunks": k_chunks,
        "alpha": round(alpha, 6),
        "single_shot_net_usdc": net_1,
        "split_net_usdc": net_k,
        "gain_usdc": net_k - net_1,
        "gain_bps": round(gain_bps, 4),
        "continuous_limit_gain_bps": round(lim_gain_bps, 4),
        "creator_single_usd": round(cre_1, 6),
        "creator_split_usd": round(cre_k, 6),
        "lambda_single_wad": lam_1,
        "lambda_split_wad": lam_k,
    }


def optimal_kset_unwind_order(
    market: CurveMarket,
    quantities_wad: Sequence[int],
) -> Dict[str, object]:
    """Enumerate all unwind permutations (for n <= 6) and return best vs worst net USDC."""
    n = len(quantities_wad)
    if n != market.n:
        raise ValueError("quantities_wad length must equal market.n")
    if n > 6:
        raise ValueError("Exhaustive permutation search limited to n <= 6")
    results: List[Tuple[int, Tuple[int, ...]]] = []
    for perm in itertools.permutations(range(n)):
        cur = market
        tot = 0
        for idx in perm:
            if quantities_wad[idx] > 0:
                cur, net = sell(cur, idx, quantities_wad[idx])
                tot += net
        results.append((tot, perm))
    results.sort(reverse=True)
    best_usdc, best_perm = results[0]
    worst_usdc, worst_perm = results[-1]
    spread_bps = ((best_usdc / worst_usdc) - 1.0) * BPS if worst_usdc > 0 else 0.0
    return {
        "best_order": list(best_perm),
        "best_usdc": best_usdc,
        "worst_order": list(worst_perm),
        "worst_usdc": worst_usdc,
        "ordering_gain_usdc": best_usdc - worst_usdc,
        "ordering_gain_bps": round(spread_bps, 4),
    }


# ===========================================================================
# 4. W9 Optimal Genesis Snipe Calculator
# ===========================================================================


def analytic_genesis_snipe(
    n: int,
    seed_usd: float,
    fee_bps: int = DEFAULT_PROTOCOL_FEE_BPS,
    rebate_rate: float = 0.0,
) -> Dict[str, float]:
    """Closed-form optimal genesis snipe X*(n, R_0, fee_bps, rebate_rate)."""
    if n < 2 or seed_usd <= 0:
        raise ValueError("n >= 2 and seed_usd > 0 required")
    phi = fee_bps / BPS
    eff_phi = (phi * (1.0 - rebate_rate)) / (1.0 - rebate_rate * phi) if rebate_rate > 0 else phi
    if eff_phi <= 0.0:
        cap = seed_usd * (1.0 - 1.0 / math.sqrt(n))
        return {
            "x_gross_onchain_usd": float("inf"),
            "x_net_outlay_usd": float("inf"),
            "profit_opt": cap,
            "seed_recovery_pct": (cap / seed_usd) * 100.0,
            "roi_pct": 0.0,
            "treasury_genesis_floor_usd": seed_usd / math.sqrt(n),
        }
    k_val = (((n - 1.0) * (1.0 - eff_phi)) / eff_phi) ** (1.0 / 3.0)
    u_opt = math.sqrt(((n - 1.0) + k_val * k_val) / n)
    net_outlay_opt = seed_usd * (u_opt - 1.0) / (1.0 - eff_phi)
    gross_onchain_opt = net_outlay_opt / (1.0 - rebate_rate * phi) if rebate_rate > 0 else net_outlay_opt
    profit_opt = seed_usd * (
        1.0 / (1.0 - eff_phi) - (1.0 / math.sqrt(n)) * ((1.0 + (n - 1.0) / (k_val * k_val)) ** 1.5)
    )
    return {
        "x_gross_onchain_usd": round(gross_onchain_opt, 6),
        "x_net_outlay_usd": round(net_outlay_opt, 6),
        "profit_opt": round(profit_opt, 6),
        "seed_recovery_pct": round((profit_opt / seed_usd) * 100.0, 4),
        "roi_pct": round((profit_opt / net_outlay_opt) * 100.0, 4) if net_outlay_opt > 0 else 0.0,
        "treasury_genesis_floor_usd": round(seed_usd / math.sqrt(n), 6),
    }


def genesis_snipe_exact(
    n: int,
    seed_usdc: int,
    fee_bps: int = DEFAULT_PROTOCOL_FEE_BPS,
    sell_fee_bps: int = DEFAULT_SELL_FEE_BPS,
    rebate_rate: float = 0.0,
) -> Dict[str, object]:
    """Integer-verified W9 genesis snipe executing exact buy + resolve_single + claim."""
    from .curve import genesis as mk_genesis

    ana = analytic_genesis_snipe(n, seed_usdc / 1e6, fee_bps, rebate_rate)
    gross_atomic = int(round(ana["x_gross_onchain_usd"] * 1e6))
    m0 = mk_genesis(n, seed_usdc, fee_bps=fee_bps, sell_fee_bps=sell_fee_bps)
    m1, tok = buy(m0, 0, gross_atomic)
    m_res = resolve_single(m1, 0)
    m_after_u, u_pay = claim(m_res, 0, tok)
    _, g_pay = claim(m_after_u, 0, m_res.genesis_leg_wad, genesis_leg=True)
    rebated_outlay = (gross_atomic - rebate_rate * m1.fees_usdc) / 1e6
    profit_usd = u_pay / 1e6 - rebated_outlay
    return {
        "n": n,
        "seed_usdc": seed_usdc,
        "gross_buy_usdc": gross_atomic,
        "tokens_minted_wad": tok,
        "user_payout_usdc": u_pay,
        "genesis_harvest_usdc": g_pay,
        "protocol_fee_usdc": m1.fees_usdc,
        "zero_sum_exact": (u_pay + g_pay + m1.fees_usdc) == (seed_usdc + gross_atomic),
        "net_outlay_usd": round(rebated_outlay, 6),
        "net_profit_usd": round(profit_usd, 6),
        "seed_recovery_pct": round((profit_usd / (seed_usdc / 1e6)) * 100.0, 4),
        "roi_pct": round((profit_usd / rebated_outlay) * 100.0, 4) if rebated_outlay > 0 else 0.0,
    }


# ===========================================================================
# 5. Post-Freeze Carry APR & Dispute Insurance (kash_carry)
# ===========================================================================


def unlevered_carry_apr(discount: float, hours: float) -> Tuple[float, float]:
    if not (0.0 < discount < 1.0) or hours <= 0.0:
        raise ValueError("discount must be in (0, 1) and hours > 0")
    hpr = discount / (1.0 - discount)
    apr = hpr * (HOURS_PER_YEAR / hours)
    return hpr, apr


def levered_carry_apr_on_cost(
    discount: float,
    hours: float,
    ltv_cost: float,
    borrow_apr: float,
) -> Tuple[float, float]:
    if not (0.0 <= ltv_cost < 1.0):
        raise ValueError("ltv_cost must be in [0, 1)")
    tau = hours / HOURS_PER_YEAR
    p = 1.0 - discount
    b = ltv_cost * p
    e = (1.0 - ltv_cost) * p
    net_profit = 1.0 - p - b * borrow_apr * tau
    hpr = net_profit / e
    return hpr, hpr / tau


def levered_carry_apr_on_par(
    discount: float,
    hours: float,
    ltv_par: float,
    borrow_apr: float,
) -> Tuple[float, float]:
    p = 1.0 - discount
    if not (0.0 <= ltv_par < p):
        raise ValueError("ltv_par must be in [0, 1 - discount)")
    tau = hours / HOURS_PER_YEAR
    e = p - ltv_par
    net_profit = discount - ltv_par * borrow_apr * tau
    hpr = net_profit / e
    return hpr, hpr / tau


def post_freeze_carry_quote(
    reserve_wad: int,
    winning_supply_wad: int,
    quantity_wad: int,
    discount_bps: int,
    lockup_hours: int,
    borrow_apr_bps: int = 1_000,
    dispute_insurance_bps: int = 50,
) -> Dict[str, int]:
    par_usdc = to_usdc(mul_div(reserve_wad, quantity_wad, winning_supply_wad))
    bid_usdc = mul_div(par_usdc, BPS - discount_bps, BPS)
    gross_spread = par_usdc - bid_usdc
    borrow_cost = mul_div(bid_usdc * borrow_apr_bps, lockup_hours, BPS * HOURS_PER_YEAR)
    ins_prem = mul_div(par_usdc, dispute_insurance_bps, BPS)
    net_profit = gross_spread - borrow_cost - ins_prem
    ann_net_apr_bps = (
        mul_div(net_profit * HOURS_PER_YEAR, BPS, bid_usdc * lockup_hours)
        if bid_usdc > 0 and lockup_hours > 0 and net_profit > 0
        else 0
    )
    be_rev_bps = mul_div(gross_spread, BPS, par_usdc) if par_usdc > 0 and gross_spread > 0 else 0
    return {
        "quantity_wad": quantity_wad,
        "par_redemption_usdc": par_usdc,
        "discounted_bid_usdc": bid_usdc,
        "gross_spread_usdc": gross_spread,
        "borrow_cost_usdc": borrow_cost,
        "dispute_insurance_premium_usdc": ins_prem,
        "net_carry_profit_usdc": net_profit,
        "annualized_net_apr_bps": ann_net_apr_bps,
        "breakeven_reversal_prob_bps": be_rev_bps,
    }


def dispute_insurance_breakeven(
    premium_rate: float,
    cancel_prob: float,
    capital_share_pi: float,
) -> Dict[str, float]:
    """Exact 100%-escrow dispute-insurance breakeven reversal prob p_rev* = max(0, rho - p_can * (1 - pi))."""
    haircut = max(0.0, 1.0 - capital_share_pi)
    p_rev_star = max(0.0, premium_rate - cancel_prob * haircut)
    underwriter_collateral = 1.0 - premium_rate
    return {
        "premium_rate": premium_rate,
        "underwriter_collateral_ratio": underwriter_collateral,
        "escrow_solvency_ratio": underwriter_collateral + premium_rate,
        "cancel_haircut": haircut,
        "breakeven_reversal_prob": p_rev_star,
    }


# ===========================================================================
# 6. Cancellation Crossover & Bit-Exact rKSH / cKSH SplitVault
# ===========================================================================


def cancellation_crossover(
    reserve_wad: int,
    aggregate_val: int,
    supplies: Sequence[int],
    outcome: int,
    quantity_wad: int,
    subjective_win_prob_wad: int,
) -> Dict[str, object]:
    n = len(supplies)
    coeff = weight(n, outcome)
    s = supplies[outcome]
    p = marginal_price(reserve_wad, aggregate_val, coeff, s)
    v = winning_payout_per_token_wad(reserve_wad, s)
    pi = capital_shares(supplies)[outcome]
    cancel_refund = to_usdc(mul_div(quantity_wad, p, WAD))
    expected_res = to_usdc(mul_div(mul_div(quantity_wad, v, WAD), subjective_win_prob_wad, WAD))
    return {
        "outcome": outcome,
        "marginal_price_wad": p,
        "winning_payout_per_token_wad": v,
        "crossover_win_prob_wad": pi,
        "subjective_win_prob_wad": subjective_win_prob_wad,
        "cancel_refund_usdc": cancel_refund,
        "expected_resolution_usdc": expected_res,
        "cancel_advantage_usdc": cancel_refund - expected_res,
        "prefer_cancel": cancel_refund > expected_res,
    }


def kset_cancel_crossover(market: CurveMarket, quantity_wad: int = WAD) -> Dict[str, object]:
    """Exact kSET cancel snapshot vs per-outcome single-winner resolution payouts."""
    prices = market.prices()
    cancel_total_wad = sum(mul_div(quantity_wad, p, WAD) for p in prices)
    win_payouts = [mul_div(market.reserve, quantity_wad, s) for s in market.supplies]
    fav_idx = max(range(market.n), key=lambda i: market.supplies[i])
    fav_payout = win_payouts[fav_idx]
    ratio = cancel_total_wad / fav_payout if fav_payout > 0 else 0.0
    return {
        "favorite_outcome": fav_idx,
        "cancel_total_wad": cancel_total_wad,
        "favorite_win_payout_wad": fav_payout,
        "cancel_over_fav_ratio": round(ratio, 6),
        "cancel_bonus_vs_fav_pct": round((ratio - 1.0) * 100.0, 4),
        "theoretical_peak_ratio": round((1.0 + math.sqrt(market.n)) / 2.0, 6),
    }


@dataclass
class SplitVault:
    """Bit-exact integer model of a pooled rKSH (resolution-only) + cKSH (cancel-only) vault."""

    outcome: int
    ksh_balance_wad: int = 0
    r_supply_wad: int = 0
    c_supply_wad: int = 0
    settled_status: str = "active"
    usdc_balance: int = 0

    def split(self, amount_wad: int) -> Tuple[int, int]:
        if self.settled_status != "active" or amount_wad <= 0:
            raise ValueError("Vault must be active and amount positive")
        self.ksh_balance_wad += amount_wad
        self.r_supply_wad += amount_wad
        self.c_supply_wad += amount_wad
        return amount_wad, amount_wad

    def merge(self, amount_wad: int) -> int:
        if self.settled_status != "active" or not (0 < amount_wad <= self.ksh_balance_wad):
            raise ValueError("Invalid merge amount or state")
        self.ksh_balance_wad -= amount_wad
        self.r_supply_wad -= amount_wad
        self.c_supply_wad -= amount_wad
        return amount_wad

    def settle(self, market: CurveMarket) -> CurveMarket:
        if self.settled_status != "active" or market.status not in ("resolved", "cancelled"):
            raise ValueError("Invalid settlement transition")
        m_after, payout = claim(market, self.outcome, self.ksh_balance_wad)
        self.settled_status = market.status
        self.usdc_balance = payout
        self.ksh_balance_wad = 0
        return m_after

    def claim_r(self, burn_wad: int) -> int:
        if self.settled_status not in ("resolved", "cancelled") or not (0 < burn_wad <= self.r_supply_wad):
            raise ValueError("Invalid claim_r")
        if self.settled_status == "cancelled":
            self.r_supply_wad -= burn_wad
            return 0
        out = self.usdc_balance if burn_wad == self.r_supply_wad else mul_div(burn_wad, self.usdc_balance, self.r_supply_wad)
        self.usdc_balance -= out
        self.r_supply_wad -= burn_wad
        return out

    def claim_c(self, burn_wad: int) -> int:
        if self.settled_status not in ("resolved", "cancelled") or not (0 < burn_wad <= self.c_supply_wad):
            raise ValueError("Invalid claim_c")
        if self.settled_status == "resolved":
            self.c_supply_wad -= burn_wad
            return 0
        out = self.usdc_balance if burn_wad == self.c_supply_wad else mul_div(burn_wad, self.usdc_balance, self.c_supply_wad)
        self.usdc_balance -= out
        self.c_supply_wad -= burn_wad
        return out


# ===========================================================================
# 7. Creator-Rebate Optimizer
# ===========================================================================


def creator_rebate_corridor(
    rebate_rate: float = 0.90,
    protocol_fee_bps: int = DEFAULT_PROTOCOL_FEE_BPS,
    sell_fee_bps: int = DEFAULT_SELL_FEE_BPS,
    seed_usd: float = 20.0,
) -> Dict[str, float]:
    """Compute creator effective buy/sell drag, round-trip corridor, structural arb edge, and break-even volume."""
    phi = protocol_fee_bps / BPS
    phi_s = sell_fee_bps / BPS
    eff_buy_drag = 1.0 - (1.0 - phi) / (1.0 - rebate_rate * phi)
    eff_sell_drag = 1.0 - (1.0 - phi_s) * (1.0 - (1.0 - rebate_rate) * phi)
    rt_creator = 1.0 - ((1.0 - phi) * (1.0 - phi_s) * (1.0 - (1.0 - rebate_rate) * phi)) / (1.0 - rebate_rate * phi)
    rt_external = 1.0 - (1.0 - phi) * (1.0 - phi_s) * (1.0 - phi)
    breakeven_vol = seed_usd / (phi * rebate_rate) if phi * rebate_rate > 0 else float("inf")
    return {
        "rebate_rate": rebate_rate,
        "eff_buy_drag_bps": round(eff_buy_drag * BPS, 4),
        "eff_sell_drag_bps": round(eff_sell_drag * BPS, 4),
        "creator_round_trip_bps": round(rt_creator * BPS, 4),
        "external_round_trip_bps": round(rt_external * BPS, 4),
        "structural_edge_bps": round((rt_external - rt_creator) * BPS, 4),
        "breakeven_volume_usd": round(breakeven_vol, 4),
    }


# ===========================================================================
# 8. Formal Parity Engines (Tranches, Freeze-Cliff LTV, Perp Floor, Cascade Band, Wrap Shares)
# ===========================================================================


def distribute_tranche_claims(
    total_units_wad: int,
    senior_cap_per_unit_wad: int,
    total_redeemed_usdc: int,
    senior_holders_wad: Sequence[int],
    junior_holders_wad: Sequence[int],
) -> Dict[str, object]:
    senior_cap_total_usdc = to_usdc(mul_div(total_units_wad, senior_cap_per_unit_wad, WAD))
    senior_pool_usdc = min(total_redeemed_usdc, senior_cap_total_usdc)
    junior_pool_usdc = total_redeemed_usdc - senior_pool_usdc
    senior_claims = [mul_div(senior_pool_usdc, h, total_units_wad) if total_units_wad > 0 else 0 for h in senior_holders_wad]
    junior_claims = [mul_div(junior_pool_usdc, h, total_units_wad) if total_units_wad > 0 else 0 for h in junior_holders_wad]
    sum_s = sum(senior_claims)
    sum_j = sum(junior_claims)
    return {
        "senior_cap_total_usdc": senior_cap_total_usdc,
        "senior_pool_usdc": senior_pool_usdc,
        "junior_pool_usdc": junior_pool_usdc,
        "senior_claims_usdc": senior_claims,
        "junior_claims_usdc": junior_claims,
        "sum_senior_claims_usdc": sum_s,
        "sum_junior_claims_usdc": sum_j,
        "senior_dust_usdc": senior_pool_usdc - sum_s,
        "junior_dust_usdc": junior_pool_usdc - sum_j,
        "total_claimed_le_redeemed": (sum_s + sum_j) <= total_redeemed_usdc,
    }


def freeze_cliff_max_ltv_bps(
    now_secs: int,
    initial_max_ltv_bps: int,
    freeze_time: int,
    freeze_buffer_secs: int,
    ramp_duration_secs: int,
) -> int:
    t_liq = max(0, freeze_time - freeze_buffer_secs)
    if now_secs >= t_liq:
        return 0
    if ramp_duration_secs == 0:
        return initial_max_ltv_bps
    t_start = max(0, t_liq - ramp_duration_secs)
    if now_secs <= t_start:
        return initial_max_ltv_bps
    return mul_div(initial_max_ltv_bps, t_liq - now_secs, ramp_duration_secs)


def single_leg_net_sell_value_usdc(market: CurveMarket, outcome: int, tokens_wad: int) -> int:
    if tokens_wad == 0:
        return 0
    coeff = weight(market.n, outcome)
    supply = market.supplies[outcome]
    if tokens_wad > supply - market.genesis_leg_wad:
        return 0
    _, _, net_wad = sell_quote(market.aggregate, market.reserve, coeff, supply, tokens_wad, market.sell_fee_bps)
    gross = to_usdc(net_wad)
    fee = protocol_fee(gross, market.fee_bps)
    return max(0, gross - fee)


def perp_manipulation_floor(
    reserve_wad: int,
    pi0_bps: int,
    pi1_bps: int,
    fee_bps: int,
    sell_fee_bps: int,
    twap_slots: int,
    perp_oi_usdc: int,
) -> Dict[str, object]:
    r1_wad = isqrt((reserve_wad * reserve_wad * (BPS - pi0_bps)) // (BPS - pi1_bps))
    delta_r_wad = max(0, r1_wad - reserve_wad)
    delta_pi_bps = max(0, pi1_bps - pi0_bps)
    delta_r_lin = mul_div(reserve_wad, delta_pi_bps, BPS)
    gross_buy = mul_div_ceil(delta_r_wad, BPS, BPS - fee_bps)
    after_amm = mul_div(delta_r_wad, BPS - sell_fee_bps, BPS)
    after_proto = mul_div(after_amm, BPS - fee_bps, BPS)
    rt_burn = max(0, gross_buy - after_proto)
    max_extract = mul_div(perp_oi_usdc * USDC_TO_WAD, delta_pi_bps, BPS * twap_slots)
    return {
        "r1_wad": r1_wad,
        "delta_r_wad": delta_r_wad,
        "delta_r_linear_lower_bound_wad": delta_r_lin,
        "attacker_gross_buy_wad": gross_buy,
        "attacker_round_trip_burn_wad": rt_burn,
        "max_one_slot_twap_extract_wad": max_extract,
        "one_slot_attack_unprofitable": rt_burn >= max_extract,
    }


def evaluate_cascade_band_exact(
    f_bps: int,
    phi_bps: int,
    w: int,
    kr: int,
    n: int,
    shock_r_bps: int,
    eff_shock_bps: int,
    kash_outer_band_bps: int,
) -> Dict[str, object]:
    c_tri_bps = w * (kr + 1) * f_bps
    secondary_tri_cost_bps = c_tri_bps + 3 * phi_bps
    num = 8 * (n + 1) * (f_bps + 2 * phi_bps)
    den = 4 * n
    inside_outer = secondary_tri_cost_bps < kash_outer_band_bps
    below_choke = c_tri_bps < shock_r_bps
    pos_burn = eff_shock_bps * den < num
    return {
        "c_tri_bps": c_tri_bps,
        "secondary_tri_cost_bps": secondary_tri_cost_bps,
        "cascade_breakeven_shock_bps_num": num,
        "cascade_breakeven_shock_bps_den": den,
        "inside_kash_outer_band": inside_outer,
        "below_tax_choke": below_choke,
        "positive_net_burn_pnl": pos_burn,
        "all_band_conditions_hold": inside_outer and below_choke and pos_burn,
    }


def wrap_mint_shares_virtual_floor(
    delta_pos_wad: int,
    wrapped_supply: int,
    tracked_pos_before_wad: int,
    virtual_shares: int = WRAP_VIRTUAL_SHARES,
    virtual_assets_wad: int = WRAP_VIRTUAL_ASSETS_WAD,
) -> int:
    if delta_pos_wad <= 0:
        raise ValueError("delta_pos_wad must be positive")
    minted = mul_div(delta_pos_wad, wrapped_supply + virtual_shares, tracked_pos_before_wad + virtual_assets_wad)
    if minted == 0:
        raise ValueError("zero shares minted")
    return minted


def wrap_redeem_pos_virtual_floor(
    burn_shares: int,
    wrapped_supply: int,
    tracked_pos_wad: int,
    virtual_shares: int = WRAP_VIRTUAL_SHARES,
    virtual_assets_wad: int = WRAP_VIRTUAL_ASSETS_WAD,
) -> int:
    if burn_shares <= 0 or wrapped_supply <= 0 or burn_shares > wrapped_supply:
        raise ValueError("Invalid wrap redeem parameters")
    raw = mul_div(burn_shares, tracked_pos_wad + virtual_assets_wad, wrapped_supply + virtual_shares)
    return min(raw, tracked_pos_wad)


# ===========================================================================
# 9. Multi-Outcome Ladder Designer & Active N x N Arb Induction Calculator
# ===========================================================================


def design_ladder_market(
    topic: str,
    num_outcomes: int = 8,
    horizon_days: int = 7,
    seed_usd: float = 20.0,
    rebate_rate: float = 0.90,
) -> Dict[str, object]:
    """Recommend optimal Kash template, seed discipline, and multi-outcome ladder metrics."""
    n = max(2, min(100, num_outcomes))
    if horizon_days <= 7:
        rec_template = 5
        template_note = "Template 5 (5m freeze, 7d cancel grace) maximizes short-dated fee velocity"
    elif horizon_days <= 30:
        rec_template = 12
        template_note = "Template 12 (12h freeze, 7d cancel grace) enables post-freeze carry without 30d lockup"
    else:
        rec_template = 13
        template_note = "Template 13 (24h freeze, 7d cancel grace) strictly dominates Template 3 (30d grace)"
    snipe = analytic_genesis_snipe(n, seed_usd, fee_bps=100, rebate_rate=rebate_rate)
    peak_kset_cancel_bonus_pct = ((1.0 + math.sqrt(n)) / 2.0 - 1.0) * 100.0
    cor = creator_rebate_corridor(rebate_rate, seed_usd=seed_usd)
    return {
        "topic": topic,
        "recommended_n": n,
        "recommended_template_id": rec_template,
        "template_rationale": template_note,
        "recommended_seed_usd": 20.0,
        "seed_warning": seed_usd > 20.0,
        "compute_unit_limit": 300_000 if n >= 40 else 200_000,
        "w9_genesis_recovery_pct": snipe["seed_recovery_pct"],
        "peak_kset_cancel_bonus_pct": round(peak_kset_cancel_bonus_pct, 2),
        "breakeven_volume_usd": cor["breakeven_volume_usd"],
        "assistant_api_endpoint": "POST https://api.kash.bot/v1/market-conversations",
    }


def nxn_induction_metrics(
    nodes: int = 8,
    capital_usd: float = 1_000.0,
    range_mult: float = 1.10,
    burn_fee_bps: float = 20.0,
    pool_fee_bps: float = 1.0,
    exogenous_shock_bps: float = 200.0,
    sovereign_share: float = 0.50,
    kash_outer_band_bps: float = 248.0,
    hubs: int = 2,
    grandfathered_orca_config: bool = False,
    kash_outcomes: int = 100,
) -> Dict[str, object]:
    """Active N x N complete-graph K_N + renounced-hub H + Kash coupled-oscillator induction metrics."""
    if nodes < 2 or range_mult <= 1.0 or hubs < 0:
        raise ValueError("nodes >= 2, hubs >= 0, and range_mult > 1.0 required")
    edges = (nodes * (nodes - 1)) // 2
    hub_edges = nodes * hubs + (hubs * (hubs - 1)) // 2
    direct_edges_per_shock = nodes - 1
    triangular_paths_per_shock = ((nodes - 1) * (nodes - 2)) // 2
    kappa_clmm = 1.0 / (4.0 * (1.0 - 1.0 / math.sqrt(range_mult)))
    capital_per_pool = capital_usd / edges
    eff_depth_per_pool = capital_per_pool * kappa_clmm
    sovereign_eff_factor = 4.0 * sovereign_share * (1.0 - sovereign_share)
    edge_friction_bps = burn_fee_bps + pool_fee_bps
    two_hop_hub_bps = 2.0 * edge_friction_bps
    tri_friction_bps = 3.0 * edge_friction_bps
    orca_cut_bps = 0.0 if grandfathered_orca_config else pool_fee_bps * 0.13
    retention_pct = ((edge_friction_bps - orca_cut_bps) / edge_friction_bps * 100.0) if edge_friction_bps > 0 else 100.0
    inside_kash_band = tri_friction_bps < kash_outer_band_bps
    below_choke = edge_friction_bps < exogenous_shock_bps
    rho = min(0.85, (burn_fee_bps / 10_000.0) * direct_edges_per_shock)
    feedback_multiplier = 1.0 / (1.0 - rho)
    net_shock_bps = max(0.0, exogenous_shock_bps - edge_friction_bps)
    est_induced_vol_per_shock_usd = eff_depth_per_pool * direct_edges_per_shock * (net_shock_bps / 10_000.0) * feedback_multiplier
    est_burn_per_shock_usd = est_induced_vol_per_shock_usd * (burn_fee_bps / 10_000.0)
    return {
        "nodes": nodes,
        "hubs": hubs,
        "edges": edges,
        "hub_mesh_extra_edges": hub_edges,
        "est_hub_pool_rent_sol": round(hub_edges * 0.005, 4),
        "direct_edges_per_exogenous_shock": direct_edges_per_shock,
        "triangular_paths_per_exogenous_shock": triangular_paths_per_shock,
        "clmm_depth_multiplier_kappa": round(kappa_clmm, 4),
        "capital_per_pool_usd": round(capital_per_pool, 4),
        "effective_depth_per_pool_usd": round(eff_depth_per_pool, 2),
        "sovereign_share": sovereign_share,
        "sovereign_depth_efficiency": round(sovereign_eff_factor, 4),
        "grandfathered_orca_config": grandfathered_orca_config,
        "edge_friction_bps": edge_friction_bps,
        "two_hop_hub_bps": two_hop_hub_bps,
        "triangular_friction_bps": tri_friction_bps,
        "orca_protocol_cut_bps": round(orca_cut_bps, 4),
        "protocol_fee_retention_pct": round(retention_pct, 2),
        "inside_kash_outer_band": inside_kash_band,
        "below_tax_choke": below_choke,
        "burn_ratchet_feedback_rho": round(rho, 4),
        "geometric_feedback_multiplier": round(feedback_multiplier, 4),
        "kash_coupled_oscillator_sibling_edges": max(1, kash_outcomes - 1),
        "est_induced_volume_per_shock_usd": round(est_induced_vol_per_shock_usd, 4),
        "est_burn_per_shock_usd": round(est_burn_per_shock_usd, 6),
    }
