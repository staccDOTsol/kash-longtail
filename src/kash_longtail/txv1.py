"""Pure-Python byte-exact SIMD-0385 0x81 TransactionV1 (4,096 B) unsigned serializer.

Matches Solana TransactionV1 wire layout (0x81 prefix, u32le configMask with
default loadedAccountsDataSizeLimit = 67_108_864, static account deduplication,
u8 instruction/address counts, 4B instruction headers, and trailing 64B signature
slots). Strictly unsigned: never handles private keys or broadcasts.
"""

from __future__ import annotations

import base64
from dataclasses import dataclass
import hashlib
import os
import struct
import time
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

V1_VERSION_PREFIX = 0x81
V1_MAX_TX_BYTES = 4_096
V0_MAX_TX_BYTES = 1_232

V1_CFG_PRIORITY_FEE = 0x03
V1_CFG_CU_LIMIT = 0x04
V1_CFG_LOADED_ACCOUNTS_DATA_SIZE = 0x08
V1_CFG_HEAP_SIZE = 0x10
DEFAULT_LOADED_ACCOUNTS_DATA_SIZE = 67_108_864

KASH_MAINNET_PROGRAM_ID = "Jr8Bd8efPfNYHW65vZrVzeLbYkzy1oo3QB3i8cYdDcy"
KSHPRO_PLACEHOLDER_PROGRAM_ID = "KshPro1111111111111111111111111111111111111"
KASH_PROTOCOL_DEFAULT_PROGRAM_ID = "62c8kgj1MYxCsXqVkxBuTcdKZaBu5rwvkrH1uRpLAiHm"
KASH_PROTOCOL_PROGRAM_ID = KASH_PROTOCOL_DEFAULT_PROGRAM_ID
KASH_MONOLITH_PROGRAM_ID = KASH_PROTOCOL_DEFAULT_PROGRAM_ID
LIVE_MONOLITH_PROGRAM_DATA = "5unAQ14P36XYearPrS4SMvmcYgGoy34q275RjRKuXkqv"
LIVE_MONOLITH_PROTOCOL_CONFIG = "3sfxQh1CJWFrxAGY9z5fVkS38xxMArPHq4aFgZQ6rKXs"
LIVE_MONOLITH_DEPLOY_SLOT = 478_821_313
KASH_PROTOCOL_MONOLITH_SHA256 = "149d0cf6b56fea4af90b5761ba199a1356bdd3a24a8c8b074406ed218dc4ec84"
KASH_PROTOCOL_MONOLITH_BYTES = 837_024
KASH_PROTOCOL_MONOLITH_RENT_SOL_1X = 4.2538
KASH_PROTOCOL_ALL10_SHA256 = "0f1b199df8cb8fe1d70db11737c08271f504d2de0aa4b6beb8196b2c35be4820"
KASH_PROTOCOL_ALL10_BYTES = 2_190_920
KASH_PROTOCOL_ALL10_RENT_SOL_1X = 11.1316
LEAN_THEOREM_COUNT = 459
LEAN_ZERO_CHEAT_PROOF_COUNT = 459
LEAN_PROOF_VERIFIERS = ("nanoda", "con-ron")
HOLOSOL_RPC_URL = "https://rpc.holosol.xyz"
HOLOSOL_TRIAL_KEY_URL = "https://holosol.xyz/api/trial-key"
HOLOSOL_EVM_RPC_TEMPLATE = "https://holosol.xyz/evm/{chain}"
AICHAT_API_BASE = "https://aichat.fyi/v1"
STACC_GOLDMINE_URL = "https://staccgoldmine.fun"
SUREBETS_URL = "https://surebets.fun"
HOLOSOL_COMBOS_URL = "https://holosol-combos.jarettrsdunn.workers.dev/api/x402/combos"
HOLOSOL_PULSE_URL = "https://holosol.xyz/pulse"
HOLOSOL_PULSE_SNAPSHOT_URL = "https://holosol.xyz/pulse/api/snapshot"
HOLOSOL_PULSE_LOOP_URL = "https://holosol.xyz/pulse/api/loop"
BPF_LOADER_UPGRADEABLE_PROGRAM_ID = "BPFLoaderUpgradeab1e11111111111111111111111"
KASH_MAINNET_CONFIG = "BafXkWXNvhbW1fbtAgXfYVL1JUQG8QaxEoEq9aEV9x6Y"
ORCA_WHIRLPOOL_PROGRAM_ID = "whirLbMiicVdio4qvUfM5KAg6Ct8VwpYzGff3uctyCc"
USDC_MINT = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
TOKEN_PROGRAM_ID = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"
TOKEN_2022_PROGRAM_ID = "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"
ASSOCIATED_TOKEN_PROGRAM_ID = "ATokenGPvbdGVxr1b2hvZbsiqW5xWH25efTNsLJA8knL"
SYSTEM_PROGRAM_ID = "11111111111111111111111111111111"
DEFAULT_BLOCKHASH = "11111111111111111111111111111111"
DEFAULT_DEADLINE = 4_102_444_800
WAD_ONE = 1_000_000_000_000_000_000

KASH_WRAP_TAG_INIT_VAULT = 0
KASH_WRAP_TAG_WRAP_FROM_BUY = 1
KASH_WRAP_TAG_UNWRAP_AND_SELL = 4

KASH_TRANCHE_TAG_SPLIT = 1
KASH_TRANCHE_TAG_MERGE = 4
KASH_TRANCHE_TAG_MINT_KSET = 11
KASH_TRANCHE_TAG_REDEEM_KSET = 13

KASH_LENDING_TAG_INIT_POOL = 0
KASH_LENDING_TAG_INIT_LENDER_POSITION = 3
KASH_LENDING_TAG_DEPOSIT_USDC = 4
KASH_LENDING_TAG_BORROW_USDC = 9
KASH_LENDING_TAG_REPAY_USDC = 10
KASH_LENDING_TAG_CRANK_LIQUIDATE = 17
KASH_LENDING_TAG_WITHDRAW_RESERVES = 18

KASH_PERP_TAG_INIT_MARKET = 0
KASH_PERP_TAG_OPEN_POSITION = 4

KASH_BRIDGE_TAG_INIT_RENOUNCED_POL_COIN = 26
KASH_BRIDGE_TAG_TRANSFER_RENOUNCED_POL_COIN = 27

KASH_LONGTAIL_TAG_SNAPSHOT_MARKET_FROZEN = 0x01
KASH_LONGTAIL_TAG_BASKET_MINT = 0x32
KASH_LONGTAIL_TAG_BASKET_BURN = 0x33

TORO_TAG_INIT_PROTOCOL_CONFIG = 0

ORCA_SET_FEE_RATE_DISCRIMINATOR = bytes([53, 243, 137, 65, 8, 140, 158, 6])

MONOLITH_MODULE_PREFIX: Dict[str, int] = {
    "kash_wrap": 0x01,
    "kash_tranche": 0x02,
    "kash_lending": 0x03,
    "kash_perp": 0x04,
    "kash_blender_bridge": 0x05,
    "kash_longtail": 0x06,
    "toro_protocol": 0x07,
    "blender_vaults": 0x08,
    "blender_venue": 0x09,
    "blender_binary": 0x0A,
}


def get_kash_protocol_program_id(override: Optional[str] = None) -> str:
    """Resolve the unified 10-module kash_protocol monolith program ID."""
    if override:
        return override.strip()
    return os.environ.get("KASH_PROTOCOL_PROGRAM_ID", KASH_PROTOCOL_DEFAULT_PROGRAM_ID).strip()


def prefix_monolith_ix_data(module: str | int, inner_data: bytes) -> bytes:
    """Prepend the canonical 1-byte module prefix (0x01..0x0A) for unified kash_protocol dispatch."""
    mod_id = MONOLITH_MODULE_PREFIX[module] if isinstance(module, str) else int(module)
    if mod_id < 0x01 or mod_id > 0x0A:
        raise ValueError(f"Monolith module ID out of range 0x01..0x0A: {mod_id}")
    return bytes([mod_id]) + inner_data

_B58_ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
_B58_MAP = {c: i for i, c in enumerate(_B58_ALPHABET)}


def b58encode(raw: bytes) -> str:
    n = int.from_bytes(raw, "big")
    out: List[str] = []
    while n > 0:
        n, rem = divmod(n, 58)
        out.append(_B58_ALPHABET[rem])
    for byte in raw:
        if byte == 0:
            out.append("1")
        else:
            break
    return "".join(reversed(out))


def b58decode(text: str) -> bytes:
    n = 0
    for ch in text:
        if ch not in _B58_MAP:
            raise ValueError(f"Invalid base58 character: {ch!r}")
        n = n * 58 + _B58_MAP[ch]
    raw = n.to_bytes((n.bit_length() + 7) // 8, "big") if n > 0 else b""
    pad = 0
    for ch in text:
        if ch == "1":
            pad += 1
        else:
            break
    return b"\x00" * pad + raw


def pubkey_bytes(pubkey: str | bytes) -> bytes:
    raw = b58decode(pubkey) if isinstance(pubkey, str) else bytes(pubkey)
    if len(raw) != 32:
        raise ValueError(f"Expected 32-byte pubkey, got {len(raw)} bytes")
    return raw


def deterministic_pubkey(label: str) -> str:
    """Deterministic 32-byte synthetic pubkey for offline unsigned packing benchmarks."""
    return b58encode(hashlib.sha256(label.encode("utf-8")).digest())


def _encode_short_u16(val: int) -> bytes:
    out = bytearray()
    rem = val
    while True:
        elem = rem & 0x7F
        rem >>= 7
        if rem == 0:
            out.append(elem)
            break
        out.append(elem | 0x80)
    return bytes(out)


@dataclass(frozen=True)
class AccountMeta:
    pubkey: str
    is_signer: bool = False
    is_writable: bool = False


@dataclass(frozen=True)
class Instruction:
    program_id: str
    keys: Tuple[AccountMeta, ...]
    data: bytes


@dataclass(frozen=True)
class V1TxConfig:
    priority_fee_lamports: Optional[int] = None
    compute_unit_limit: Optional[int] = None
    loaded_accounts_data_size_limit: Optional[int] = DEFAULT_LOADED_ACCOUNTS_DATA_SIZE
    heap_size: Optional[int] = None


@dataclass(frozen=True)
class UnsignedTransactionV1:
    version: int
    message_bytes: bytes
    unsigned_tx_bytes: bytes
    unsigned_tx_base64: str
    total_bytes: int
    v0_equivalent_bytes: int
    bytes_saved_vs_v0: int
    num_signers: int
    num_readonly_signers: int
    num_readonly_unsigned: int
    num_addresses: int
    num_instructions: int
    config_mask: int
    fits_v1_limit: bool
    fits_v0_limit: bool
    ordered_addresses: Tuple[str, ...]


def _deduplicate_accounts(
    fee_payer: str,
    instructions: Sequence[Instruction],
) -> Tuple[List[str], List[str], List[str], List[str], List[str]]:
    fee_payer_b58 = b58encode(pubkey_bytes(fee_payer))
    meta_map: Dict[str, List[bool]] = {fee_payer_b58: [True, True]}

    for ix in instructions:
        for k in ix.keys:
            b58 = b58encode(pubkey_bytes(k.pubkey))
            existing = meta_map.get(b58)
            if existing is not None:
                existing[0] = existing[0] or k.is_signer
                existing[1] = existing[1] or k.is_writable
            else:
                meta_map[b58] = [k.is_signer, k.is_writable]
        prog = b58encode(pubkey_bytes(ix.program_id))
        if prog not in meta_map:
            meta_map[prog] = [False, False]

    writable_signers: List[str] = []
    readonly_signers: List[str] = []
    writable_non_signers: List[str] = []
    readonly_non_signers: List[str] = []

    for b58, (is_signer, is_writable) in meta_map.items():
        if b58 == fee_payer_b58:
            continue
        if is_signer and is_writable:
            writable_signers.append(b58)
        elif is_signer:
            readonly_signers.append(b58)
        elif is_writable:
            writable_non_signers.append(b58)
        else:
            readonly_non_signers.append(b58)

    ordered_signers = [fee_payer_b58, *writable_signers, *readonly_signers]
    ordered_addresses = [*ordered_signers, *writable_non_signers, *readonly_non_signers]
    return ordered_signers, readonly_signers, writable_non_signers, readonly_non_signers, ordered_addresses


def estimate_v0_wire_size(
    fee_payer: str,
    instructions: Sequence[Instruction],
) -> int:
    """Exact static v0 wire byte count (without ALTs) for direct v1 vs v0 comparison."""
    ordered_signers, _, _, _, ordered_addresses = _deduplicate_accounts(fee_payer, instructions)
    num_sig = len(ordered_signers)
    num_addr = len(ordered_addresses)
    size = len(_encode_short_u16(num_sig)) + num_sig * 64
    size += 1 + 3  # 0x80 version prefix + 3B header
    size += len(_encode_short_u16(num_addr)) + num_addr * 32
    size += 32  # recent_blockhash
    size += len(_encode_short_u16(len(instructions)))
    for ix in instructions:
        size += 1  # program_id_index
        size += len(_encode_short_u16(len(ix.keys))) + len(ix.keys)
        size += len(_encode_short_u16(len(ix.data))) + len(ix.data)
    size += 1  # 0 address table lookups
    return size


def encode_transaction_v1_message(
    fee_payer: str,
    instructions: Sequence[Instruction],
    recent_blockhash: str = DEFAULT_BLOCKHASH,
    config: Optional[V1TxConfig] = None,
) -> Tuple[bytes, int, int, int, Tuple[str, ...], int]:
    """Encode SIMD-0385 0x81 TransactionV1 message bytes."""
    ordered_signers, readonly_signers, _, readonly_non_signers, ordered_addresses = _deduplicate_accounts(
        fee_payer, instructions
    )
    if len(ordered_addresses) > 255:
        raise ValueError(f"TransactionV1 address count exceeds 255: {len(ordered_addresses)}")
    if len(instructions) > 255:
        raise ValueError(f"TransactionV1 instruction count exceeds 255: {len(instructions)}")

    cfg = config if config is not None else V1TxConfig()
    config_mask = 0
    cfg_bytes = bytearray()
    if cfg.priority_fee_lamports is not None:
        config_mask |= V1_CFG_PRIORITY_FEE
        cfg_bytes.extend(struct.pack("<Q", max(0, cfg.priority_fee_lamports)))
    if cfg.compute_unit_limit is not None:
        config_mask |= V1_CFG_CU_LIMIT
        cfg_bytes.extend(struct.pack("<I", cfg.compute_unit_limit & 0xFFFFFFFF))
    if cfg.loaded_accounts_data_size_limit is not None:
        config_mask |= V1_CFG_LOADED_ACCOUNTS_DATA_SIZE
        cfg_bytes.extend(struct.pack("<I", cfg.loaded_accounts_data_size_limit & 0xFFFFFFFF))
    if cfg.heap_size is not None:
        config_mask |= V1_CFG_HEAP_SIZE
        cfg_bytes.extend(struct.pack("<I", cfg.heap_size & 0xFFFFFFFF))

    bh = pubkey_bytes(recent_blockhash)
    index_of = {addr: idx for idx, addr in enumerate(ordered_addresses)}

    msg = bytearray()
    msg.append(V1_VERSION_PREFIX)
    msg.append(len(ordered_signers) & 0xFF)
    msg.append(len(readonly_signers) & 0xFF)
    msg.append(len(readonly_non_signers) & 0xFF)
    msg.extend(struct.pack("<I", config_mask))
    msg.extend(bh)
    msg.append(len(instructions) & 0xFF)
    msg.append(len(ordered_addresses) & 0xFF)

    for addr in ordered_addresses:
        msg.extend(pubkey_bytes(addr))
    msg.extend(cfg_bytes)

    for ix in instructions:
        prog_idx = index_of[b58encode(pubkey_bytes(ix.program_id))]
        msg.append(prog_idx & 0xFF)
        msg.append(len(ix.keys) & 0xFF)
        msg.extend(struct.pack("<H", len(ix.data)))

    for ix in instructions:
        for k in ix.keys:
            msg.append(index_of[b58encode(pubkey_bytes(k.pubkey))] & 0xFF)
        msg.extend(ix.data)

    return (
        bytes(msg),
        len(ordered_signers),
        len(readonly_signers),
        len(readonly_non_signers),
        tuple(ordered_addresses),
        config_mask,
    )


def build_unsigned_transaction_v1(
    fee_payer: str,
    instructions: Sequence[Instruction],
    recent_blockhash: str = DEFAULT_BLOCKHASH,
    config: Optional[V1TxConfig] = None,
    enforce_limit: bool = True,
) -> UnsignedTransactionV1:
    """Build unsigned 0x81 TransactionV1 wire payload with trailing 64B zeroed signature slots."""
    msg, num_sig, num_ro_sig, num_ro_unsig, ordered_addrs, cfg_mask = encode_transaction_v1_message(
        fee_payer=fee_payer,
        instructions=instructions,
        recent_blockhash=recent_blockhash,
        config=config,
    )
    unsigned_tx = msg + (b"\x00" * (num_sig * 64))
    total = len(unsigned_tx)
    fits_v1 = total <= V1_MAX_TX_BYTES
    if enforce_limit and not fits_v1:
        raise ValueError(f"TransactionV1 wire size {total} B exceeds V1_MAX_TX_BYTES ({V1_MAX_TX_BYTES} B)")
    v0_bytes = estimate_v0_wire_size(fee_payer, instructions)
    return UnsignedTransactionV1(
        version=1,
        message_bytes=msg,
        unsigned_tx_bytes=unsigned_tx,
        unsigned_tx_base64=base64.b64encode(unsigned_tx).decode("ascii"),
        total_bytes=total,
        v0_equivalent_bytes=v0_bytes,
        bytes_saved_vs_v0=v0_bytes - total,
        num_signers=num_sig,
        num_readonly_signers=num_ro_sig,
        num_readonly_unsigned=num_ro_unsig,
        num_addresses=len(ordered_addrs),
        num_instructions=len(instructions),
        config_mask=cfg_mask,
        fits_v1_limit=fits_v1,
        fits_v0_limit=v0_bytes <= V0_MAX_TX_BYTES,
        ordered_addresses=ordered_addrs,
    )


def inspect_transaction_v1_wire(raw_tx: bytes) -> Dict[str, object]:
    """Decode SIMD-0385 0x81 TransactionV1 wire header and bounds."""
    if len(raw_tx) < 42 + 32 + 64:
        return {
            "ok": False,
            "version_byte": raw_tx[0] if raw_tx else 0,
            "is_v1": False,
            "total_bytes": len(raw_tx),
            "fits_v1_limit": False,
            "num_signers": 0,
            "num_instructions": 0,
            "num_addresses": 0,
            "config_mask": 0,
            "fee_payer": "",
        }
    version_byte = raw_tx[0]
    num_signers = raw_tx[1]
    (config_mask,) = struct.unpack_from("<I", raw_tx, 4)
    num_instructions = raw_tx[40]
    num_addresses = raw_tx[41]
    fee_payer = b58encode(raw_tx[42:74])
    is_v1 = version_byte == V1_VERSION_PREFIX
    fits_v1 = len(raw_tx) <= V1_MAX_TX_BYTES
    return {
        "ok": is_v1 and fits_v1 and num_signers >= 1 and num_addresses >= 1,
        "version_byte": version_byte,
        "is_v1": is_v1,
        "total_bytes": len(raw_tx),
        "fits_v1_limit": fits_v1,
        "num_signers": num_signers,
        "num_instructions": num_instructions,
        "num_addresses": num_addresses,
        "config_mask": config_mask,
        "fee_payer": fee_payer,
    }


def pack_w5_split_sell_v1(
    chunks: int = 16,
    outcome: int = 0,
    total_tokens_wad: int = 16_000_000_000_000_000_000,
    fee_payer: Optional[str] = None,
    market_address: Optional[str] = None,
    recent_blockhash: str = DEFAULT_BLOCKHASH,
    priority_fee_lamports: int = 5_000,
    compute_unit_limit: int = 800_000,
) -> UnsignedTransactionV1:
    """Pack a K-chunk W5 geometric split-sell sequence into ONE unsigned 0x81 TransactionV1 (<= 4,096 B)."""
    if chunks < 1 or chunks > 64:
        raise ValueError("chunks must be in 1..64")
    payer = fee_payer or deterministic_pubkey("kash:w5:payer")
    mkt = market_address or deterministic_pubkey("kash:w5:market")
    config_pda = "BafXkWXNvhbW1fbtAgXfYVL1JUQG8QaxEoEq9aEV9x6Y"
    collateral_pda = deterministic_pubkey("kash:w5:collateral")
    position_pda = deterministic_pubkey(f"kash:w5:pos:{outcome}")
    user_usdc = deterministic_pubkey("kash:w5:user_usdc")
    event_auth = deterministic_pubkey("kash:event_authority")

    # Exact Anchor kash_market::sell layout from kash_market_idl.json:
    # 9 accounts: [config, market(W), collateral(W), owner(S), position(W), receiver_ata(W), token_program, event_authority, program]
    # 49B data: [disc:8, market_id:u64le, outcome:u8, tokens_in_wad:u128le, min_assets_out_usdc:u64le, deadline:i64le]
    sell_disc = bytes([51, 230, 133, 164, 1, 127, 131, 173])
    per_chunk = max(1, total_tokens_wad // chunks)
    keys = (
        AccountMeta(config_pda, is_signer=False, is_writable=False),
        AccountMeta(mkt, is_signer=False, is_writable=True),
        AccountMeta(collateral_pda, is_signer=False, is_writable=True),
        AccountMeta(payer, is_signer=True, is_writable=True),
        AccountMeta(position_pda, is_signer=False, is_writable=True),
        AccountMeta(user_usdc, is_signer=False, is_writable=True),
        AccountMeta(TOKEN_PROGRAM_ID, is_signer=False, is_writable=False),
        AccountMeta(event_auth, is_signer=False, is_writable=False),
        AccountMeta(KASH_MAINNET_PROGRAM_ID, is_signer=False, is_writable=False),
    )
    ixs: List[Instruction] = []
    rem = total_tokens_wad
    for idx in range(chunks):
        dq = rem if idx == chunks - 1 else per_chunk
        rem -= dq
        data = (
            sell_disc
            + struct.pack("<QB", 1, outcome & 0xFF)
            + dq.to_bytes(16, "little")
            + struct.pack("<Qq", 0, 2_000_000_000)
        )
        ixs.append(Instruction(program_id=KASH_MAINNET_PROGRAM_ID, keys=keys, data=data))

    return build_unsigned_transaction_v1(
        fee_payer=payer,
        instructions=ixs,
        recent_blockhash=recent_blockhash,
        config=V1TxConfig(
            priority_fee_lamports=priority_fee_lamports,
            compute_unit_limit=compute_unit_limit,
            loaded_accounts_data_size_limit=DEFAULT_LOADED_ACCOUNTS_DATA_SIZE,
        ),
    )


def pack_basket_mint_v1(
    legs: int = 12,
    mint_units: int = 1_000_000,
    fee_payer: Optional[str] = None,
    protocol_program_id: Optional[str] = None,
    use_monolith_prefix: bool = True,
    recent_blockhash: str = DEFAULT_BLOCKHASH,
    priority_fee_lamports: int = 5_000,
    compute_unit_limit: int = 1_200_000,
    basket_id: int = 1,
) -> UnsignedTransactionV1:
    """Pack an N-leg bKSH basket mint (defaulting to all 12 real bKSH-PUMP legs) into ONE unsigned 0x81 TransactionV1."""
    if legs < 1 or legs > 16:
        raise ValueError("legs must be in 1..16")
    from .registry import LIVE_BASKET_PUMP_LEGS

    payer = fee_payer or deterministic_pubkey("kash:basket:payer")
    prog = get_kash_protocol_program_id(protocol_program_id)
    selected_legs: List[Dict[str, Any]] = []
    for i in range(legs):
        if i < len(LIVE_BASKET_PUMP_LEGS):
            selected_legs.append(LIVE_BASKET_PUMP_LEGS[i])
        else:
            selected_legs.append({"leg_idx": i, "ksh_mint": deterministic_pubkey(f"kash:basket:leg_mint:{i}")})

    inner_ix = build_kash_basket_mint_ix(
        depositor=payer,
        basket_id=basket_id,
        basket_units=mint_units,
        legs=selected_legs,
        max_ksh_in=[mint_units] * legs,
        program_id=prog,
    )
    ix = wrap_monolith_instruction("kash_longtail", inner_ix, prog) if use_monolith_prefix else inner_ix
    return build_unsigned_transaction_v1(
        fee_payer=payer,
        instructions=[ix],
        recent_blockhash=recent_blockhash,
        config=V1TxConfig(
            priority_fee_lamports=priority_fee_lamports,
            compute_unit_limit=compute_unit_limit,
            loaded_accounts_data_size_limit=DEFAULT_LOADED_ACCOUNTS_DATA_SIZE,
        ),
    )


def pack_kset_mint_v1(
    num_outcomes: int = 10,
    min_kset_out: int = 1_000_000,
    max_excess_bps: int = 100,
    fee_payer: Optional[str] = None,
    protocol_program_id: Optional[str] = None,
    use_monolith_prefix: bool = True,
    recent_blockhash: str = DEFAULT_BLOCKHASH,
    priority_fee_lamports: int = 5_000,
    compute_unit_limit: int = 1_000_000,
    market_id: int = 1153,
    deadline: int = DEFAULT_DEADLINE,
) -> UnsignedTransactionV1:
    """Pack a multi-outcome kSET complete-set mint into ONE unsigned 0x81 TransactionV1 (<= 4,096 B)."""
    if num_outcomes < 2 or num_outcomes > 24:
        raise ValueError("num_outcomes must be in 2..24")
    payer = fee_payer or deterministic_pubkey("kash:kset:payer")
    prog = get_kash_protocol_program_id(protocol_program_id)
    inner_ix = build_kash_tranche_mint_kset_ix(
        user=payer,
        market_id=market_id,
        num_outcomes=num_outcomes,
        usdc_per_outcome=[1_000_000] * num_outcomes,
        min_kset_out=min_kset_out,
        deadline=deadline,
        max_excess_bps=max_excess_bps,
        program_id=prog,
    )
    ix = wrap_monolith_instruction("kash_tranche", inner_ix, prog) if use_monolith_prefix else inner_ix
    return build_unsigned_transaction_v1(
        fee_payer=payer,
        instructions=[ix],
        recent_blockhash=recent_blockhash,
        config=V1TxConfig(
            priority_fee_lamports=priority_fee_lamports,
            compute_unit_limit=compute_unit_limit,
            loaded_accounts_data_size_limit=DEFAULT_LOADED_ACCOUNTS_DATA_SIZE,
        ),
    )


CREATE_MARKET_DISC = bytes([103, 226, 97, 235, 200, 188, 251, 254])


def build_create_market_v1(
    template_id: int,
    num_outcomes: int,
    resolve_time: int,
    seed_usdc: int = 20_000_000,
    metadata_hash: Optional[bytes] = None,
    creator: Optional[str] = None,
    creator_ata: Optional[str] = None,
    next_market_id: int = 1,
    recent_blockhash: str = DEFAULT_BLOCKHASH,
    priority_fee_lamports: int = 5_000,
) -> Dict[str, object]:
    """Build an unsigned 0x81 TransactionV1 for permissionless kash_market::create_market.

    Auto-sets computeUnitLimit = 300_000 when num_outcomes >= 40 (n=100 consumes 226,683 CU).
    Emits template and seed advisories (warns on Template 3 30d grace and seed > $20).
    """
    if num_outcomes < 2 or num_outcomes > 100:
        raise ValueError("num_outcomes must be in 2..100")
    if seed_usdc < 20_000_000:
        raise ValueError("seed_usdc must be >= 20_000_000 ($20.00 minimum)")
    meta32 = metadata_hash if metadata_hash is not None else hashlib.sha256(b"kash-market-metadata").digest()
    if len(meta32) != 32:
        raise ValueError("metadata_hash must be exactly 32 bytes")

    creator_pk = creator or deterministic_pubkey("kash:create:creator")
    ata_pk = creator_ata or deterministic_pubkey(f"kash:create:ata:{creator_pk}")
    config_pda = "BafXkWXNvhbW1fbtAgXfYVL1JUQG8QaxEoEq9aEV9x6Y"
    counter_pda = "AHPXrKoKTULRJZoCHnRf1ApUXDddT1bmMnRKn4bH4AuN"
    template_pda = deterministic_pubkey(f"kash:template:{template_id}")
    market_pda = deterministic_pubkey(f"kash:market:{next_market_id}")
    collateral_pda = deterministic_pubkey(f"kash:collateral:{next_market_id}")
    event_auth = deterministic_pubkey("kash:event_authority")

    keys = (
        AccountMeta(config_pda, is_signer=False, is_writable=False),
        AccountMeta(counter_pda, is_signer=False, is_writable=True),
        AccountMeta(template_pda, is_signer=False, is_writable=False),
        AccountMeta(creator_pk, is_signer=True, is_writable=True),
        AccountMeta(ata_pk, is_signer=False, is_writable=True),
        AccountMeta(creator_pk, is_signer=True, is_writable=True),
        AccountMeta(market_pda, is_signer=False, is_writable=True),
        AccountMeta(collateral_pda, is_signer=False, is_writable=True),
        AccountMeta(USDC_MINT, is_signer=False, is_writable=False),
        AccountMeta(TOKEN_PROGRAM_ID, is_signer=False, is_writable=False),
        AccountMeta(SYSTEM_PROGRAM_ID, is_signer=False, is_writable=False),
        AccountMeta(event_auth, is_signer=False, is_writable=False),
        AccountMeta(KASH_MAINNET_PROGRAM_ID, is_signer=False, is_writable=False),
    )
    data = CREATE_MARKET_DISC + struct.pack("<HBqQ", template_id, num_outcomes, resolve_time, seed_usdc) + meta32
    cu_limit = 300_000 if num_outcomes >= 40 else 200_000
    tx = build_unsigned_transaction_v1(
        fee_payer=creator_pk,
        instructions=[Instruction(program_id=KASH_MAINNET_PROGRAM_ID, keys=keys, data=data)],
        recent_blockhash=recent_blockhash,
        config=V1TxConfig(
            priority_fee_lamports=priority_fee_lamports,
            compute_unit_limit=cu_limit,
            loaded_accounts_data_size_limit=DEFAULT_LOADED_ACCOUNTS_DATA_SIZE,
        ),
    )
    warnings: List[str] = []
    if template_id == 3:
        warnings.append("Template 3 has a 30d cancel grace window; prefer Template 5 (5m freeze, 7d grace), 12 (12h), or 13 (24h).")
    if seed_usdc > 20_000_000:
        warnings.append("Genesis seed accrues to protocol treasury, not creator; keep seed at $20 minimum and deploy extra depth as creator-owned kSET.")
    if num_outcomes >= 40:
        warnings.append(f"Auto-set computeUnitLimit={cu_limit} for n={num_outcomes} (n=100 consumes 226,683 CU > 200k default).")
    warnings.append(
        f"Coupled-oscillator fan-out: 1 trade on outcome i scales all {num_outcomes - 1} sibling outcomes by R / (R + dR) simultaneously. Permissionless cancel+redeem stays open after resolve_time + cancel_grace_seconds even if unendorsed (unendorsed markets forego off-chain 90% creator rebate; $20 seed is flat rent)."
    )
    return {
        "tx": tx,
        "template_id": template_id,
        "num_outcomes": num_outcomes,
        "resolve_time": resolve_time,
        "seed_usdc": seed_usdc,
        "compute_unit_limit": cu_limit,
        "metadata_hash_hex": meta32.hex(),
        "warnings": warnings,
    }


# Pure-Python Ed25519 off-curve PDA derivation for exact monolith PDA parity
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
    return pow(x2, (_ED_P - 1) // 2, _ED_P) == 1


def find_pda(seeds: Sequence[bytes], program_id: str) -> Tuple[str, int]:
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


def derive_protocol_config_pda(protocol_program_id: Optional[str] = None) -> str:
    return find_pda([b"protocol-config"], get_kash_protocol_program_id(protocol_program_id))[0]


def derive_program_data_pda(protocol_program_id: Optional[str] = None) -> str:
    prog = get_kash_protocol_program_id(protocol_program_id)
    return find_pda([b58decode(prog)], BPF_LOADER_UPGRADEABLE_PROGRAM_ID)[0]


def derive_pol_coin_mint_pda(payer: str, coin_id: int, protocol_program_id: Optional[str] = None) -> str:
    return find_pda([b"pol_coin_mint", b58decode(payer), struct.pack("<Q", coin_id)], get_kash_protocol_program_id(protocol_program_id))[0]


def derive_pol_coin_vault_pda(pol_coin_mint: str, protocol_program_id: Optional[str] = None) -> str:
    return find_pda([b"pol_coin_vault", b58decode(pol_coin_mint)], get_kash_protocol_program_id(protocol_program_id))[0]


def derive_frozen_snapshot_pda(market_id: int, protocol_program_id: Optional[str] = None) -> str:
    return find_pda([b"frozen_snap", struct.pack("<Q", market_id)], get_kash_protocol_program_id(protocol_program_id))[0]


def derive_lending_usdc_vault_pda(
    pool: str,
    protocol_program_id: Optional[str] = None,
    monolith: bool = True,
) -> str:
    seed = b"lend_usdc" if monolith else b"usdc_vault"
    return find_pda([seed, b58decode(pool)], get_kash_protocol_program_id(protocol_program_id))[0]


def _enc_u8(val: int) -> bytes:
    return struct.pack("<B", val & 0xFF)


def _enc_u16(val: int) -> bytes:
    return struct.pack("<H", val & 0xFFFF)


def _enc_u32(val: int) -> bytes:
    return struct.pack("<I", val & 0xFFFFFFFF)


def _enc_u64(val: int) -> bytes:
    return struct.pack("<Q", val & 0xFFFFFFFFFFFFFFFF)


def _enc_i64(val: int) -> bytes:
    return struct.pack("<q", val)


def _enc_u128(val: int) -> bytes:
    return int(val).to_bytes(16, "little", signed=False)


def derive_ata(
    mint: str,
    owner: str,
    token_program_id: str = TOKEN_PROGRAM_ID,
) -> str:
    """Derive canonical Associated Token Account PDA."""
    return find_pda(
        [b58decode(owner), b58decode(token_program_id), b58decode(mint)],
        ASSOCIATED_TOKEN_PROGRAM_ID,
    )[0]


def wrap_monolith_instruction(
    module: str | int,
    inner_ix: Instruction,
    monolith_program_id: Optional[str] = None,
) -> Instruction:
    """Wrap any inner module Instruction with its 1-byte kash_protocol monolith prefix (0x01..0x0A)."""
    prog = get_kash_protocol_program_id(monolith_program_id)
    return Instruction(
        program_id=prog,
        keys=inner_ix.keys,
        data=prefix_monolith_ix_data(module, inner_ix.data),
    )


# Kash Market PDAs (Jr8Bd8ef...)
def derive_kash_config_pda(kash_program_id: str = KASH_MAINNET_PROGRAM_ID) -> str:
    return find_pda([b"config"], kash_program_id)[0]


def derive_kash_market_pda(market_id: int, kash_program_id: str = KASH_MAINNET_PROGRAM_ID) -> str:
    return find_pda([b"market", _enc_u64(market_id)], kash_program_id)[0]


def derive_kash_collateral_pda(market_id: int, kash_program_id: str = KASH_MAINNET_PROGRAM_ID) -> str:
    return find_pda([b"collateral", _enc_u64(market_id)], kash_program_id)[0]


def derive_kash_position_pda(
    kash_market: str,
    owner: str,
    outcome: int,
    kash_program_id: str = KASH_MAINNET_PROGRAM_ID,
) -> str:
    return find_pda(
        [b"position", b58decode(kash_market), b58decode(owner), _enc_u8(outcome)],
        kash_program_id,
    )[0]


def derive_kash_event_authority_pda(kash_program_id: str = KASH_MAINNET_PROGRAM_ID) -> str:
    return find_pda([b"__event_authority"], kash_program_id)[0]


# Module 0x01 kash_wrap PDAs
def _wrap_fee_seeds(prefix: bytes, market_id: int, outcome: int, transfer_fee_bps: int = 0) -> List[bytes]:
    seeds = [prefix, _enc_u64(market_id), _enc_u8(outcome)]
    if transfer_fee_bps > 0:
        seeds.append(_enc_u16(transfer_fee_bps))
    return seeds


def derive_wrap_vault_pda(
    market_id: int,
    outcome: int,
    transfer_fee_bps: int = 0,
    protocol_program_id: Optional[str] = None,
) -> str:
    return find_pda(
        _wrap_fee_seeds(b"wrap_vault", market_id, outcome, transfer_fee_bps),
        get_kash_protocol_program_id(protocol_program_id),
    )[0]


def derive_wrap_ksh_mint_pda(
    market_id: int,
    outcome: int,
    transfer_fee_bps: int = 0,
    protocol_program_id: Optional[str] = None,
) -> str:
    return find_pda(
        _wrap_fee_seeds(b"ksh_mint", market_id, outcome, transfer_fee_bps),
        get_kash_protocol_program_id(protocol_program_id),
    )[0]


def derive_wrap_usdc_vault_pda(
    market_id: int,
    outcome: int,
    transfer_fee_bps: int = 0,
    protocol_program_id: Optional[str] = None,
) -> str:
    return find_pda(
        _wrap_fee_seeds(b"wrap_usdc", market_id, outcome, transfer_fee_bps),
        get_kash_protocol_program_id(protocol_program_id),
    )[0]


def derive_wrap_fee_vault_pda(
    market_id: int,
    outcome: int,
    transfer_fee_bps: int = 0,
    protocol_program_id: Optional[str] = None,
) -> str:
    return find_pda(
        _wrap_fee_seeds(b"wrap_fee", market_id, outcome, transfer_fee_bps),
        get_kash_protocol_program_id(protocol_program_id),
    )[0]


# Module 0x02 kash_tranche PDAs
def derive_tranche_vault_pda(
    market_id: int,
    outcome: int,
    senior_cap_per_unit_wad: int = WAD_ONE,
    ksh_mint: str = SYSTEM_PROGRAM_ID,
    protocol_program_id: Optional[str] = None,
) -> str:
    return find_pda(
        [
            b"tranche_vault",
            _enc_u64(market_id),
            _enc_u8(outcome),
            _enc_u128(senior_cap_per_unit_wad),
            b58decode(ksh_mint),
        ],
        get_kash_protocol_program_id(protocol_program_id),
    )[0]


def derive_tranche_senior_mint_pda(
    tranche_vault: str,
    protocol_program_id: Optional[str] = None,
) -> str:
    return find_pda(
        [b"senior_mint", b58decode(tranche_vault)],
        get_kash_protocol_program_id(protocol_program_id),
    )[0]


def derive_tranche_junior_mint_pda(
    tranche_vault: str,
    protocol_program_id: Optional[str] = None,
) -> str:
    return find_pda(
        [b"junior_mint", b58decode(tranche_vault)],
        get_kash_protocol_program_id(protocol_program_id),
    )[0]


def derive_kset_vault_pda(
    market_id: int,
    backing_kind: int = 0,
    ksh_transfer_fee_bps: int = 0,
    protocol_program_id: Optional[str] = None,
) -> str:
    seeds = [b"kset_vault", _enc_u64(market_id), _enc_u8(backing_kind)]
    if backing_kind == 1 and ksh_transfer_fee_bps > 0:
        seeds.append(_enc_u16(ksh_transfer_fee_bps))
    return find_pda(seeds, get_kash_protocol_program_id(protocol_program_id))[0]


def derive_kset_mint_pda(
    kset_vault: str,
    protocol_program_id: Optional[str] = None,
) -> str:
    return find_pda(
        [b"kset_mint", b58decode(kset_vault)],
        get_kash_protocol_program_id(protocol_program_id),
    )[0]


# Module 0x03 kash_lending PDAs
def derive_lending_pool_pda(
    market_id: int,
    collateral_mint: str,
    protocol_program_id: Optional[str] = None,
) -> str:
    return find_pda(
        [b"lending_pool", _enc_u64(market_id), b58decode(collateral_mint)],
        get_kash_protocol_program_id(protocol_program_id),
    )[0]


def derive_lending_coll_vault_pda(
    pool: str,
    protocol_program_id: Optional[str] = None,
) -> str:
    return find_pda(
        [b"coll_vault", b58decode(pool)],
        get_kash_protocol_program_id(protocol_program_id),
    )[0]


def derive_lending_lender_pos_pda(
    pool: str,
    owner: str,
    protocol_program_id: Optional[str] = None,
) -> str:
    return find_pda(
        [b"lender_pos", b58decode(pool), b58decode(owner)],
        get_kash_protocol_program_id(protocol_program_id),
    )[0]


def derive_lending_obligation_pda(
    pool: str,
    owner: str,
    protocol_program_id: Optional[str] = None,
) -> str:
    return find_pda(
        [b"obligation", b58decode(pool), b58decode(owner)],
        get_kash_protocol_program_id(protocol_program_id),
    )[0]


# Module 0x04 kash_perp PDAs
def derive_perp_market_pda(
    kash_market_or_id: str | int,
    outcome: int,
    index_mode: int = 0,
    protocol_program_id: Optional[str] = None,
    kash_program_id: str = KASH_MAINNET_PROGRAM_ID,
) -> str:
    kash_market = (
        derive_kash_market_pda(kash_market_or_id, kash_program_id)
        if isinstance(kash_market_or_id, int)
        else kash_market_or_id
    )
    return find_pda(
        [b"perp_market", b58decode(kash_market), _enc_u8(outcome), _enc_u8(index_mode)],
        get_kash_protocol_program_id(protocol_program_id),
    )[0]


def derive_perp_lp_vault_pda(
    perp_market: str,
    protocol_program_id: Optional[str] = None,
    monolith: bool = True,
) -> str:
    seed = b"perp_usdc" if monolith else b"usdc_vault"
    return find_pda([seed, b58decode(perp_market)], get_kash_protocol_program_id(protocol_program_id))[0]


def derive_perp_lp_mint_pda(
    perp_market: str,
    protocol_program_id: Optional[str] = None,
) -> str:
    return find_pda(
        [b"lp_mint", b58decode(perp_market)],
        get_kash_protocol_program_id(protocol_program_id),
    )[0]


def derive_perp_position_pda(
    perp_market: str,
    trader: str,
    protocol_program_id: Optional[str] = None,
) -> str:
    return find_pda(
        [b"perp_pos", b58decode(perp_market), b58decode(trader)],
        get_kash_protocol_program_id(protocol_program_id),
    )[0]


# Module 0x06 kash_longtail Basket PDAs
def derive_basket_vault_pda(
    basket_id: int,
    protocol_program_id: Optional[str] = None,
) -> str:
    return find_pda(
        [b"basket", _enc_u64(basket_id)],
        get_kash_protocol_program_id(protocol_program_id),
    )[0]


def derive_basket_mint_pda(
    basket_vault: str,
    protocol_program_id: Optional[str] = None,
) -> str:
    return find_pda(
        [b"basket_mint", b58decode(basket_vault)],
        get_kash_protocol_program_id(protocol_program_id),
    )[0]


def derive_basket_usdc_pda(
    basket_vault: str,
    protocol_program_id: Optional[str] = None,
) -> str:
    return find_pda(
        [b"basket_usdc", b58decode(basket_vault)],
        get_kash_protocol_program_id(protocol_program_id),
    )[0]


def derive_basket_leg_pda(
    basket_vault: str,
    leg_idx: int,
    protocol_program_id: Optional[str] = None,
) -> str:
    return find_pda(
        [b"basket_leg", b58decode(basket_vault), _enc_u8(leg_idx)],
        get_kash_protocol_program_id(protocol_program_id),
    )[0]


def pack_renounced_pol_coin_v1(
    coin_id: int = 1,
    initial_supply: int = 1_000_000_000_000,
    transfer_amount: int = 500_000_000_000,
    decimals: int = 6,
    transfer_fee_bps: int = 20,
    max_fee: Optional[int] = None,
    payer: Optional[str] = None,
    destination_token_account: Optional[str] = None,
    protocol_program_id: Optional[str] = None,
    use_monolith_prefix: bool = True,
    recent_blockhash: str = DEFAULT_BLOCKHASH,
) -> UnsignedTransactionV1:
    """Pack monolith 0x05 ix 26 (INIT_RENOUNCED_POL_COIN, 29B) + ix 27 (TRANSFER_RENOUNCED_POL_COIN, 18B) into 400 B 0x81 tx."""
    prog = get_kash_protocol_program_id(protocol_program_id)
    creator = payer or deterministic_pubkey("kash:pol:creator")
    dest = destination_token_account or deterministic_pubkey("kash:pol:dest_ata")
    pol_mint = derive_pol_coin_mint_pda(creator, coin_id, prog)
    pol_vault = derive_pol_coin_vault_pda(pol_mint, prog)
    eff_max_fee = max_fee if max_fee is not None else ((1 << 64) - 1 if transfer_fee_bps > 0 else 0)

    inner26 = struct.pack(
        "<BQBHQQ",
        KASH_BRIDGE_TAG_INIT_RENOUNCED_POL_COIN,
        coin_id,
        decimals,
        transfer_fee_bps,
        eff_max_fee,
        initial_supply,
    )
    ix26 = Instruction(
        program_id=prog,
        keys=(
            AccountMeta(creator, is_signer=True, is_writable=True),
            AccountMeta(pol_mint, is_signer=False, is_writable=True),
            AccountMeta(pol_vault, is_signer=False, is_writable=True),
            AccountMeta(creator, is_signer=False, is_writable=False),
            AccountMeta(TOKEN_2022_PROGRAM_ID, is_signer=False, is_writable=False),
            AccountMeta(SYSTEM_PROGRAM_ID, is_signer=False, is_writable=False),
        ),
        data=prefix_monolith_ix_data("kash_blender_bridge", inner26) if use_monolith_prefix else inner26,
    )

    inner27 = struct.pack(
        "<BQQ",
        KASH_BRIDGE_TAG_TRANSFER_RENOUNCED_POL_COIN,
        coin_id,
        transfer_amount,
    )
    ix27 = Instruction(
        program_id=prog,
        keys=(
            AccountMeta(creator, is_signer=True, is_writable=False),
            AccountMeta(pol_mint, is_signer=False, is_writable=False),
            AccountMeta(pol_vault, is_signer=False, is_writable=True),
            AccountMeta(dest, is_signer=False, is_writable=True),
            AccountMeta(TOKEN_2022_PROGRAM_ID, is_signer=False, is_writable=False),
        ),
        data=prefix_monolith_ix_data("kash_blender_bridge", inner27) if use_monolith_prefix else inner27,
    )

    return build_unsigned_transaction_v1(
        fee_payer=creator,
        instructions=[ix26, ix27],
        recent_blockhash=recent_blockhash,
        config=V1TxConfig(loaded_accounts_data_size_limit=DEFAULT_LOADED_ACCOUNTS_DATA_SIZE),
    )


def pack_snapshot_market_frozen_v1(
    market_id: int = 1153,
    payer: Optional[str] = None,
    protocol_program_id: Optional[str] = None,
    use_monolith_prefix: bool = True,
    recent_blockhash: str = DEFAULT_BLOCKHASH,
) -> UnsignedTransactionV1:
    """Pack monolith 0x06 tag 0x01 SNAPSHOT_MARKET_FROZEN (42B payload, 4 accounts) into 0x81 tx."""
    prog = get_kash_protocol_program_id(protocol_program_id)
    fee_payer = payer or deterministic_pubkey("kash:snap:payer")
    snap_pda = derive_frozen_snapshot_pda(market_id, prog)
    mkt_pda = find_pda([b"market", struct.pack("<Q", market_id)], KASH_MAINNET_PROGRAM_ID)[0]
    inner = bytes([KASH_LONGTAIL_TAG_SNAPSHOT_MARKET_FROZEN]) + struct.pack("<Q", market_id) + b58decode(KASH_MAINNET_PROGRAM_ID)
    ix = Instruction(
        program_id=prog,
        keys=(
            AccountMeta(fee_payer, is_signer=True, is_writable=True),
            AccountMeta(snap_pda, is_signer=False, is_writable=True),
            AccountMeta(mkt_pda, is_signer=False, is_writable=False),
            AccountMeta(SYSTEM_PROGRAM_ID, is_signer=False, is_writable=False),
        ),
        data=prefix_monolith_ix_data("kash_longtail", inner) if use_monolith_prefix else inner,
    )
    return build_unsigned_transaction_v1(
        fee_payer=fee_payer,
        instructions=[ix],
        recent_blockhash=recent_blockhash,
        config=V1TxConfig(loaded_accounts_data_size_limit=DEFAULT_LOADED_ACCOUNTS_DATA_SIZE),
    )


def pack_toro_init_protocol_config_v1(
    upgrade_authority: Optional[str] = None,
    protocol_program_id: Optional[str] = None,
    use_monolith_prefix: bool = True,
    recent_blockhash: str = DEFAULT_BLOCKHASH,
) -> UnsignedTransactionV1:
    """Pack monolith 0x07 tag 0 init_protocol_config (2B payload, 6 accounts with canonical ProgramData [5])."""
    prog = get_kash_protocol_program_id(protocol_program_id)
    auth = upgrade_authority or deterministic_pubkey("kash:toro:upgrade_auth")
    proto_cfg = derive_protocol_config_pda(prog)
    event_auth = find_pda([b"__event_authority"], prog)[0]
    prog_data = derive_program_data_pda(prog)
    inner = bytes([TORO_TAG_INIT_PROTOCOL_CONFIG])
    ix = Instruction(
        program_id=prog,
        keys=(
            AccountMeta(auth, is_signer=True, is_writable=True),
            AccountMeta(proto_cfg, is_signer=False, is_writable=True),
            AccountMeta(SYSTEM_PROGRAM_ID, is_signer=False, is_writable=False),
            AccountMeta(event_auth, is_signer=False, is_writable=False),
            AccountMeta(prog, is_signer=False, is_writable=False),
            AccountMeta(prog_data, is_signer=False, is_writable=False),
        ),
        data=prefix_monolith_ix_data("toro_protocol", inner) if use_monolith_prefix else inner,
    )
    return build_unsigned_transaction_v1(
        fee_payer=auth,
        instructions=[ix],
        recent_blockhash=recent_blockhash,
        config=V1TxConfig(loaded_accounts_data_size_limit=DEFAULT_LOADED_ACCOUNTS_DATA_SIZE),
    )



def pack_lending_withdraw_reserves_v1(
    amount_usdc: int = 1_000_000,
    authority: Optional[str] = None,
    pool: Optional[str] = None,
    dest_usdc_ata: Optional[str] = None,
    protocol_program_id: Optional[str] = None,
    use_monolith_prefix: bool = True,
    recent_blockhash: str = DEFAULT_BLOCKHASH,
) -> UnsignedTransactionV1:
    """Pack monolith 0x03 tag 18 WITHDRAW_RESERVES (10B payload, 7 accounts with mandatory ProtocolConfig [6] & lend_usdc)."""
    prog = get_kash_protocol_program_id(protocol_program_id)
    auth = authority or deterministic_pubkey("kash:lending:authority")
    pool_pk = pool or deterministic_pubkey("kash:lending:pool")
    dest_pk = dest_usdc_ata or deterministic_pubkey("kash:lending:dest_usdc")
    usdc_vault = (
        derive_lending_usdc_vault_pda(pool_pk, prog)
        if use_monolith_prefix
        else find_pda([b"usdc_vault", b58decode(pool_pk)], prog)[0]
    )
    keys: List[AccountMeta] = [
        AccountMeta(auth, is_signer=True, is_writable=False),
        AccountMeta(pool_pk, is_signer=False, is_writable=True),
        AccountMeta(usdc_vault, is_signer=False, is_writable=True),
        AccountMeta(dest_pk, is_signer=False, is_writable=True),
        AccountMeta(USDC_MINT, is_signer=False, is_writable=False),
        AccountMeta(TOKEN_PROGRAM_ID, is_signer=False, is_writable=False),
    ]
    if use_monolith_prefix:
        keys.append(AccountMeta(derive_protocol_config_pda(prog), is_signer=False, is_writable=False))
    inner = struct.pack("<BQ", KASH_LENDING_TAG_WITHDRAW_RESERVES, amount_usdc)
    ix = Instruction(
        program_id=prog,
        keys=tuple(keys),
        data=prefix_monolith_ix_data("kash_lending", inner) if use_monolith_prefix else inner,
    )
    return build_unsigned_transaction_v1(
        fee_payer=auth,
        instructions=[ix],
        recent_blockhash=recent_blockhash,
        config=V1TxConfig(loaded_accounts_data_size_limit=DEFAULT_LOADED_ACCOUNTS_DATA_SIZE),
    )


# ===========================================================================
# 0.1.4 Full 0-byte Parity Instruction Builders (0x01..0x06 + Orca Whirlpools)
# ===========================================================================


def build_kash_wrap_from_buy_ix(
    *,
    trader: str,
    market_id: int,
    outcome: int,
    amount_usdc: int,
    min_tokens_out_wad: int = 1,
    deadline: int = DEFAULT_DEADLINE,
    min_ksh_out: int = 1,
    transfer_fee_bps: int = 0,
    program_id: Optional[str] = None,
    kash_program_id: str = KASH_MAINNET_PROGRAM_ID,
    usdc_mint: str = USDC_MINT,
) -> Instruction:
    """Build unsigned 0x01 WrapFromBuy (ix 1): 50B inner wire payload, 13 accounts."""
    prog = get_kash_protocol_program_id(program_id)
    vault = derive_wrap_vault_pda(market_id, outcome, transfer_fee_bps, prog)
    ksh_mint = derive_wrap_ksh_mint_pda(market_id, outcome, transfer_fee_bps, prog)
    kash_config = derive_kash_config_pda(kash_program_id)
    kash_market = derive_kash_market_pda(market_id, kash_program_id)
    kash_collateral = derive_kash_collateral_pda(market_id, kash_program_id)
    vault_pos = derive_kash_position_pda(kash_market, vault, outcome, kash_program_id)
    kash_event_auth = derive_kash_event_authority_pda(kash_program_id)
    trader_usdc_ata = derive_ata(usdc_mint, trader, TOKEN_PROGRAM_ID)
    trader_ksh_ata = derive_ata(ksh_mint, trader, TOKEN_2022_PROGRAM_ID)

    keys = (
        AccountMeta(trader, is_signer=True, is_writable=True),
        AccountMeta(vault, is_signer=False, is_writable=True),
        AccountMeta(ksh_mint, is_signer=False, is_writable=True),
        AccountMeta(trader_usdc_ata, is_signer=False, is_writable=True),
        AccountMeta(trader_ksh_ata, is_signer=False, is_writable=True),
        AccountMeta(kash_config, is_signer=False, is_writable=False),
        AccountMeta(kash_market, is_signer=False, is_writable=True),
        AccountMeta(kash_collateral, is_signer=False, is_writable=True),
        AccountMeta(vault_pos, is_signer=False, is_writable=True),
        AccountMeta(kash_event_auth, is_signer=False, is_writable=False),
        AccountMeta(kash_program_id, is_signer=False, is_writable=False),
        AccountMeta(TOKEN_2022_PROGRAM_ID, is_signer=False, is_writable=False),
        AccountMeta(TOKEN_PROGRAM_ID, is_signer=False, is_writable=False),
    )
    data = (
        _enc_u8(KASH_WRAP_TAG_WRAP_FROM_BUY)
        + _enc_u64(market_id)
        + _enc_u8(outcome)
        + _enc_u64(amount_usdc)
        + _enc_u128(min_tokens_out_wad)
        + _enc_i64(deadline)
        + _enc_u64(min_ksh_out)
    )
    return Instruction(program_id=prog, keys=keys, data=data)


def build_kash_wrap_unwrap_and_sell_ix(
    *,
    owner: str,
    market_id: int,
    outcome: int,
    shares_in: int,
    min_usdc_out: int = 0,
    deadline: int = DEFAULT_DEADLINE,
    transfer_fee_bps: int = 0,
    program_id: Optional[str] = None,
    kash_program_id: str = KASH_MAINNET_PROGRAM_ID,
    usdc_mint: str = USDC_MINT,
) -> Instruction:
    """Build unsigned 0x01 UnwrapAndSell (ix 4): 34B inner wire payload, 13 accounts."""
    prog = get_kash_protocol_program_id(program_id)
    vault = derive_wrap_vault_pda(market_id, outcome, transfer_fee_bps, prog)
    ksh_mint = derive_wrap_ksh_mint_pda(market_id, outcome, transfer_fee_bps, prog)
    kash_config = derive_kash_config_pda(kash_program_id)
    kash_market = derive_kash_market_pda(market_id, kash_program_id)
    kash_collateral = derive_kash_collateral_pda(market_id, kash_program_id)
    vault_pos = derive_kash_position_pda(kash_market, vault, outcome, kash_program_id)
    kash_event_auth = derive_kash_event_authority_pda(kash_program_id)
    owner_usdc_ata = derive_ata(usdc_mint, owner, TOKEN_PROGRAM_ID)
    owner_ksh_ata = derive_ata(ksh_mint, owner, TOKEN_2022_PROGRAM_ID)

    keys = (
        AccountMeta(owner, is_signer=True, is_writable=True),
        AccountMeta(vault, is_signer=False, is_writable=True),
        AccountMeta(ksh_mint, is_signer=False, is_writable=True),
        AccountMeta(owner_ksh_ata, is_signer=False, is_writable=True),
        AccountMeta(owner_usdc_ata, is_signer=False, is_writable=True),
        AccountMeta(kash_config, is_signer=False, is_writable=False),
        AccountMeta(kash_market, is_signer=False, is_writable=True),
        AccountMeta(kash_collateral, is_signer=False, is_writable=True),
        AccountMeta(vault_pos, is_signer=False, is_writable=True),
        AccountMeta(kash_event_auth, is_signer=False, is_writable=False),
        AccountMeta(kash_program_id, is_signer=False, is_writable=False),
        AccountMeta(TOKEN_2022_PROGRAM_ID, is_signer=False, is_writable=False),
        AccountMeta(TOKEN_PROGRAM_ID, is_signer=False, is_writable=False),
    )
    data = (
        _enc_u8(KASH_WRAP_TAG_UNWRAP_AND_SELL)
        + _enc_u64(market_id)
        + _enc_u8(outcome)
        + _enc_u64(shares_in)
        + _enc_u64(min_usdc_out)
        + _enc_i64(deadline)
    )
    return Instruction(program_id=prog, keys=keys, data=data)


def build_kash_tranche_split_ix(
    *,
    user: str,
    market_id: int,
    outcome: int,
    senior_cap_per_unit_wad: int = WAD_ONE,
    assets_in_usdc: int = 1_000_000,
    min_units_out: int = 1,
    deadline: int = DEFAULT_DEADLINE,
    ksh_mint: str = SYSTEM_PROGRAM_ID,
    user_usdc_ata: Optional[str] = None,
    user_senior_ata: Optional[str] = None,
    user_junior_ata: Optional[str] = None,
    program_id: Optional[str] = None,
    kash_program_id: str = KASH_MAINNET_PROGRAM_ID,
    usdc_mint: str = USDC_MINT,
) -> Instruction:
    """Build unsigned 0x02 DepositUsdcTranche / SplitTranche (ix 1): 25B inner payload, 15 accounts."""
    prog = get_kash_protocol_program_id(program_id)
    tranche_vault = derive_tranche_vault_pda(market_id, outcome, senior_cap_per_unit_wad, ksh_mint, prog)
    senior_mint = derive_tranche_senior_mint_pda(tranche_vault, prog)
    junior_mint = derive_tranche_junior_mint_pda(tranche_vault, prog)
    kash_config = derive_kash_config_pda(kash_program_id)
    kash_market = derive_kash_market_pda(market_id, kash_program_id)
    kash_collateral = derive_kash_collateral_pda(market_id, kash_program_id)
    vault_pos = derive_kash_position_pda(kash_market, tranche_vault, outcome, kash_program_id)
    kash_event_auth = derive_kash_event_authority_pda(kash_program_id)
    u_usdc = user_usdc_ata or derive_ata(usdc_mint, user, TOKEN_PROGRAM_ID)
    u_senior = user_senior_ata or derive_ata(senior_mint, user, TOKEN_2022_PROGRAM_ID)
    u_junior = user_junior_ata or derive_ata(junior_mint, user, TOKEN_2022_PROGRAM_ID)

    keys = (
        AccountMeta(user, is_signer=True, is_writable=True),
        AccountMeta(u_usdc, is_signer=False, is_writable=True),
        AccountMeta(tranche_vault, is_signer=False, is_writable=True),
        AccountMeta(senior_mint, is_signer=False, is_writable=True),
        AccountMeta(junior_mint, is_signer=False, is_writable=True),
        AccountMeta(u_senior, is_signer=False, is_writable=True),
        AccountMeta(u_junior, is_signer=False, is_writable=True),
        AccountMeta(kash_config, is_signer=False, is_writable=False),
        AccountMeta(kash_market, is_signer=False, is_writable=True),
        AccountMeta(kash_collateral, is_signer=False, is_writable=True),
        AccountMeta(vault_pos, is_signer=False, is_writable=True),
        AccountMeta(TOKEN_PROGRAM_ID, is_signer=False, is_writable=False),
        AccountMeta(TOKEN_2022_PROGRAM_ID, is_signer=False, is_writable=False),
        AccountMeta(kash_event_auth, is_signer=False, is_writable=False),
        AccountMeta(kash_program_id, is_signer=False, is_writable=False),
    )
    data = (
        _enc_u8(KASH_TRANCHE_TAG_SPLIT)
        + _enc_u64(assets_in_usdc)
        + _enc_u64(min_units_out)
        + _enc_i64(deadline)
    )
    return Instruction(program_id=prog, keys=keys, data=data)


def build_kash_tranche_merge_ix(
    *,
    user: str,
    market_id: int,
    outcome: int,
    units: int,
    exit_mode: int = 1,
    min_usdc_out: int = 0,
    deadline: Optional[int] = None,
    senior_cap_per_unit_wad: int = WAD_ONE,
    program_id: Optional[str] = None,
    kash_program_id: str = KASH_MAINNET_PROGRAM_ID,
) -> Instruction:
    """Build unsigned 0x02 MergeTranche (ix 4): 26B inner payload, 15 accounts (exit_mode=1) or 12 accounts (exit_mode=0)."""
    if exit_mode not in (0, 1):
        raise ValueError(f"exit_mode must be 0 or 1, got {exit_mode}")
    prog = get_kash_protocol_program_id(program_id)
    vault = derive_tranche_vault_pda(market_id, outcome, senior_cap_per_unit_wad, SYSTEM_PROGRAM_ID, prog)
    senior_mint = derive_tranche_senior_mint_pda(vault, prog)
    junior_mint = derive_tranche_junior_mint_pda(vault, prog)
    kash_market = derive_kash_market_pda(market_id, kash_program_id)
    kash_collateral = derive_kash_collateral_pda(market_id, kash_program_id)
    vault_pos = derive_kash_position_pda(kash_market, vault, outcome, kash_program_id)
    user_pos = derive_kash_position_pda(kash_market, user, outcome, kash_program_id)
    user_senior = derive_ata(senior_mint, user, TOKEN_2022_PROGRAM_ID)
    user_junior = derive_ata(junior_mint, user, TOKEN_2022_PROGRAM_ID)
    user_usdc = derive_ata(USDC_MINT, user, TOKEN_PROGRAM_ID)
    event_auth = derive_kash_event_authority_pda(kash_program_id)

    keys: List[AccountMeta] = [
        AccountMeta(user, is_signer=True, is_writable=True),
        AccountMeta(vault, is_signer=False, is_writable=True),
        AccountMeta(senior_mint, is_signer=False, is_writable=True),
        AccountMeta(junior_mint, is_signer=False, is_writable=True),
        AccountMeta(user_senior, is_signer=False, is_writable=True),
        AccountMeta(user_junior, is_signer=False, is_writable=True),
        AccountMeta(kash_market, is_signer=False, is_writable=(exit_mode == 1)),
        AccountMeta(TOKEN_2022_PROGRAM_ID, is_signer=False, is_writable=False),
    ]
    if exit_mode == 1:
        keys.extend(
            [
                AccountMeta(KASH_MAINNET_CONFIG, is_signer=False, is_writable=False),
                AccountMeta(kash_collateral, is_signer=False, is_writable=True),
                AccountMeta(vault_pos, is_signer=False, is_writable=True),
                AccountMeta(user_usdc, is_signer=False, is_writable=True),
                AccountMeta(TOKEN_PROGRAM_ID, is_signer=False, is_writable=False),
                AccountMeta(event_auth, is_signer=False, is_writable=False),
                AccountMeta(kash_program_id, is_signer=False, is_writable=False),
            ]
        )
    else:
        keys.extend(
            [
                AccountMeta(vault_pos, is_signer=False, is_writable=True),
                AccountMeta(user_pos, is_signer=False, is_writable=True),
                AccountMeta(event_auth, is_signer=False, is_writable=False),
                AccountMeta(kash_program_id, is_signer=False, is_writable=False),
            ]
        )

    eff_deadline = deadline if deadline is not None else int(time.time()) + 1800
    data = (
        _enc_u8(KASH_TRANCHE_TAG_MERGE)
        + _enc_u64(units)
        + _enc_u8(exit_mode)
        + _enc_u64(min_usdc_out)
        + _enc_i64(eff_deadline)
    )
    return Instruction(program_id=prog, keys=tuple(keys), data=data)


def build_kash_tranche_mint_kset_ix(
    *,
    user: str,
    market_id: int,
    num_outcomes: int,
    usdc_per_outcome: Optional[Sequence[int]] = None,
    max_total_usdc: Optional[int] = None,
    min_kset_out: int = 1,
    deadline: int = DEFAULT_DEADLINE,
    max_excess_bps: int = 100,
    backing_kind: int = 0,
    ksh_transfer_fee_bps: int = 0,
    user_usdc_ata: Optional[str] = None,
    user_kset_ata: Optional[str] = None,
    program_id: Optional[str] = None,
    kash_program_id: str = KASH_MAINNET_PROGRAM_ID,
    usdc_mint: str = USDC_MINT,
) -> Instruction:
    """Build unsigned 0x02 MintKsetFromUsdc (ix 11): (20 + 8*n)B inner payload, (12 + n) accounts."""
    prog = get_kash_protocol_program_id(program_id)
    kset_vault = derive_kset_vault_pda(market_id, backing_kind, ksh_transfer_fee_bps, prog)
    kset_mint = derive_kset_mint_pda(kset_vault, prog)
    kash_config = derive_kash_config_pda(kash_program_id)
    kash_market = derive_kash_market_pda(market_id, kash_program_id)
    kash_collateral = derive_kash_collateral_pda(market_id, kash_program_id)
    kash_event_auth = derive_kash_event_authority_pda(kash_program_id)
    u_usdc = user_usdc_ata or derive_ata(usdc_mint, user, TOKEN_PROGRAM_ID)
    u_kset = user_kset_ata or derive_ata(kset_mint, user, TOKEN_2022_PROGRAM_ID)

    keys: List[AccountMeta] = [
        AccountMeta(user, is_signer=True, is_writable=True),
        AccountMeta(u_usdc, is_signer=False, is_writable=True),
        AccountMeta(kset_vault, is_signer=False, is_writable=True),
        AccountMeta(kset_mint, is_signer=False, is_writable=True),
        AccountMeta(u_kset, is_signer=False, is_writable=True),
        AccountMeta(kash_config, is_signer=False, is_writable=False),
        AccountMeta(kash_market, is_signer=False, is_writable=True),
        AccountMeta(kash_collateral, is_signer=False, is_writable=True),
        AccountMeta(TOKEN_PROGRAM_ID, is_signer=False, is_writable=False),
        AccountMeta(TOKEN_2022_PROGRAM_ID, is_signer=False, is_writable=False),
        AccountMeta(kash_event_auth, is_signer=False, is_writable=False),
        AccountMeta(kash_program_id, is_signer=False, is_writable=False),
    ]
    for o in range(num_outcomes):
        pos = derive_kash_position_pda(kash_market, kset_vault, o, kash_program_id)
        keys.append(AccountMeta(pos, is_signer=False, is_writable=True))

    if usdc_per_outcome is not None:
        if len(usdc_per_outcome) != num_outcomes:
            raise ValueError(f"usdc_per_outcome length ({len(usdc_per_outcome)}) must equal num_outcomes ({num_outcomes})")
        per_leg = [int(u) for u in usdc_per_outcome]
    else:
        n = max(1, num_outcomes)
        total = max_total_usdc if max_total_usdc is not None else n * 1_000_000
        base = total // n
        rem = total - base * n
        per_leg = [max(1, base + (rem if i == 0 else 0)) for i in range(num_outcomes)]

    data = bytearray()
    data.extend(_enc_u8(KASH_TRANCHE_TAG_MINT_KSET))
    data.extend(_enc_u64(min_kset_out))
    data.extend(_enc_i64(deadline))
    data.extend(_enc_u16(max_excess_bps))
    data.extend(_enc_u8(num_outcomes))
    for u in per_leg:
        data.extend(_enc_u64(u))
    return Instruction(program_id=prog, keys=tuple(keys), data=bytes(data))


def build_kash_tranche_redeem_kset_ix(
    *,
    user: str,
    market_id: int,
    num_outcomes: int,
    units: int,
    exit_mode: int = 1,
    min_total_usdc_out: int = 0,
    deadline: Optional[int] = None,
    program_id: Optional[str] = None,
    kash_program_id: str = KASH_MAINNET_PROGRAM_ID,
) -> Instruction:
    """Build unsigned 0x02 RedeemKsetPreFreeze (ix 13): 26B inner payload, 12 + n accts (exit_mode=1) or 8 + 2*n accts (exit_mode=0)."""
    if exit_mode not in (0, 1):
        raise ValueError(f"exit_mode must be 0 or 1, got {exit_mode}")
    prog = get_kash_protocol_program_id(program_id)
    vault = derive_kset_vault_pda(market_id, 0, 0, prog)
    kset_mint = derive_kset_mint_pda(vault, prog)
    kash_market = derive_kash_market_pda(market_id, kash_program_id)
    kash_collateral = derive_kash_collateral_pda(market_id, kash_program_id)
    event_auth = derive_kash_event_authority_pda(kash_program_id)
    user_kset = derive_ata(kset_mint, user, TOKEN_2022_PROGRAM_ID)
    user_usdc = derive_ata(USDC_MINT, user, TOKEN_PROGRAM_ID)

    keys: List[AccountMeta] = [
        AccountMeta(user, is_signer=True, is_writable=True),
        AccountMeta(vault, is_signer=False, is_writable=True),
        AccountMeta(kset_mint, is_signer=False, is_writable=True),
        AccountMeta(user_kset, is_signer=False, is_writable=True),
        AccountMeta(kash_market, is_signer=False, is_writable=(exit_mode == 1)),
        AccountMeta(TOKEN_2022_PROGRAM_ID, is_signer=False, is_writable=False),
    ]
    if exit_mode == 1:
        keys.extend(
            [
                AccountMeta(KASH_MAINNET_CONFIG, is_signer=False, is_writable=False),
                AccountMeta(kash_collateral, is_signer=False, is_writable=True),
                AccountMeta(user_usdc, is_signer=False, is_writable=True),
                AccountMeta(TOKEN_PROGRAM_ID, is_signer=False, is_writable=False),
                AccountMeta(event_auth, is_signer=False, is_writable=False),
                AccountMeta(kash_program_id, is_signer=False, is_writable=False),
            ]
        )
        for i in range(num_outcomes):
            vault_pos = derive_kash_position_pda(kash_market, vault, i, kash_program_id)
            keys.append(AccountMeta(vault_pos, is_signer=False, is_writable=True))
    else:
        keys.extend(
            [
                AccountMeta(event_auth, is_signer=False, is_writable=False),
                AccountMeta(kash_program_id, is_signer=False, is_writable=False),
            ]
        )
        for i in range(num_outcomes):
            vault_pos = derive_kash_position_pda(kash_market, vault, i, kash_program_id)
            user_pos = derive_kash_position_pda(kash_market, user, i, kash_program_id)
            keys.append(AccountMeta(vault_pos, is_signer=False, is_writable=True))
            keys.append(AccountMeta(user_pos, is_signer=False, is_writable=True))

    eff_deadline = deadline if deadline is not None else int(time.time()) + 1800
    data = (
        _enc_u8(KASH_TRANCHE_TAG_REDEEM_KSET)
        + _enc_u64(units)
        + _enc_u8(exit_mode)
        + _enc_u64(min_total_usdc_out)
        + _enc_i64(eff_deadline)
    )
    return Instruction(program_id=prog, keys=tuple(keys), data=data)


def build_kash_lending_init_pool_ix(
    *,
    payer: str,
    market_id: int,
    collateral_mint: str,
    collateral_vault_source: str,
    collateral_class: int = 1,
    outcome: int = 0,
    base_rate_bps: int = 200,
    slope_rate_bps: int = 1_500,
    max_utilization_bps: int = 9_000,
    base_max_ltv_bps: int = 9_000,
    liquidation_threshold_bps: int = 9_500,
    liquidation_bonus_bps: int = 300,
    flash_fee_bps: int = 9,
    freeze_buffer_secs: int = 0,
    ramp_duration_secs: int = 0,
    senior_cap_wad: int = 0,
    collateral_token_program: str = TOKEN_2022_PROGRAM_ID,
    program_id: Optional[str] = None,
    kash_program_id: str = KASH_MAINNET_PROGRAM_ID,
    monolith: bool = True,
) -> Instruction:
    """Build unsigned 0x03 InitPool (ix 0): 49B inner payload, exact 15 accounts including [14] ProtocolConfig."""
    prog = get_kash_protocol_program_id(program_id)
    pool = derive_lending_pool_pda(market_id, collateral_mint, prog)
    usdc_vault = derive_lending_usdc_vault_pda(pool, prog, monolith=monolith)
    coll_vault = derive_lending_coll_vault_pda(pool, prog)
    protocol_config = derive_protocol_config_pda(prog)
    kash_market = derive_kash_market_pda(market_id, kash_program_id)
    kash_collateral = derive_kash_collateral_pda(market_id, kash_program_id)

    keys = (
        AccountMeta(payer, is_signer=True, is_writable=True),
        AccountMeta(pool, is_signer=False, is_writable=True),
        AccountMeta(kash_market, is_signer=False, is_writable=False),
        AccountMeta(KASH_MAINNET_CONFIG, is_signer=False, is_writable=False),
        AccountMeta(kash_program_id, is_signer=False, is_writable=False),
        AccountMeta(USDC_MINT, is_signer=False, is_writable=False),
        AccountMeta(usdc_vault, is_signer=False, is_writable=True),
        AccountMeta(collateral_mint, is_signer=False, is_writable=False),
        AccountMeta(coll_vault, is_signer=False, is_writable=True),
        AccountMeta(TOKEN_PROGRAM_ID, is_signer=False, is_writable=False),
        AccountMeta(collateral_token_program, is_signer=False, is_writable=False),
        AccountMeta(SYSTEM_PROGRAM_ID, is_signer=False, is_writable=False),
        AccountMeta(kash_collateral, is_signer=False, is_writable=False),
        AccountMeta(collateral_vault_source, is_signer=False, is_writable=False),
        AccountMeta(protocol_config, is_signer=False, is_writable=False),
    )
    data = (
        _enc_u8(KASH_LENDING_TAG_INIT_POOL)
        + _enc_u64(market_id)
        + _enc_u8(collateral_class)
        + _enc_u8(outcome)
        + _enc_u16(base_rate_bps)
        + _enc_u16(slope_rate_bps)
        + _enc_u16(max_utilization_bps)
        + _enc_u16(base_max_ltv_bps)
        + _enc_u16(liquidation_threshold_bps)
        + _enc_u16(liquidation_bonus_bps)
        + _enc_u16(flash_fee_bps)
        + _enc_u32(freeze_buffer_secs)
        + _enc_u32(ramp_duration_secs)
        + _enc_u128(senior_cap_wad)
    )
    return Instruction(program_id=prog, keys=keys, data=data)


def build_kash_lending_init_lender_pos_ix(
    *,
    payer: str,
    market_id: int,
    collateral_mint: str,
    owner: Optional[str] = None,
    program_id: Optional[str] = None,
    monolith: bool = True,
) -> Instruction:
    """Build unsigned 0x03 InitLenderPosition (ix 3): 1B tag, 5 accounts."""
    _ = monolith
    prog = get_kash_protocol_program_id(program_id)
    eff_owner = owner or payer
    pool = derive_lending_pool_pda(market_id, collateral_mint, prog)
    lender_pos = derive_lending_lender_pos_pda(pool, eff_owner, prog)
    keys = (
        AccountMeta(payer, is_signer=True, is_writable=True),
        AccountMeta(eff_owner, is_signer=True, is_writable=False),
        AccountMeta(pool, is_signer=False, is_writable=False),
        AccountMeta(lender_pos, is_signer=False, is_writable=True),
        AccountMeta(SYSTEM_PROGRAM_ID, is_signer=False, is_writable=False),
    )
    return Instruction(program_id=prog, keys=keys, data=_enc_u8(KASH_LENDING_TAG_INIT_LENDER_POSITION))


def build_kash_lending_deposit_usdc_ix(
    *,
    owner: str,
    market_id: int,
    collateral_mint: str,
    amount_usdc: int,
    owner_usdc_ata: Optional[str] = None,
    program_id: Optional[str] = None,
    monolith: bool = True,
) -> Instruction:
    """Build unsigned 0x03 DepositUsdc (ix 4): 9B payload [4, amount:u64le], 7 accounts."""
    prog = get_kash_protocol_program_id(program_id)
    pool = derive_lending_pool_pda(market_id, collateral_mint, prog)
    lender_pos = derive_lending_lender_pos_pda(pool, owner, prog)
    usdc_vault = derive_lending_usdc_vault_pda(pool, prog, monolith=monolith)
    owner_usdc = owner_usdc_ata or derive_ata(USDC_MINT, owner, TOKEN_PROGRAM_ID)
    keys = (
        AccountMeta(owner, is_signer=True, is_writable=False),
        AccountMeta(pool, is_signer=False, is_writable=True),
        AccountMeta(lender_pos, is_signer=False, is_writable=True),
        AccountMeta(usdc_vault, is_signer=False, is_writable=True),
        AccountMeta(owner_usdc, is_signer=False, is_writable=True),
        AccountMeta(USDC_MINT, is_signer=False, is_writable=False),
        AccountMeta(TOKEN_PROGRAM_ID, is_signer=False, is_writable=False),
    )
    data = _enc_u8(KASH_LENDING_TAG_DEPOSIT_USDC) + _enc_u64(amount_usdc)
    return Instruction(program_id=prog, keys=keys, data=data)


def build_kash_lending_borrow_usdc_ix(
    *,
    owner: str,
    market_id: int,
    collateral_mint: str,
    collateral_vault_source: str,
    amount_usdc: int,
    owner_usdc_ata: Optional[str] = None,
    program_id: Optional[str] = None,
    kash_program_id: str = KASH_MAINNET_PROGRAM_ID,
    monolith: bool = True,
) -> Instruction:
    """Build unsigned 0x03 BorrowUsdc (ix 9): 9B payload [9, amount:u64le], 11 accounts."""
    prog = get_kash_protocol_program_id(program_id)
    pool = derive_lending_pool_pda(market_id, collateral_mint, prog)
    obligation = derive_lending_obligation_pda(pool, owner, prog)
    usdc_vault = derive_lending_usdc_vault_pda(pool, prog, monolith=monolith)
    kash_market = derive_kash_market_pda(market_id, kash_program_id)
    owner_usdc = owner_usdc_ata or derive_ata(USDC_MINT, owner, TOKEN_PROGRAM_ID)
    keys = (
        AccountMeta(owner, is_signer=True, is_writable=False),
        AccountMeta(pool, is_signer=False, is_writable=True),
        AccountMeta(obligation, is_signer=False, is_writable=True),
        AccountMeta(usdc_vault, is_signer=False, is_writable=True),
        AccountMeta(owner_usdc, is_signer=False, is_writable=True),
        AccountMeta(USDC_MINT, is_signer=False, is_writable=False),
        AccountMeta(TOKEN_PROGRAM_ID, is_signer=False, is_writable=False),
        AccountMeta(KASH_MAINNET_CONFIG, is_signer=False, is_writable=False),
        AccountMeta(kash_market, is_signer=False, is_writable=False),
        AccountMeta(collateral_vault_source, is_signer=False, is_writable=False),
        AccountMeta(collateral_mint, is_signer=False, is_writable=False),
    )
    data = _enc_u8(KASH_LENDING_TAG_BORROW_USDC) + _enc_u64(amount_usdc)
    return Instruction(program_id=prog, keys=keys, data=data)


def build_kash_lending_repay_usdc_ix(
    *,
    payer: str,
    market_id: int,
    collateral_mint: str,
    amount_usdc: int,
    borrower: Optional[str] = None,
    payer_usdc_ata: Optional[str] = None,
    program_id: Optional[str] = None,
    monolith: bool = True,
) -> Instruction:
    """Build unsigned 0x03 RepayUsdc (ix 10): 9B payload [10, amount:u64le], 7 accounts."""
    prog = get_kash_protocol_program_id(program_id)
    eff_borrower = borrower or payer
    pool = derive_lending_pool_pda(market_id, collateral_mint, prog)
    obligation = derive_lending_obligation_pda(pool, eff_borrower, prog)
    usdc_vault = derive_lending_usdc_vault_pda(pool, prog, monolith=monolith)
    payer_usdc = payer_usdc_ata or derive_ata(USDC_MINT, payer, TOKEN_PROGRAM_ID)
    keys = (
        AccountMeta(payer, is_signer=True, is_writable=False),
        AccountMeta(pool, is_signer=False, is_writable=True),
        AccountMeta(obligation, is_signer=False, is_writable=True),
        AccountMeta(usdc_vault, is_signer=False, is_writable=True),
        AccountMeta(payer_usdc, is_signer=False, is_writable=True),
        AccountMeta(USDC_MINT, is_signer=False, is_writable=False),
        AccountMeta(TOKEN_PROGRAM_ID, is_signer=False, is_writable=False),
    )
    data = _enc_u8(KASH_LENDING_TAG_REPAY_USDC) + _enc_u64(amount_usdc)
    return Instruction(program_id=prog, keys=keys, data=data)


def build_kash_lending_crank_liquidate_ix(
    *,
    keeper: str,
    borrower: str,
    market_id: int,
    collateral_mint: str,
    repay_usdc: int,
    outcome: int = 0,
    collateral_vault_source: Optional[str] = None,
    keeper_usdc_ata: Optional[str] = None,
    keeper_coll_ata: Optional[str] = None,
    usdc_token_program: str = TOKEN_PROGRAM_ID,
    collateral_token_program: str = TOKEN_2022_PROGRAM_ID,
    program_id: Optional[str] = None,
    kash_program_id: str = KASH_MAINNET_PROGRAM_ID,
    usdc_mint: str = USDC_MINT,
    monolith: Optional[bool] = None,
) -> Instruction:
    """Build unsigned 0x03 CrankLiquidate (ix 17): 9B payload [17, repay_usdc:u64le], 14 accounts."""
    prog = get_kash_protocol_program_id(program_id)
    is_monolith = monolith if monolith is not None else (prog == KASH_PROTOCOL_DEFAULT_PROGRAM_ID)
    pool = derive_lending_pool_pda(market_id, collateral_mint, prog)
    usdc_vault = derive_lending_usdc_vault_pda(pool, prog, monolith=is_monolith)
    coll_vault = derive_lending_coll_vault_pda(pool, prog)
    obligation = derive_lending_obligation_pda(pool, borrower, prog)
    kash_config = derive_kash_config_pda(kash_program_id)
    kash_market = derive_kash_market_pda(market_id, kash_program_id)
    coll_source = collateral_vault_source or derive_wrap_vault_pda(market_id, outcome, 0, prog)
    k_usdc = keeper_usdc_ata or derive_ata(usdc_mint, keeper, usdc_token_program)
    k_coll = keeper_coll_ata or derive_ata(collateral_mint, keeper, collateral_token_program)
    keys = (
        AccountMeta(keeper, is_signer=True, is_writable=True),
        AccountMeta(pool, is_signer=False, is_writable=True),
        AccountMeta(obligation, is_signer=False, is_writable=True),
        AccountMeta(usdc_vault, is_signer=False, is_writable=True),
        AccountMeta(k_usdc, is_signer=False, is_writable=True),
        AccountMeta(usdc_mint, is_signer=False, is_writable=False),
        AccountMeta(usdc_token_program, is_signer=False, is_writable=False),
        AccountMeta(coll_vault, is_signer=False, is_writable=True),
        AccountMeta(k_coll, is_signer=False, is_writable=True),
        AccountMeta(collateral_mint, is_signer=False, is_writable=False),
        AccountMeta(collateral_token_program, is_signer=False, is_writable=False),
        AccountMeta(kash_config, is_signer=False, is_writable=False),
        AccountMeta(kash_market, is_signer=False, is_writable=False),
        AccountMeta(coll_source, is_signer=False, is_writable=False),
    )
    data = _enc_u8(KASH_LENDING_TAG_CRANK_LIQUIDATE) + _enc_u64(repay_usdc)
    return Instruction(program_id=prog, keys=keys, data=data)


def build_kash_perp_init_market_ix(
    *,
    payer: str,
    market_id: int,
    outcome: int,
    authority: Optional[str] = None,
    index_mode: int = 0,
    aggro_preset: int = 1,
    fee_lever_mode: int = 1,
    min_reserve_wad: int = 10_000 * WAD_ONE,
    max_index_wad: int = WAD_ONE,
    max_leverage_bps: int = 200_000,
    max_oi_reserve_ratio_bps: int = 20_000,
    max_slot_move_bps: int = 50,
    max_mark_step_bps: int = 500,
    max_open_dev_bps: int = 500,
    dev_impact_mult_bps: int = 20_000,
    skew_impact_bps: int = 50,
    maint_margin_bps: int = 250,
    liq_bounty_bps: int = 50,
    max_funding_bps_per_day: int = 2_000,
    max_oi_utilization_bps: int = 8_500,
    protocol_fee_share_bps: int = 2_000,
    hedge_threshold_contracts: int = 1_000_000_000,
    program_id: Optional[str] = None,
    kash_program_id: str = KASH_MAINNET_PROGRAM_ID,
    monolith: bool = True,
) -> Instruction:
    """Build unsigned 0x04 InitPerpMarket (ix 0): 73B inner payload, exact 11 accounts."""
    prog = get_kash_protocol_program_id(program_id)
    eff_authority = authority or payer
    kash_market = derive_kash_market_pda(market_id, kash_program_id)
    perp_market = derive_perp_market_pda(kash_market, outcome, index_mode, prog, kash_program_id)
    usdc_vault = derive_perp_lp_vault_pda(perp_market, prog, monolith=monolith)
    lp_mint = derive_perp_lp_mint_pda(perp_market, prog)

    keys = (
        AccountMeta(payer, is_signer=True, is_writable=True),
        AccountMeta(eff_authority, is_signer=True, is_writable=False),
        AccountMeta(kash_market, is_signer=False, is_writable=False),
        AccountMeta(USDC_MINT, is_signer=False, is_writable=False),
        AccountMeta(perp_market, is_signer=False, is_writable=True),
        AccountMeta(usdc_vault, is_signer=False, is_writable=True),
        AccountMeta(lp_mint, is_signer=False, is_writable=True),
        AccountMeta(TOKEN_PROGRAM_ID, is_signer=False, is_writable=False),
        AccountMeta(TOKEN_2022_PROGRAM_ID, is_signer=False, is_writable=False),
        AccountMeta(SYSTEM_PROGRAM_ID, is_signer=False, is_writable=False),
        AccountMeta(KASH_MAINNET_CONFIG, is_signer=False, is_writable=False),
    )
    data = (
        _enc_u8(KASH_PERP_TAG_INIT_MARKET)
        + _enc_u8(outcome)
        + _enc_u8(index_mode)
        + _enc_u8(aggro_preset)
        + _enc_u8(fee_lever_mode)
        + _enc_u128(min_reserve_wad)
        + _enc_u128(max_index_wad)
        + _enc_u32(max_leverage_bps)
        + _enc_u32(max_oi_reserve_ratio_bps)
        + _enc_u16(max_slot_move_bps)
        + _enc_u16(max_mark_step_bps)
        + _enc_u16(max_open_dev_bps)
        + _enc_u16(dev_impact_mult_bps)
        + _enc_u16(skew_impact_bps)
        + _enc_u16(maint_margin_bps)
        + _enc_u16(liq_bounty_bps)
        + _enc_u16(max_funding_bps_per_day)
        + _enc_u16(max_oi_utilization_bps)
        + _enc_u16(protocol_fee_share_bps)
        + _enc_u64(hedge_threshold_contracts)
    )
    return Instruction(program_id=prog, keys=keys, data=data)


def build_kash_perp_open_position_ix(
    *,
    trader: str,
    market_id: int,
    outcome: int,
    side: str = "long",
    margin_usdc: int = 10_000_000,
    leverage_bps: int = 20_000,
    payer: Optional[str] = None,
    index_mode: int = 0,
    contracts: Optional[int] = None,
    limit_price_wad: Optional[int] = None,
    program_id: Optional[str] = None,
    kash_program_id: str = KASH_MAINNET_PROGRAM_ID,
    usdc_mint: str = USDC_MINT,
    monolith: Optional[bool] = None,
) -> Instruction:
    """Build unsigned 0x04 OpenPosition (ix 4): 34B inner payload, 11 accounts."""
    if side not in ("long", "short"):
        raise ValueError(f"side must be 'long' or 'short', got {side!r}")
    prog = get_kash_protocol_program_id(program_id)
    is_monolith = monolith if monolith is not None else (prog == KASH_PROTOCOL_DEFAULT_PROGRAM_ID)
    eff_payer = payer or trader
    kash_config = derive_kash_config_pda(kash_program_id)
    kash_market = derive_kash_market_pda(market_id, kash_program_id)
    perp_market = derive_perp_market_pda(kash_market, outcome, index_mode, prog, kash_program_id)
    usdc_vault = derive_perp_lp_vault_pda(perp_market, prog, monolith=is_monolith)
    position = derive_perp_position_pda(perp_market, trader, prog)
    trader_usdc_ata = derive_ata(usdc_mint, trader, TOKEN_PROGRAM_ID)

    eff_contracts = (
        contracts if contracts is not None else (margin_usdc * max(10_000, leverage_bps)) // 10_000
    )
    eff_limit = limit_price_wad if limit_price_wad is not None else (WAD_ONE if side == "long" else 0)

    keys = (
        AccountMeta(eff_payer, is_signer=True, is_writable=True),
        AccountMeta(trader, is_signer=True, is_writable=False),
        AccountMeta(perp_market, is_signer=False, is_writable=True),
        AccountMeta(kash_market, is_signer=False, is_writable=False),
        AccountMeta(position, is_signer=False, is_writable=True),
        AccountMeta(usdc_mint, is_signer=False, is_writable=False),
        AccountMeta(usdc_vault, is_signer=False, is_writable=True),
        AccountMeta(trader_usdc_ata, is_signer=False, is_writable=True),
        AccountMeta(TOKEN_PROGRAM_ID, is_signer=False, is_writable=False),
        AccountMeta(SYSTEM_PROGRAM_ID, is_signer=False, is_writable=False),
        AccountMeta(kash_config, is_signer=False, is_writable=False),
    )
    data = (
        _enc_u8(KASH_PERP_TAG_OPEN_POSITION)
        + _enc_u8(0 if side == "long" else 1)
        + _enc_u64(margin_usdc)
        + _enc_u64(eff_contracts)
        + _enc_u128(eff_limit)
    )
    return Instruction(program_id=prog, keys=keys, data=data)


def build_kash_pol_init_ix(
    *,
    payer: str,
    coin_id: int = 1,
    initial_supply: int = 1_000_000_000_000_000,
    decimals: int = 6,
    transfer_fee_bps: int = 20,
    max_fee: Optional[int] = None,
    withdraw_withheld_authority: Optional[str] = None,
    program_id: Optional[str] = None,
) -> Instruction:
    """Build unsigned 0x05 InitRenouncedPolCoin (ix 26): 28B inner payload, 6 accounts."""
    prog = get_kash_protocol_program_id(program_id)
    eff_max_fee = max_fee if max_fee is not None else ((1 << 64) - 1 if transfer_fee_bps > 0 else 0)
    withdraw_auth = withdraw_withheld_authority or payer
    pol_mint = derive_pol_coin_mint_pda(payer, coin_id, prog)
    pol_vault = derive_pol_coin_vault_pda(pol_mint, prog)

    keys = (
        AccountMeta(payer, is_signer=True, is_writable=True),
        AccountMeta(pol_mint, is_signer=False, is_writable=True),
        AccountMeta(pol_vault, is_signer=False, is_writable=True),
        AccountMeta(withdraw_auth, is_signer=False, is_writable=False),
        AccountMeta(TOKEN_2022_PROGRAM_ID, is_signer=False, is_writable=False),
        AccountMeta(SYSTEM_PROGRAM_ID, is_signer=False, is_writable=False),
    )
    data = (
        _enc_u8(KASH_BRIDGE_TAG_INIT_RENOUNCED_POL_COIN)
        + _enc_u64(coin_id)
        + _enc_u8(decimals)
        + _enc_u16(transfer_fee_bps)
        + _enc_u64(eff_max_fee)
        + _enc_u64(initial_supply)
    )
    return Instruction(program_id=prog, keys=keys, data=data)


def build_kash_pol_transfer_ix(
    *,
    creator: str,
    coin_id: int = 1,
    amount: int = 500_000_000_000,
    destination_token_account: str,
    program_id: Optional[str] = None,
) -> Instruction:
    """Build unsigned 0x05 TransferRenouncedPolCoin (ix 27): 17B inner payload, 5 accounts."""
    prog = get_kash_protocol_program_id(program_id)
    pol_mint = derive_pol_coin_mint_pda(creator, coin_id, prog)
    pol_vault = derive_pol_coin_vault_pda(pol_mint, prog)

    keys = (
        AccountMeta(creator, is_signer=True, is_writable=False),
        AccountMeta(pol_mint, is_signer=False, is_writable=False),
        AccountMeta(pol_vault, is_signer=False, is_writable=True),
        AccountMeta(destination_token_account, is_signer=False, is_writable=True),
        AccountMeta(TOKEN_2022_PROGRAM_ID, is_signer=False, is_writable=False),
    )
    data = _enc_u8(KASH_BRIDGE_TAG_TRANSFER_RENOUNCED_POL_COIN) + _enc_u64(coin_id) + _enc_u64(amount)
    return Instruction(program_id=prog, keys=keys, data=data)


def build_kash_basket_mint_ix(
    *,
    depositor: str,
    basket_id: int = 1,
    basket_units: int = 1_000_000,
    legs: Optional[Sequence[Mapping[str, Any]]] = None,
    max_ksh_in: Optional[Sequence[int]] = None,
    gross_in_override: Optional[Sequence[int]] = None,
    user_basket_ata: Optional[str] = None,
    program_id: Optional[str] = None,
) -> Instruction:
    """Build unsigned 0x06 BASKET_MINT (0x32): (9 + 8*k)B inner payload, (6 + 3*k) accounts.

    Defaults legs to all 12 real mainnet LIVE_BASKET_PUMP_LEGS (#1153..#1180).
    """
    prog = get_kash_protocol_program_id(program_id)
    if legs is None:
        from .registry import LIVE_BASKET_PUMP_LEGS

        resolved_legs: Sequence[Mapping[str, Any]] = LIVE_BASKET_PUMP_LEGS
    else:
        resolved_legs = legs

    basket_vault = derive_basket_vault_pda(basket_id, prog)
    basket_mint = derive_basket_mint_pda(basket_vault, prog)
    u_basket = user_basket_ata or derive_ata(basket_mint, depositor, TOKEN_2022_PROGRAM_ID)

    keys: List[AccountMeta] = [
        AccountMeta(depositor, is_signer=True, is_writable=False),
        AccountMeta(basket_vault, is_signer=False, is_writable=True),
        AccountMeta(basket_mint, is_signer=False, is_writable=True),
        AccountMeta(u_basket, is_signer=False, is_writable=True),
        AccountMeta(TOKEN_2022_PROGRAM_ID, is_signer=False, is_writable=False),
        AccountMeta(TOKEN_PROGRAM_ID, is_signer=False, is_writable=False),
    ]
    for leg in resolved_legs:
        leg_idx = int(leg["leg_idx"])
        ksh_mint = str(leg["ksh_mint"])
        tp = str(leg.get("ksh_token_program") or TOKEN_2022_PROGRAM_ID)
        user_ksh = str(leg.get("user_ksh") or derive_ata(ksh_mint, depositor, tp))
        custody = derive_basket_leg_pda(basket_vault, leg_idx, prog)
        keys.extend(
            [
                AccountMeta(ksh_mint, is_signer=False, is_writable=False),
                AccountMeta(user_ksh, is_signer=False, is_writable=True),
                AccountMeta(custody, is_signer=False, is_writable=True),
            ]
        )

    eff_max_in = (
        [int(x) for x in max_ksh_in]
        if max_ksh_in is not None
        else [basket_units * 2 for _ in resolved_legs]
    )
    data = bytearray()
    data.extend(_enc_u8(KASH_LONGTAIL_TAG_BASKET_MINT))
    data.extend(_enc_u64(basket_units))
    for m in eff_max_in:
        data.extend(_enc_u64(m))
    if gross_in_override is not None:
        for g in gross_in_override:
            data.extend(_enc_u64(int(g)))
    return Instruction(program_id=prog, keys=tuple(keys), data=bytes(data))


def build_kash_basket_redeem_ix(
    *,
    user: str,
    basket_id: int = 1,
    burn_units: int = 1_000_000,
    min_usdc_out: int = 0,
    unsettled_legs: Optional[Sequence[Mapping[str, Any]]] = None,
    user_basket_ata: Optional[str] = None,
    user_usdc_ata: Optional[str] = None,
    program_id: Optional[str] = None,
) -> Instruction:
    """Build unsigned 0x06 BASKET_BURN (0x33): 17B inner payload [0x33, burn_units:u64le, min_usdc_out:u64le], 9 + 3*k accounts."""
    prog = get_kash_protocol_program_id(program_id)
    if unsettled_legs is None:
        from .registry import LIVE_BASKET_PUMP_LEGS

        resolved_legs: Sequence[Mapping[str, Any]] = LIVE_BASKET_PUMP_LEGS
    else:
        resolved_legs = unsettled_legs

    vault = derive_basket_vault_pda(basket_id, prog)
    basket_mint = derive_basket_mint_pda(vault, prog)
    basket_usdc = derive_basket_usdc_pda(vault, prog)
    u_basket = user_basket_ata or derive_ata(basket_mint, user, TOKEN_2022_PROGRAM_ID)
    u_usdc = user_usdc_ata or derive_ata(USDC_MINT, user, TOKEN_PROGRAM_ID)

    keys: List[AccountMeta] = [
        AccountMeta(user, is_signer=True, is_writable=False),
        AccountMeta(vault, is_signer=False, is_writable=True),
        AccountMeta(basket_mint, is_signer=False, is_writable=True),
        AccountMeta(u_basket, is_signer=False, is_writable=True),
        AccountMeta(USDC_MINT, is_signer=False, is_writable=False),
        AccountMeta(basket_usdc, is_signer=False, is_writable=True),
        AccountMeta(u_usdc, is_signer=False, is_writable=True),
        AccountMeta(TOKEN_2022_PROGRAM_ID, is_signer=False, is_writable=False),
        AccountMeta(TOKEN_PROGRAM_ID, is_signer=False, is_writable=False),
    ]
    for leg in resolved_legs:
        leg_idx = int(leg["leg_idx"])
        ksh_mint = str(leg["ksh_mint"])
        user_ksh = str(leg.get("user_ksh") or derive_ata(ksh_mint, user, TOKEN_2022_PROGRAM_ID))
        custody = derive_basket_leg_pda(vault, leg_idx, prog)
        keys.extend(
            [
                AccountMeta(ksh_mint, is_signer=False, is_writable=False),
                AccountMeta(user_ksh, is_signer=False, is_writable=True),
                AccountMeta(custody, is_signer=False, is_writable=True),
            ]
        )

    data = _enc_u8(KASH_LONGTAIL_TAG_BASKET_BURN) + _enc_u64(burn_units) + _enc_u64(min_usdc_out)
    return Instruction(program_id=prog, keys=tuple(keys), data=data)


def build_orca_set_fee_rate_ix(
    *,
    whirlpools_config: str,
    whirlpool: str,
    fee_authority: str,
    fee_rate_hundredths_bps: int,
    program_id: str = ORCA_WHIRLPOOL_PROGRAM_ID,
) -> Instruction:
    """Build unsigned Orca Whirlpools set_fee_rate instruction: 10B [disc(8), fee_rate:u16le], 3 accounts."""
    if not isinstance(fee_rate_hundredths_bps, int) or isinstance(fee_rate_hundredths_bps, bool):
        raise ValueError(f"fee_rate_hundredths_bps must be an integer 0..60000, got {fee_rate_hundredths_bps!r}")
    if fee_rate_hundredths_bps < 0 or fee_rate_hundredths_bps > 60_000:
        raise ValueError(f"Orca fee_rate_hundredths_bps must be integer 0..60000, got {fee_rate_hundredths_bps}")
    keys = (
        AccountMeta(whirlpools_config, is_signer=False, is_writable=False),
        AccountMeta(whirlpool, is_signer=False, is_writable=True),
        AccountMeta(fee_authority, is_signer=True, is_writable=False),
    )
    data = ORCA_SET_FEE_RATE_DISCRIMINATOR + _enc_u16(fee_rate_hundredths_bps)
    return Instruction(program_id=program_id, keys=keys, data=data)


# ===========================================================================
# 0x81 TransactionV1 Action Packers (All 0.1.4 Presets)
# ===========================================================================

ACTION_PRESET_MODULE_KEY: Dict[str, Optional[str]] = {
    "wrap": "wrap",
    "unwrap": "wrap",
    "kset-mint": "tranche",
    "kset-redeem": "tranche",
    "tranche-split": "tranche",
    "tranche-merge": "tranche",
    "lend-init-pool": "lending",
    "lend-init-lender": "lending",
    "lend-deposit": "lending",
    "lend-borrow": "lending",
    "lend-repay": "lending",
    "lend-liquidate": "lending",
    "perp-init": "perp",
    "perp-open": "perp",
    "pol-init": "bridge",
    "pol-transfer": "bridge",
    "basket-mint": "longtail",
    "basket-redeem": "longtail",
    "orca-fee-rate": None,
}

_MODULE_KEY_TO_PREFIX_NAME: Dict[str, str] = {
    "wrap": "kash_wrap",
    "tranche": "kash_tranche",
    "lending": "kash_lending",
    "perp": "kash_perp",
    "bridge": "kash_blender_bridge",
    "longtail": "kash_longtail",
}


def pack_action_v1(
    action: str,
    *,
    fee_payer: Optional[str] = None,
    market_id: int = 1153,
    outcome: int = 0,
    num_outcomes: int = 2,
    amount_usdc: int = 10_000_000,
    units: int = 1_000_000,
    transfer_fee_bps: int = 20,
    exit_mode: int = 1,
    side: str = "long",
    leverage_bps: int = 20_000,
    coin_id: int = 1,
    basket_id: int = 1,
    legs: int = 12,
    edge: str = "wsol",
    tick_spacing: int = 256,
    fee_rate_hundredths_bps: int = 10_000,
    deadline: int = DEFAULT_DEADLINE,
    collateral_mint: Optional[str] = None,
    collateral_vault_source: Optional[str] = None,
    borrower: Optional[str] = None,
    destination_token_account: Optional[str] = None,
    protocol_program_id: Optional[str] = None,
    use_monolith_prefix: bool = True,
    recent_blockhash: str = DEFAULT_BLOCKHASH,
    priority_fee_lamports: Optional[int] = None,
    compute_unit_limit: Optional[int] = None,
) -> UnsignedTransactionV1:
    """Pack any 0.1.4 Kash monolith or Orca POL action into an unsigned 0x81 TransactionV1."""
    from .registry import (
        LIVE_BASKET_PUMP_LEGS,
        LIVE_MAINNET_BOOTSTRAP_REGISTRY,
        LIVE_MAINNET_TOKEN_MINTS,
        ORCA_POL_MESH_CONFIG,
        ORCA_POL_MESH_EDGES,
    )

    prog = get_kash_protocol_program_id(protocol_program_id)
    is_monolith = use_monolith_prefix
    default_kset_mint = LIVE_MAINNET_TOKEN_MINTS["kset_1153"]
    default_kset_vault = LIVE_MAINNET_BOOTSTRAP_REGISTRY["stack1_market_1153"]["kset"]["vault"]
    coll_mint = collateral_mint or default_kset_mint
    coll_vault_src = collateral_vault_source or default_kset_vault

    if action == "orca-fee-rate":
        fee_auth = fee_payer or str(ORCA_POL_MESH_CONFIG["fee_authority"])
        matched_edge = next((e for e in ORCA_POL_MESH_EDGES if e["key"] == edge), None)
        if matched_edge is None:
            raise ValueError(f"Unknown Orca POL edge {edge!r}; expected one of {[e['key'] for e in ORCA_POL_MESH_EDGES]}")
        whirlpool = str(matched_edge["whirlpool_ts64"] if int(tick_spacing) == 64 else matched_edge["whirlpool_ts256"])
        ix = build_orca_set_fee_rate_ix(
            whirlpools_config=str(ORCA_POL_MESH_CONFIG["whirlpools_config"]),
            whirlpool=whirlpool,
            fee_authority=fee_auth,
            fee_rate_hundredths_bps=fee_rate_hundredths_bps,
        )
        return build_unsigned_transaction_v1(
            fee_payer=fee_auth,
            instructions=[ix],
            recent_blockhash=recent_blockhash,
            config=V1TxConfig(
                priority_fee_lamports=priority_fee_lamports,
                compute_unit_limit=compute_unit_limit,
                loaded_accounts_data_size_limit=DEFAULT_LOADED_ACCOUNTS_DATA_SIZE,
            ),
        )

    payer = fee_payer or "331nEBz4i3XjyaUHVyHnpw9xBoW7D6P1qMPnUPd76Mth"
    eff_cu_limit = compute_unit_limit

    if action == "wrap":
        inner = build_kash_wrap_from_buy_ix(
            trader=payer,
            market_id=market_id,
            outcome=outcome,
            amount_usdc=amount_usdc,
            deadline=deadline,
            transfer_fee_bps=transfer_fee_bps,
            program_id=prog,
        )
    elif action == "unwrap":
        inner = build_kash_wrap_unwrap_and_sell_ix(
            owner=payer,
            market_id=market_id,
            outcome=outcome,
            shares_in=units,
            deadline=deadline,
            transfer_fee_bps=transfer_fee_bps,
            program_id=prog,
        )
    elif action == "tranche-split":
        inner = build_kash_tranche_split_ix(
            user=payer,
            market_id=market_id,
            outcome=outcome,
            assets_in_usdc=amount_usdc,
            deadline=deadline,
            program_id=prog,
        )
    elif action == "tranche-merge":
        inner = build_kash_tranche_merge_ix(
            user=payer,
            market_id=market_id,
            outcome=outcome,
            units=units,
            exit_mode=exit_mode,
            deadline=deadline,
            program_id=prog,
        )
    elif action == "kset-mint":
        inner = build_kash_tranche_mint_kset_ix(
            user=payer,
            market_id=market_id,
            num_outcomes=num_outcomes,
            max_total_usdc=amount_usdc,
            min_kset_out=units,
            deadline=deadline,
            program_id=prog,
        )
    elif action == "kset-redeem":
        inner = build_kash_tranche_redeem_kset_ix(
            user=payer,
            market_id=market_id,
            num_outcomes=num_outcomes,
            units=units,
            exit_mode=exit_mode,
            deadline=deadline,
            program_id=prog,
        )
    elif action == "lend-init-pool":
        inner = build_kash_lending_init_pool_ix(
            payer=payer,
            market_id=market_id,
            collateral_mint=coll_mint,
            collateral_vault_source=coll_vault_src,
            outcome=outcome,
            program_id=prog,
            monolith=is_monolith,
        )
    elif action == "lend-init-lender":
        inner = build_kash_lending_init_lender_pos_ix(
            payer=payer,
            market_id=market_id,
            collateral_mint=coll_mint,
            program_id=prog,
            monolith=is_monolith,
        )
    elif action == "lend-deposit":
        inner = build_kash_lending_deposit_usdc_ix(
            owner=payer,
            market_id=market_id,
            collateral_mint=coll_mint,
            amount_usdc=amount_usdc,
            program_id=prog,
            monolith=is_monolith,
        )
    elif action == "lend-borrow":
        inner = build_kash_lending_borrow_usdc_ix(
            owner=payer,
            market_id=market_id,
            collateral_mint=coll_mint,
            collateral_vault_source=coll_vault_src,
            amount_usdc=amount_usdc,
            program_id=prog,
            monolith=is_monolith,
        )
    elif action == "lend-repay":
        inner = build_kash_lending_repay_usdc_ix(
            payer=payer,
            borrower=borrower,
            market_id=market_id,
            collateral_mint=coll_mint,
            amount_usdc=amount_usdc,
            program_id=prog,
            monolith=is_monolith,
        )
    elif action == "lend-liquidate":
        eff_borrower = borrower or deterministic_pubkey("kash:lend:borrower")
        inner = build_kash_lending_crank_liquidate_ix(
            keeper=payer,
            borrower=eff_borrower,
            market_id=market_id,
            collateral_mint=coll_mint,
            repay_usdc=amount_usdc,
            outcome=outcome,
            collateral_vault_source=coll_vault_src,
            program_id=prog,
            monolith=is_monolith,
        )
    elif action == "perp-init":
        inner = build_kash_perp_init_market_ix(
            payer=payer,
            market_id=market_id,
            outcome=outcome,
            program_id=prog,
            monolith=is_monolith,
        )
    elif action == "perp-open":
        inner = build_kash_perp_open_position_ix(
            trader=payer,
            market_id=market_id,
            outcome=outcome,
            side=side,
            margin_usdc=amount_usdc,
            leverage_bps=leverage_bps,
            program_id=prog,
            monolith=is_monolith,
        )
    elif action == "pol-init":
        inner = build_kash_pol_init_ix(
            payer=payer,
            coin_id=coin_id,
            transfer_fee_bps=transfer_fee_bps,
            program_id=prog,
        )
    elif action == "pol-transfer":
        dest = destination_token_account or deterministic_pubkey("kash:pol:dest_ata")
        inner = build_kash_pol_transfer_ix(
            creator=payer,
            coin_id=coin_id,
            amount=units,
            destination_token_account=dest,
            program_id=prog,
        )
    elif action == "basket-mint":
        selected_legs = list(LIVE_BASKET_PUMP_LEGS[: max(1, min(len(LIVE_BASKET_PUMP_LEGS), legs))])
        inner = build_kash_basket_mint_ix(
            depositor=payer,
            basket_id=basket_id,
            basket_units=units,
            legs=selected_legs,
            program_id=prog,
        )
        if eff_cu_limit is None:
            eff_cu_limit = 1_200_000
    elif action == "basket-redeem":
        selected_legs = list(LIVE_BASKET_PUMP_LEGS[: max(1, min(len(LIVE_BASKET_PUMP_LEGS), legs))])
        inner = build_kash_basket_redeem_ix(
            user=payer,
            basket_id=basket_id,
            burn_units=units,
            unsettled_legs=selected_legs,
            program_id=prog,
        )
        if eff_cu_limit is None:
            eff_cu_limit = 1_200_000
    else:
        raise ValueError(f"Unknown tx action preset: {action!r}")

    mod_key = ACTION_PRESET_MODULE_KEY[action]
    assert mod_key is not None
    ix = wrap_monolith_instruction(_MODULE_KEY_TO_PREFIX_NAME[mod_key], inner, prog) if use_monolith_prefix else inner
    return build_unsigned_transaction_v1(
        fee_payer=payer,
        instructions=[ix],
        recent_blockhash=recent_blockhash,
        config=V1TxConfig(
            priority_fee_lamports=priority_fee_lamports,
            compute_unit_limit=eff_cu_limit,
            loaded_accounts_data_size_limit=DEFAULT_LOADED_ACCOUNTS_DATA_SIZE,
        ),
    )


def pack_orca_set_fee_rate_v1(
    *,
    edge: str = "wsol",
    tick_spacing: int = 256,
    fee_rate_hundredths_bps: int = 10_000,
    fee_authority: Optional[str] = None,
    recent_blockhash: str = DEFAULT_BLOCKHASH,
) -> UnsignedTransactionV1:
    """Pack Orca Whirlpools set_fee_rate (10B, 3 accts) into an unsigned 0x81 TransactionV1."""
    return pack_action_v1(
        "orca-fee-rate",
        fee_payer=fee_authority,
        edge=edge,
        tick_spacing=tick_spacing,
        fee_rate_hundredths_bps=fee_rate_hundredths_bps,
        recent_blockhash=recent_blockhash,
    )


def pack_basket_redeem_v1(
    *,
    legs: int = 12,
    burn_units: int = 1_000_000,
    basket_id: int = 1,
    fee_payer: Optional[str] = None,
    protocol_program_id: Optional[str] = None,
    use_monolith_prefix: bool = True,
    recent_blockhash: str = DEFAULT_BLOCKHASH,
) -> UnsignedTransactionV1:
    """Pack 0x06 BASKET_BURN (0x33, 17B inner, 9 + 3*k accts) into an unsigned 0x81 TransactionV1."""
    return pack_action_v1(
        "basket-redeem",
        fee_payer=fee_payer,
        basket_id=basket_id,
        legs=legs,
        units=burn_units,
        protocol_program_id=protocol_program_id,
        use_monolith_prefix=use_monolith_prefix,
        recent_blockhash=recent_blockhash,
    )
