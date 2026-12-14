"""Zero-dependency strictly read-only Solana mainnet scanner for Kash markets.

Hard-pinned exclusively to live Kash mainnet program Jr8Bd8efPfNYHW65vZrVzeLbYkzy1oo3QB3i8cYdDcy.
Never reads keys, never signs, and never broadcasts transactions.
"""

from __future__ import annotations

import base64
from dataclasses import dataclass
import hashlib
import json
import os
import struct
import threading
import time
from typing import Dict, List, Optional, Sequence, Tuple
import urllib.error
import urllib.request

from .curve import (
    BPS,
    WAD,
    CurveMarket,
    Snapshot,
    capital_shares,
    liquidity_coeff,
    marginal_prices_all,
    to_usdc,
    ui_probabilities,
)
from .engines import kset_floor_wad
from .txv1 import b58decode, b58encode

KASH_MAINNET_PROGRAM_ID = "Jr8Bd8efPfNYHW65vZrVzeLbYkzy1oo3QB3i8cYdDcy"
KASH_MAINNET_CONFIG = "BafXkWXNvhbW1fbtAgXfYVL1JUQG8QaxEoEq9aEV9x6Y"
KASH_MAINNET_COUNTER = "AHPXrKoKTULRJZoCHnRf1ApUXDddT1bmMnRKn4bH4AuN"
HOLOSOL_BASE_URL = "https://holosol.xyz"
HOLOSOL_RPC_URL = "https://rpc.holosol.xyz"
HOLOSOL_TRIAL_KEY_URL = "https://holosol.xyz/api/trial-key"
HOLOSOL_EVM_RPC_TEMPLATE = "https://holosol.xyz/evm/{chain}"
AICHAT_API_BASE = "https://aichat.fyi/v1"
DEFAULT_RPC_URL = HOLOSOL_RPC_URL

MARKET_DISC = bytes([219, 190, 213, 55, 0, 227, 198, 154])
COUNTER_DISC = bytes([7, 196, 205, 231, 23, 219, 20, 78])
CONFIG_DISC = bytes([155, 12, 170, 224, 30, 250, 204, 130])

# Ed25519 curve prime p = 2^255 - 19 and d for pure-Python PDA off-curve check
_ED_P = (1 << 255) - 19
_ED_D = (-121665 * pow(121666, _ED_P - 2, _ED_P)) % _ED_P


def _is_on_ed25519_curve(point32: bytes) -> bool:
    if len(point32) != 32:
        return False
    y = int.from_bytes(point32, "little") & ((1 << 255) - 1)
    if y >= _ED_P:
        return False
    y2 = (y * y) % _ED_P
    u = (y2 - 1) % _ED_P
    v = (_ED_D * y2 + 1) % _ED_P
    if v == 0:
        return False
    x2 = (u * pow(v, _ED_P - 2, _ED_P)) % _ED_P
    if x2 == 0:
        return True
    # Euler criterion: x2 is a quadratic residue mod p iff x2^((p-1)/2) == 1 mod p
    return pow(x2, (_ED_P - 1) // 2, _ED_P) == 1


def find_program_address(seeds: Sequence[bytes], program_id: str = KASH_MAINNET_PROGRAM_ID) -> Tuple[str, int]:
    prog_bytes = b58decode(program_id)
    for bump in range(255, -1, -1):
        h = hashlib.sha256()
        for s in seeds:
            h.update(s)
        h.update(bytes([bump]))
        h.update(prog_bytes)
        h.update(b"ProgramDerivedAddress")
        digest = h.digest()
        if not _is_on_ed25519_curve(digest):
            return b58encode(digest), bump
    raise RuntimeError("Unable to find valid PDA bump")


def derive_market_pda(market_id: int, program_id: str = KASH_MAINNET_PROGRAM_ID) -> str:
    pda, _ = find_program_address([b"market", struct.pack("<Q", market_id)], program_id)
    return pda


@dataclass(frozen=True)
class DecodedKashMarket:
    address: str
    market_id: int
    raw_state: int
    status: str
    halted: bool
    num_outcomes: int
    max_winning_outcomes: int
    template_id: int
    sell_fee_bps: int
    protocol_fee_bps: int
    cancel_grace_seconds: int
    creator: str
    collateral_account: str
    created_at: int
    freeze_time: int
    resolve_time: int
    fees_owed_usdc: int
    reserve_wad: int
    aggregate: int
    winning_mask: int
    sum_winning_supply: int
    cancel_reserve_wad: int
    cancel_aggregate: int
    genesis_leg_wad: int
    genesis_unharvested: int
    cumulative_volume_wad: int
    supply_wad: Tuple[int, ...]
    cancel_supply_wad: Tuple[int, ...]
    lambda_wad: int
    prices_wad: Tuple[int, ...]
    probabilities_wad: Tuple[int, ...]
    capital_shares_wad: Tuple[int, ...]
    unit_kset_floor_wad: int
    skew_ratio_bps: int
    max_ui_vs_l2_gap_bps: int

    def to_curve_market(self) -> CurveMarket:
        st = "resolved" if self.raw_state == 2 else ("cancelled" if self.raw_state == 3 else "active")
        snap = (
            Snapshot(self.cancel_reserve_wad, self.cancel_aggregate, self.cancel_supply_wad)
            if st == "cancelled"
            else None
        )
        return CurveMarket(
            supplies=self.supply_wad,
            reserve=self.reserve_wad,
            aggregate=self.aggregate,
            genesis_leg_wad=self.genesis_leg_wad,
            genesis_unharvested=self.genesis_unharvested,
            balance_usdc=to_usdc(self.reserve_wad) + self.fees_owed_usdc,
            fees_usdc=self.fees_owed_usdc,
            volume_wad=self.cumulative_volume_wad,
            fee_bps=self.protocol_fee_bps,
            sell_fee_bps=self.sell_fee_bps,
            status=st,
            snapshot=snap,
            winning_mask=self.winning_mask,
            winning_supply=self.sum_winning_supply,
        )


def decode_kash_market(address: str, data: bytes, now_unix: Optional[int] = None) -> DecodedKashMarket:
    if len(data) < 3712 or data[:8] != MARKET_DISC:
        raise ValueError(f"Invalid Kash Market account data (len={len(data)})")
    now = now_unix if now_unix is not None else int(time.time())
    _, _, raw_state, halted, num_outcomes, max_win, _, _ = struct.unpack_from("<8B", data, 8)
    template_id, sell_fee_bps, protocol_fee_bps, _ = struct.unpack_from("<4H", data, 16)
    _, cancel_grace_seconds = struct.unpack_from("<2I", data, 24)
    (market_id,) = struct.unpack_from("<Q", data, 32)
    creator = b58encode(data[40:72])
    collateral_account = b58encode(data[104:136])
    created_at, freeze_time, resolve_time, _, _ = struct.unpack_from("<5q", data, 136)
    (fees_owed_usdc,) = struct.unpack_from("<Q", data, 176)

    u128 = lambda o: int.from_bytes(data[o : o + 16], "little")
    u256 = lambda o: int.from_bytes(data[o : o + 32], "little")

    reserve_wad = u128(184)
    agg = u256(200)
    winning_mask = u128(232)
    sum_winning_supply = u256(248)
    cancel_reserve_wad = u128(280)
    cancel_agg = u256(296)
    genesis_leg_wad = u128(328)
    genesis_unharvested = u128(344)
    cumulative_volume_wad = u128(360)

    supplies = tuple(u128(512 + 16 * i) for i in range(num_outcomes))
    cancel_supplies = tuple(u128(2112 + 16 * i) for i in range(num_outcomes))

    if raw_state == 1:
        status = "frozen" if now >= freeze_time else "active"
    elif raw_state == 2:
        status = "resolved"
    else:
        status = "cancelled"

    eff_res = cancel_reserve_wad if status == "cancelled" and cancel_reserve_wad > 0 else reserve_wad
    eff_agg = cancel_agg if status == "cancelled" and cancel_agg > 0 else agg
    eff_sup = cancel_supplies if status == "cancelled" and any(s > 0 for s in cancel_supplies) else supplies

    lam = liquidity_coeff(eff_res, eff_agg) if eff_agg > 0 else 0
    prices = tuple(marginal_prices_all(eff_sup, eff_res, eff_agg)) if eff_agg > 0 else tuple(0 for _ in eff_sup)
    probs = tuple(ui_probabilities(prices))
    shares = tuple(capital_shares(eff_sup)) if eff_agg > 0 else tuple(0 for _ in eff_sup)
    floor_wad = kset_floor_wad(eff_res, eff_agg, num_outcomes, WAD) if eff_agg > 0 else 0

    min_s = min(eff_sup) if eff_sup else 0
    max_s = max(eff_sup) if eff_sup else 0
    skew_bps = (max_s * BPS) // min_s if min_s > 0 else 0
    max_gap_bps = 0
    for p_ui, pi in zip(probs, shares):
        gap = abs(p_ui - pi) * BPS // WAD
        if gap > max_gap_bps:
            max_gap_bps = gap

    return DecodedKashMarket(
        address=address,
        market_id=market_id,
        raw_state=raw_state,
        status=status,
        halted=halted != 0,
        num_outcomes=num_outcomes,
        max_winning_outcomes=max_win,
        template_id=template_id,
        sell_fee_bps=sell_fee_bps,
        protocol_fee_bps=protocol_fee_bps,
        cancel_grace_seconds=cancel_grace_seconds,
        creator=creator,
        collateral_account=collateral_account,
        created_at=created_at,
        freeze_time=freeze_time,
        resolve_time=resolve_time,
        fees_owed_usdc=fees_owed_usdc,
        reserve_wad=reserve_wad,
        aggregate=agg,
        winning_mask=winning_mask,
        sum_winning_supply=sum_winning_supply,
        cancel_reserve_wad=cancel_reserve_wad,
        cancel_aggregate=cancel_agg,
        genesis_leg_wad=genesis_leg_wad,
        genesis_unharvested=genesis_unharvested,
        cumulative_volume_wad=cumulative_volume_wad,
        supply_wad=supplies,
        cancel_supply_wad=cancel_supplies,
        lambda_wad=lam,
        prices_wad=prices,
        probabilities_wad=probs,
        capital_shares_wad=shares,
        unit_kset_floor_wad=floor_wad,
        skew_ratio_bps=skew_bps,
        max_ui_vs_l2_gap_bps=max_gap_bps,
    )


FALLBACK_RPC_URLS = (
    "https://api.mainnet-beta.solana.com",
    "https://solana-rpc.publicnode.com",
)

_TRIAL_LOCK = threading.Lock()
_CACHED_TRIAL_SESSION_URL: Optional[str] = None
_CACHED_TRIAL_TS: float = 0.0
_TRIAL_CACHE_TTL_S: float = 1800.0
_STICKY_FALLBACK_UNTIL: float = 0.0
_STICKY_FALLBACK_TTL_S: float = 900.0


def _reset_trial_cache() -> None:
    global _CACHED_TRIAL_SESSION_URL, _CACHED_TRIAL_TS, _STICKY_FALLBACK_UNTIL
    with _TRIAL_LOCK:
        _CACHED_TRIAL_SESSION_URL = None
        _CACHED_TRIAL_TS = 0.0
        _STICKY_FALLBACK_UNTIL = 0.0


def is_sticky_public_fallback_active() -> bool:
    with _TRIAL_LOCK:
        return time.monotonic() < _STICKY_FALLBACK_UNTIL


def _trip_sticky_fallback() -> None:
    global _CACHED_TRIAL_SESSION_URL, _CACHED_TRIAL_TS, _STICKY_FALLBACK_UNTIL
    with _TRIAL_LOCK:
        _CACHED_TRIAL_SESSION_URL = None
        _CACHED_TRIAL_TS = 0.0
        _STICKY_FALLBACK_UNTIL = time.monotonic() + _STICKY_FALLBACK_TTL_S


def _get_cached_trial_session_url() -> Optional[str]:
    now = time.monotonic()
    with _TRIAL_LOCK:
        if _CACHED_TRIAL_SESSION_URL and (now - _CACHED_TRIAL_TS) < _TRIAL_CACHE_TTL_S:
            return _CACHED_TRIAL_SESSION_URL
    return None


def get_holosol_api_key(explicit: Optional[str] = None) -> Optional[str]:
    raw = explicit if explicit is not None else os.environ.get("HOLOSOL_API_KEY")
    if not raw:
        return None
    s = str(raw).strip()
    if s.lower().startswith("bearer "):
        s = s[7:].strip()
    return s or None


def get_holosol_evm_rpc_url(chain: str = "base", api_key: Optional[str] = None) -> str:
    slug = (chain or "base").strip().lower()
    key = get_holosol_api_key(api_key)
    if key:
        return f"{HOLOSOL_BASE_URL}/s/{key}/evm/{slug}"
    return f"{HOLOSOL_BASE_URL}/evm/{slug}"


def claim_holosol_trial_key(
    trial_url: str = HOLOSOL_TRIAL_KEY_URL,
    timeout: float = 8.0,
    force_refresh: bool = False,
) -> Optional[str]:
    """Claim a 1-call free Holosol starter session URL via POST /api/trial-key (in-process cached)."""
    global _CACHED_TRIAL_SESSION_URL, _CACHED_TRIAL_TS
    now = time.monotonic()
    with _TRIAL_LOCK:
        if not force_refresh and _CACHED_TRIAL_SESSION_URL and (now - _CACHED_TRIAL_TS) < _TRIAL_CACHE_TTL_S:
            return _CACHED_TRIAL_SESSION_URL
    req = urllib.request.Request(
        trial_url,
        data=b"{}",
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "kash-longtail-py/0.1.5",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if resp.status != 200:
                return None
            payload = json.loads(resp.read().decode("utf-8"))
    except Exception:
        return None
    if not isinstance(payload, dict):
        return None
    session_url = str(payload.get("sessionUrl") or "").strip()
    trial_key = str(payload.get("trialKey") or "").strip()
    if not session_url and trial_key:
        session_url = f"{HOLOSOL_BASE_URL}/s/{trial_key}"
    if not session_url:
        return None
    with _TRIAL_LOCK:
        _CACHED_TRIAL_SESSION_URL = session_url
        _CACHED_TRIAL_TS = time.monotonic()
    return session_url


def resolve_solana_rpc_url(
    rpc_url: Optional[str] = None,
    api_key: Optional[str] = None,
) -> str:
    """Resolve effective Solana RPC URL: explicit non-default > SOLANA_RPC_URL > HOLOSOL_API_KEY > https://rpc.holosol.xyz."""
    norm = (rpc_url or "").strip().rstrip("/")
    is_default = (not norm) or norm in (HOLOSOL_RPC_URL, f"{HOLOSOL_BASE_URL}/rpc")
    if not is_default:
        return str(rpc_url).strip()
    env_rpc = (os.environ.get("SOLANA_RPC_URL") or "").strip()
    if env_rpc:
        return env_rpc
    key = get_holosol_api_key(api_key)
    if key:
        return f"{HOLOSOL_BASE_URL}/s/{key}"
    return HOLOSOL_RPC_URL


def _rpc_post_single(rpc_url: str, method: str, params: list, retries: int = 3) -> object:
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode("utf-8")
    last_err: Optional[Exception] = None
    for attempt in range(retries):
        try:
            headers = {
                "Content-Type": "application/json",
                "User-Agent": "kash-longtail-py/0.1.5",
            }
            req = urllib.request.Request(
                rpc_url,
                data=body,
                headers=headers,
            )
            with urllib.request.urlopen(req, timeout=20) as resp:
                parsed = json.loads(resp.read().decode("utf-8"))
            if "error" in parsed:
                raise RuntimeError(f"RPC error: {parsed['error']}")
            return parsed["result"]
        except urllib.error.HTTPError as exc:
            last_err = exc
            if exc.code in (402, 403):
                raise
            time.sleep(0.4 * (attempt + 1))
        except Exception as exc:
            last_err = exc
            time.sleep(0.4 * (attempt + 1))
    raise RuntimeError(f"RPC {method} failed against {rpc_url}: {last_err}")


def _rpc_post(
    rpc_url: str,
    method: str,
    params: list,
    retries: int = 3,
    *,
    trial_url: str = HOLOSOL_TRIAL_KEY_URL,
) -> object:
    effective = resolve_solana_rpc_url(rpc_url)
    is_holosol_default = effective.rstrip("/") in (HOLOSOL_RPC_URL, f"{HOLOSOL_BASE_URL}/rpc")

    def _call_fallbacks() -> object:
        last_err: Optional[Exception] = None
        for fb_url in FALLBACK_RPC_URLS:
            try:
                return _rpc_post_single(fb_url, method, params, retries=retries)
            except Exception as exc:
                last_err = exc
        raise RuntimeError(f"RPC {method} failed against {effective}: {last_err}")

    if is_holosol_default:
        if is_sticky_public_fallback_active():
            return _call_fallbacks()
        cached_trial = _get_cached_trial_session_url()
        if cached_trial:
            try:
                return _rpc_post_single(cached_trial, method, params, retries=1)
            except Exception:
                _trip_sticky_fallback()
                return _call_fallbacks()

    try:
        return _rpc_post_single(effective, method, params, retries=1 if is_holosol_default else retries)
    except urllib.error.HTTPError as exc:
        if exc.code != 402 or not is_holosol_default:
            if not is_holosol_default:
                raise RuntimeError(f"RPC {method} failed against {effective}: {exc}") from exc
        else:
            trial_session = claim_holosol_trial_key(trial_url=trial_url, timeout=8.0)
            if trial_session:
                try:
                    return _rpc_post_single(trial_session, method, params, retries=1)
                except Exception:
                    pass
            _trip_sticky_fallback()
    except Exception:
        if not is_holosol_default:
            raise
        _trip_sticky_fallback()
    return _call_fallbacks()


def fetch_market_mainnet(market_ref: str | int, rpc_url: str = DEFAULT_RPC_URL) -> DecodedKashMarket:
    if isinstance(market_ref, int) or str(market_ref).strip().isdigit():
        addr = derive_market_pda(int(str(market_ref).strip()))
    else:
        addr = str(market_ref).strip()
    res = _rpc_post(rpc_url, "getAccountInfo", [addr, {"commitment": "confirmed", "encoding": "base64"}])
    val = res["value"] if isinstance(res, dict) else None
    if not val:
        raise ValueError(f"Kash Market account not found at {addr}")
    raw = base64.b64decode(val["data"][0])
    return decode_kash_market(addr, raw)


def scan_markets_mainnet(limit: int = 20, rpc_url: str = DEFAULT_RPC_URL) -> Dict[str, object]:
    slot = int(_rpc_post(rpc_url, "getSlot", [{"commitment": "confirmed"}]))
    head = _rpc_post(
        rpc_url,
        "getMultipleAccounts",
        [[KASH_MAINNET_CONFIG, KASH_MAINNET_COUNTER], {"commitment": "confirmed", "encoding": "base64"}],
    )
    vals = head["value"]
    cfg_raw = base64.b64decode(vals[0]["data"][0])
    cnt_raw = base64.b64decode(vals[1]["data"][0])
    if cfg_raw[:8] != CONFIG_DISC or cnt_raw[:8] != COUNTER_DISC:
        raise RuntimeError("Unexpected Kash Config or MarketCounter discriminator")
    (default_fee_bps,) = struct.unpack_from("<H", cfg_raw, 168)
    (template_count,) = struct.unpack_from("<H", cfg_raw, 170)
    paused = cfg_raw[172] != 0
    (next_market_id,) = struct.unpack_from("<Q", cnt_raw, 8)

    count = max(1, min(200, limit))
    start_id = max(1, next_market_id - count)
    ids = list(range(next_market_id - 1, start_id - 1, -1))
    pdas = [derive_market_pda(i) for i in ids]

    markets: List[DecodedKashMarket] = []
    batch = 10 if "publicnode" in rpc_url.lower() else 50
    for idx in range(0, len(pdas), batch):
        chunk = pdas[idx : idx + batch]
        res = _rpc_post(
            rpc_url,
            "getMultipleAccounts",
            [chunk, {"commitment": "confirmed", "encoding": "base64"}],
        )
        for pda, info in zip(chunk, res["value"]):
            if not info or info.get("owner") != KASH_MAINNET_PROGRAM_ID:
                continue
            raw = base64.b64decode(info["data"][0])
            if len(raw) >= 3712 and raw[:8] == MARKET_DISC:
                markets.append(decode_kash_market(pda, raw))

    return {
        "rpc_url": rpc_url,
        "slot": slot,
        "next_market_id": next_market_id,
        "default_protocol_fee_bps": default_fee_bps,
        "template_count": template_count,
        "paused": paused,
        "markets": markets,
    }


def fetch_creator_markets_mainnet(creator_pubkey: str, rpc_url: str = DEFAULT_RPC_URL) -> List[DecodedKashMarket]:
    res = _rpc_post(
        rpc_url,
        "getProgramAccounts",
        [
            KASH_MAINNET_PROGRAM_ID,
            {
                "commitment": "confirmed",
                "encoding": "base64",
                "filters": [
                    {"dataSize": 3712},
                    {"memcmp": {"offset": 40, "bytes": creator_pubkey}},
                ],
            },
        ],
    )
    markets: List[DecodedKashMarket] = []
    for entry in res:
        raw = base64.b64decode(entry["account"]["data"][0])
        markets.append(decode_kash_market(entry["pubkey"], raw))
    markets.sort(key=lambda m: m.market_id)
    return markets


BPF_UPGRADEABLE_LOADER = "BPFLoaderUpgradeab1e11111111111111111111111"
SPL_TOKEN_PROGRAM = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"
TOKEN_2022_PROGRAM = "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"


def rescue_scan_mainnet(pubkey: str, rpc_url: str = DEFAULT_RPC_URL) -> Dict[str, object]:
    """Strictly read-only Solana mainnet rent, buffer, ATA, and Kash Position recovery audit."""
    bal_res = _rpc_post(rpc_url, "getBalance", [pubkey, {"commitment": "confirmed"}])
    sol_lamports = int(bal_res["value"]) if isinstance(bal_res, dict) else 0

    def _safe_gpa(program_id: str, filters: list) -> list:
        try:
            res = _rpc_post(
                rpc_url,
                "getProgramAccounts",
                [program_id, {"commitment": "confirmed", "encoding": "base64", "dataSlice": {"offset": 0, "length": 0}, "filters": filters}],
                retries=2,
            )
            return res if isinstance(res, list) else []
        except Exception:
            return []

    buffers = _safe_gpa(BPF_UPGRADEABLE_LOADER, [{"memcmp": {"offset": 0, "bytes": b58encode(bytes([1, 0, 0, 0, 1]))}}, {"memcmp": {"offset": 5, "bytes": pubkey}}])
    program_datas = _safe_gpa(BPF_UPGRADEABLE_LOADER, [{"memcmp": {"offset": 0, "bytes": b58encode(bytes([3, 0, 0, 0]))}}, {"memcmp": {"offset": 13, "bytes": pubkey}}])
    kash_positions_owner = _safe_gpa(KASH_MAINNET_PROGRAM_ID, [{"dataSize": 128}, {"memcmp": {"offset": 40, "bytes": pubkey}}])
    kash_positions_rent = _safe_gpa(KASH_MAINNET_PROGRAM_ID, [{"dataSize": 128}, {"memcmp": {"offset": 72, "bytes": pubkey}}])

    closeable_atas: List[Dict[str, object]] = []
    nonzero_atas: List[Dict[str, object]] = []
    for tok_prog, label in ((SPL_TOKEN_PROGRAM, "spl-token"), (TOKEN_2022_PROGRAM, "token-2022")):
        try:
            t_res = _rpc_post(
                rpc_url,
                "getTokenAccountsByOwner",
                [pubkey, {"programId": tok_prog}, {"commitment": "confirmed", "encoding": "jsonParsed"}],
                retries=2,
            )
            for item in (t_res.get("value", []) if isinstance(t_res, dict) else []):
                info = item["account"]["data"]["parsed"]["info"]
                amt = int(info["tokenAmount"]["amount"])
                rec = {
                    "ata": item["pubkey"],
                    "mint": info["mint"],
                    "program": label,
                    "lamports": int(item["account"]["lamports"]),
                    "ui_amount": info["tokenAmount"].get("uiAmountString", "0"),
                }
                if amt == 0:
                    closeable_atas.append(rec)
                else:
                    nonzero_atas.append(rec)
        except Exception:
            pass

    buffer_lamports = sum(int(x["account"]["lamports"]) for x in buffers)
    progdata_lamports = sum(int(x["account"]["lamports"]) for x in program_datas)
    ata_lamports = sum(int(x["lamports"]) for x in closeable_atas)
    unsigned_cmds = [f"solana program close {b['pubkey']} --bypass-warning" for b in buffers]
    unsigned_cmds.extend([f"spl-token close --address {a['ata']}" for a in closeable_atas[:20]])

    return {
        "pubkey": pubkey,
        "rpc_url": rpc_url,
        "sol_balance": round(sol_lamports / 1e9, 9),
        "open_buffers_count": len(buffers),
        "open_buffers_sol": round(buffer_lamports / 1e9, 9),
        "live_program_data_count": len(program_datas),
        "live_program_data_sol": round(progdata_lamports / 1e9, 9),
        "closeable_zero_atas_count": len(closeable_atas),
        "closeable_zero_atas_sol": round(ata_lamports / 1e9, 9),
        "nonzero_token_accounts_count": len(nonzero_atas),
        "kash_positions_owned_count": len(kash_positions_owner),
        "kash_positions_rent_payer_count": len(kash_positions_rent),
        "total_immediate_reclaimable_sol": round((buffer_lamports + ata_lamports) / 1e9, 9),
        "unsigned_recovery_commands": unsigned_cmds,
    }
