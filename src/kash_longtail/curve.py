"""Bit-exact 0-wei integer Python mirror of the Kash Pythagorean L2 AMM curve.

Matches on-chain Kash mainnet program Jr8Bd8efPfNYHW65vZrVzeLbYkzy1oo3QB3i8cYdDcy,
crates/kash-math, and formal/math-vectors.json with arbitrary-precision integers.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
import math
from typing import List, Optional, Sequence, Tuple

WAD = 10**18
BPS = 10_000
USDC_TO_WAD = 10**12
MAX_OUTCOMES = 100
MIN_SEED_USDC = 20_000_000
U64_MAX = (1 << 64) - 1
U128_MAX = (1 << 128) - 1
U256_MAX = (1 << 256) - 1
SUPPLY_CAP_WAD = (1 << 127) - 1
DEFAULT_PROTOCOL_FEE_BPS = 100
MAX_PROTOCOL_FEE_BPS = 500
DEFAULT_SELL_FEE_BPS = 50


def mul_div(left: int, right: int, divisor: int) -> int:
    if left < 0 or right < 0 or divisor <= 0:
        raise ValueError("InvalidDomain/ZeroDivisor in mul_div")
    q = (left * right) // divisor
    if q > U256_MAX:
        raise OverflowError("U256 overflow in mul_div")
    return q


def mul_div_ceil(left: int, right: int, divisor: int) -> int:
    if left < 0 or right < 0 or divisor <= 0:
        raise ValueError("InvalidDomain/ZeroDivisor in mul_div_ceil")
    q = (left * right + divisor - 1) // divisor
    if q > U256_MAX:
        raise OverflowError("U256 overflow in mul_div_ceil")
    return q


def isqrt(value: int) -> int:
    if value < 0 or value > U256_MAX:
        raise ValueError("InvalidDomain in isqrt")
    return math.isqrt(value)


def isqrt_wide(value: int) -> int:
    """Unbounded non-negative integer floor sqrt for U512 radicands (e.g. A * n)."""
    if value < 0:
        raise ValueError("InvalidDomain in isqrt_wide")
    return math.isqrt(value)


def isqrt_ceil_wide(value: int) -> int:
    """Unbounded non-negative integer ceiling sqrt for U512 radicands."""
    if value < 0:
        raise ValueError("InvalidDomain in isqrt_ceil_wide")
    if value == 0:
        return 0
    r = math.isqrt(value)
    return r if r * r == value else r + 1


def weight(n: int, outcome: int) -> int:
    if n < 2 or n > MAX_OUTCOMES or outcome < 0 or outcome >= n:
        raise ValueError("InvalidDomain in weight")
    base = WAD // n
    return base if outcome < n - 1 else WAD - base * (n - 1)


def term(coeff: int, supply: int) -> int:
    if coeff <= 0 or coeff > WAD or supply < 0 or supply > SUPPLY_CAP_WAD:
        raise ValueError("InvalidDomain in term")
    return mul_div(coeff, supply * supply, WAD)


def aggregate(supplies: Sequence[int]) -> int:
    n = len(supplies)
    weight(n, 0)
    total = 0
    for i, s in enumerate(supplies):
        total += term(weight(n, i), s)
    if total > U256_MAX:
        raise OverflowError("aggregate overflow")
    return total


def replace_term(total: int, coeff: int, before: int, after: int) -> int:
    old = term(coeff, before)
    if old > total:
        raise ValueError("aggregate below old term")
    res = total - old + term(coeff, after)
    if res > U256_MAX:
        raise OverflowError("aggregate overflow")
    return res


def liquidity_coeff(reserve: int, total: int) -> int:
    norm = isqrt(total)
    if norm == 0:
        raise ValueError("ZeroDivisor norm")
    return mul_div(reserve, WAD, norm)


def marginal_price(reserve: int, total: int, coeff: int, supply: int) -> int:
    if total <= 0:
        raise ValueError("ZeroDivisor aggregate")
    return mul_div(reserve, coeff * supply, total)


def marginal_prices_all(supplies: Sequence[int], reserve: int, total: int) -> List[int]:
    n = len(supplies)
    return [marginal_price(reserve, total, weight(n, i), s) for i, s in enumerate(supplies)]


def capital_shares(supplies: Sequence[int]) -> List[int]:
    n = len(supplies)
    total = aggregate(supplies)
    if total == 0:
        raise ValueError("ZeroDivisor aggregate")
    parts = [mul_div(weight(n, i), s * s, total) for i, s in enumerate(supplies)]
    largest = 0
    for i, p in enumerate(parts):
        if p > parts[largest]:
            largest = i
    s_sum = sum(parts)
    if s_sum > WAD:
        raise ValueError("capital share dust underflow")
    parts[largest] += WAD - s_sum
    return parts


def ui_probabilities(prices: Sequence[int]) -> List[int]:
    """L1 normalized marginal prices matching Kash UI probabilities."""
    s = sum(prices)
    if s == 0:
        return [0] * len(prices)
    return [(p * WAD) // s for p in prices]


def winning_payout_per_token_wad(reserve: int, supply: int) -> int:
    if supply <= 0:
        raise ValueError("ZeroDivisor supply")
    return mul_div(reserve, WAD, supply)


def multi_winner_winning_supply(supplies: Sequence[int], winning_mask: int) -> int:
    total = 0
    for i, s in enumerate(supplies):
        if (winning_mask >> i) & 1:
            total += s
    return total


def protocol_fee(amount_usdc: int, fee_bps: int = DEFAULT_PROTOCOL_FEE_BPS) -> int:
    if amount_usdc < 0 or amount_usdc > U64_MAX or fee_bps < 0 or fee_bps > MAX_PROTOCOL_FEE_BPS:
        raise ValueError("InvalidDomain in protocol_fee")
    return mul_div(amount_usdc, fee_bps, BPS)


def to_usdc(wad: int) -> int:
    if wad < 0:
        raise ValueError("InvalidDomain in to_usdc")
    out = wad // USDC_TO_WAD
    if out > U64_MAX:
        raise OverflowError("u64 overflow in to_usdc")
    return out


def buy_quote(total: int, reserve: int, coeff: int, supply: int, input_wad: int) -> Tuple[int, int, int]:
    if input_wad <= 0 or total <= 0 or reserve <= 0:
        raise ValueError("ZeroAmount/ZeroDivisor in buy_quote")
    enlarged = reserve + input_wad
    if enlarged > SUPPLY_CAP_WAD:
        raise OverflowError("reserve cap")
    first = mul_div(total, enlarged, reserve)
    quoted = mul_div(first, enlarged, reserve)
    disc = supply * supply + mul_div(quoted - total, WAD, coeff)
    tokens = isqrt(disc) - supply
    if supply + tokens > SUPPLY_CAP_WAD:
        raise OverflowError("supply cap")
    return quoted, disc, tokens


def sell_quote(
    total: int,
    reserve: int,
    coeff: int,
    supply: int,
    tokens_wad: int,
    sell_fee_bps: int = DEFAULT_SELL_FEE_BPS,
) -> Tuple[int, int, int]:
    if tokens_wad <= 0 or tokens_wad > supply:
        raise ValueError("ZeroAmount/ExceedsSupply in sell_quote")
    removed = mul_div(coeff, tokens_wad * (2 * supply - tokens_wad), WAD)
    if removed > total:
        raise ValueError("quote aggregate underflow")
    quoted = total - removed
    if quoted == 0:
        raise ValueError("PostBurnAZero")
    norm = isqrt(total)
    released = mul_div(reserve, norm - isqrt(quoted), norm)
    net = released - mul_div(released, sell_fee_bps, BPS)
    return quoted, released, net


def net_input_for_exact_tokens_wad(
    total: int,
    reserve: int,
    coeff: int,
    supply: int,
    tokens_wad: int,
) -> int:
    """Exact net curve input (WAD) needed to mint at least tokens_wad on one leg."""
    if tokens_wad <= 0:
        return 0
    a_after = replace_term(total, coeff, supply, supply + tokens_wad)
    norm_before = isqrt(total)
    norm_after = isqrt_ceil_wide(a_after)
    if norm_after <= norm_before:
        return 1
    return mul_div_ceil(reserve, norm_after - norm_before, norm_before)


@dataclass(frozen=True)
class Snapshot:
    reserve: int
    aggregate: int
    supplies: Tuple[int, ...]


@dataclass(frozen=True)
class CurveMarket:
    supplies: Tuple[int, ...]
    reserve: int
    aggregate: int
    genesis_leg_wad: int
    genesis_unharvested: int
    balance_usdc: int
    fees_usdc: int
    volume_wad: int
    fee_bps: int
    sell_fee_bps: int
    status: str  # 'active', 'resolved', 'cancelled'
    snapshot: Optional[Snapshot]
    winning_mask: int
    winning_supply: int

    @property
    def n(self) -> int:
        return len(self.supplies)

    def lam(self) -> int:
        return liquidity_coeff(self.reserve, self.aggregate)

    def prices(self) -> List[int]:
        return marginal_prices_all(self.supplies, self.reserve, self.aggregate)

    def shares(self) -> List[int]:
        return capital_shares(self.supplies)

    def ui_probs(self) -> List[int]:
        return ui_probabilities(self.prices())


def genesis(
    n: int,
    raw_seed_usdc: int,
    fee_bps: int = DEFAULT_PROTOCOL_FEE_BPS,
    sell_fee_bps: int = DEFAULT_SELL_FEE_BPS,
) -> CurveMarket:
    weight(n, 0)
    if raw_seed_usdc < MIN_SEED_USDC:
        raise ValueError("SeedBelowMinimum")
    reserve = raw_seed_usdc * USDC_TO_WAD
    supplies = tuple(reserve for _ in range(n))
    return CurveMarket(
        supplies=supplies,
        reserve=reserve,
        aggregate=aggregate(supplies),
        genesis_leg_wad=reserve,
        genesis_unharvested=(1 << n) - 1,
        balance_usdc=raw_seed_usdc,
        fees_usdc=0,
        volume_wad=0,
        fee_bps=fee_bps,
        sell_fee_bps=sell_fee_bps,
        status="active",
        snapshot=None,
        winning_mask=0,
        winning_supply=0,
    )


def buy(market: CurveMarket, outcome: int, gross_usdc: int) -> Tuple[CurveMarket, int]:
    if market.status != "active":
        raise ValueError("Market not active")
    coeff = weight(market.n, outcome)
    fee = protocol_fee(gross_usdc, market.fee_bps)
    incoming = (gross_usdc - fee) * USDC_TO_WAD
    _, _, tokens = buy_quote(
        market.aggregate, market.reserve, coeff, market.supplies[outcome], incoming
    )
    supplies = list(market.supplies)
    s_before = supplies[outcome]
    s_after = s_before + tokens
    supplies[outcome] = s_after
    total = replace_term(market.aggregate, coeff, s_before, s_after)
    nxt = replace(
        market,
        supplies=tuple(supplies),
        aggregate=total,
        reserve=market.reserve + incoming,
        balance_usdc=market.balance_usdc + gross_usdc,
        fees_usdc=market.fees_usdc + fee,
        volume_wad=market.volume_wad + gross_usdc * USDC_TO_WAD,
    )
    return nxt, tokens


def sell(market: CurveMarket, outcome: int, tokens_wad: int) -> Tuple[CurveMarket, int]:
    if market.status != "active":
        raise ValueError("Market not active")
    coeff = weight(market.n, outcome)
    if tokens_wad > market.supplies[outcome] - market.genesis_leg_wad:
        raise ValueError("ExceedsSupply (genesis protected)")
    _, _, net_wad = sell_quote(
        market.aggregate,
        market.reserve,
        coeff,
        market.supplies[outcome],
        tokens_wad,
        market.sell_fee_bps,
    )
    gross = to_usdc(net_wad)
    fee = protocol_fee(gross, market.fee_bps)
    net = gross - fee
    if gross > market.balance_usdc - market.fees_usdc:
        raise ValueError("InsufficientCollateral")
    supplies = list(market.supplies)
    s_before = supplies[outcome]
    s_after = s_before - tokens_wad
    supplies[outcome] = s_after
    total = replace_term(market.aggregate, coeff, s_before, s_after)
    nxt = replace(
        market,
        supplies=tuple(supplies),
        aggregate=total,
        reserve=market.reserve - gross * USDC_TO_WAD,
        balance_usdc=market.balance_usdc - net,
        fees_usdc=market.fees_usdc + fee,
        volume_wad=market.volume_wad + net * USDC_TO_WAD,
    )
    return nxt, net


def buy_input_for_target_tokens(
    market: CurveMarket,
    outcome: int,
    target_tokens_wad: int,
) -> int:
    """Exact minimum gross USDC required so buy(market, outcome, gross) mints >= target_tokens_wad."""
    if target_tokens_wad <= 0:
        return 0
    coeff = weight(market.n, outcome)
    s0 = market.supplies[outcome]
    est_net_wad = net_input_for_exact_tokens_wad(market.aggregate, market.reserve, coeff, s0, target_tokens_wad)
    est_usdc = max(1, (est_net_wad // USDC_TO_WAD) * BPS // max(1, BPS - market.fee_bps))
    lo = 0
    hi = max(10, est_usdc * 2 + 10)
    while True:
        try:
            _, q = buy(market, outcome, hi)
            if q >= target_tokens_wad:
                break
        except ValueError:
            pass
        hi *= 2
    while lo + 1 < hi:
        mid = (lo + hi) // 2
        try:
            _, q = buy(market, outcome, mid)
            if q >= target_tokens_wad:
                hi = mid
            else:
                lo = mid
        except ValueError:
            lo = mid
    return hi


def cancel(market: CurveMarket) -> CurveMarket:
    if market.status != "active":
        raise ValueError("Market not active")
    return replace(
        market,
        status="cancelled",
        snapshot=Snapshot(
            reserve=market.reserve,
            aggregate=market.aggregate,
            supplies=market.supplies,
        ),
    )


def resolve_mask(market: CurveMarket, mask: int) -> CurveMarket:
    if market.status != "active":
        raise ValueError("Market not active")
    if mask <= 0 or mask >= (1 << market.n):
        raise ValueError("Invalid winning_mask")
    sum_w = multi_winner_winning_supply(market.supplies, mask)
    if sum_w == 0:
        raise ValueError("ZeroWinningSupply")
    return replace(
        market,
        status="resolved",
        winning_mask=mask,
        winning_supply=sum_w,
    )


def resolve_single(market: CurveMarket, outcome: int) -> CurveMarket:
    return resolve_mask(market, 1 << outcome)


def snapshot_refund_wad(snapshot: Snapshot, outcome: int, tokens_wad: int) -> int:
    coeff = weight(len(snapshot.supplies), outcome)
    price = marginal_price(snapshot.reserve, snapshot.aggregate, coeff, snapshot.supplies[outcome])
    return mul_div(tokens_wad, price, WAD)


def claim(
    market: CurveMarket,
    outcome: int,
    tokens_wad: int,
    genesis_leg: bool = False,
) -> Tuple[CurveMarket, int]:
    """Claim resolved (supports multi-winner mask) or cancelled payout in atomic USDC (6dp)."""
    weight(market.n, outcome)
    mask = market.genesis_unharvested
    bit = 1 << outcome
    if genesis_leg:
        if (mask & bit) == 0 or tokens_wad != market.genesis_leg_wad:
            raise ValueError("Invalid genesis claim")
        mask &= ~bit
    else:
        gen = market.genesis_leg_wad if (mask & bit) else 0
        if tokens_wad > market.supplies[outcome] - gen:
            raise ValueError("ExceedsSupply")

    available = market.balance_usdc - market.fees_usdc
    winning_after = market.winning_supply
    if market.status == "cancelled":
        if market.snapshot is None:
            raise ValueError("Missing cancellation snapshot")
        payout_usdc = to_usdc(snapshot_refund_wad(market.snapshot, outcome, tokens_wad))
        if payout_usdc > available:
            raise ValueError("InsufficientCollateral")
        reserve_after = max(0, market.reserve - payout_usdc * USDC_TO_WAD)
    elif market.status == "resolved":
        if (market.winning_mask >> outcome) & 1:
            if tokens_wad == market.winning_supply:
                payout_usdc = available
                reserve_after = 0
            else:
                payout_usdc = to_usdc(mul_div(market.reserve, tokens_wad, market.winning_supply))
                if payout_usdc > available:
                    raise ValueError("InsufficientCollateral")
                reserve_after = market.reserve - payout_usdc * USDC_TO_WAD
            winning_after -= tokens_wad
        else:
            payout_usdc = 0
            reserve_after = market.reserve
    else:
        raise ValueError("Market not settled")

    supplies = list(market.supplies)
    supplies[outcome] -= tokens_wad
    nxt = replace(
        market,
        supplies=tuple(supplies),
        reserve=reserve_after,
        balance_usdc=market.balance_usdc - payout_usdc,
        winning_supply=winning_after,
        genesis_unharvested=mask,
    )
    return nxt, payout_usdc
