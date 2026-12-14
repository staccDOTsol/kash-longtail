"""Dynamic on-chain capability discovery for the Kash Longtail Stack.

Pure-Python zero-dependency mirror of sdk/src/programs/capabilities.ts:
  1. Single batched getMultipleAccounts checking live Kash (Jr8Bd8ef...),
     optional unified monolith Program ID, [b"protocol-config"] PDA, and any
     provided standalone program IDs.
  2. Zero-key simulateTransaction (sigVerify: False, replaceRecentBlockhash: True)
     invoking 1-byte [0x00] GET_CAPABILITIES (0 accounts) on a live monolith
     and decoding the 12-byte little-endian KSHC return data (abi_version,
     module_mask, flags), with graceful executable fallback on older ELFs.

Strictly read-only and unsigned: never handles private keys or broadcasts.
"""

from __future__ import annotations

import base64
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import os
import struct
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple
from urllib import request as urllib_request

from .mainnet import (
    DEFAULT_RPC_URL,
    KASH_MAINNET_PROGRAM_ID,
    claim_holosol_trial_key,
    resolve_solana_rpc_url,
)
from .txv1 import (
    DEFAULT_BLOCKHASH,
    KASH_PROTOCOL_DEFAULT_PROGRAM_ID,
    KSHPRO_PLACEHOLDER_PROGRAM_ID,
    MONOLITH_MODULE_PREFIX,
    Instruction,
    b58encode,
    derive_protocol_config_pda,
    pubkey_bytes,
)

FALLBACK_RPC_URL = "https://solana-rpc.publicnode.com"

CAPABILITIES_MAGIC = "KSHC"
CAPABILITIES_MAGIC_BYTES = b"KSHC"
CAPABILITIES_INSTRUCTION_BYTE = 0x00

MODULE_BITS: Dict[str, int] = {
    "wrap": 0x0001,
    "tranche": 0x0002,
    "lending": 0x0004,
    "perp": 0x0008,
    "bridge": 0x0010,
    "longtail": 0x0020,
    "toro": 0x0040,
    "blender_vaults": 0x0080,
    "blender_venue": 0x0100,
    "blender_binary": 0x0200,
    "toro_slim_config": 0x0400,
}

FULL_MONOLITH_MODULE_MASK = 0x03FF
SLIM_PINOCCHIO_MODULE_MASK = 0x043F
SLIM_DAY1_3SOL_MODULE_MASK = 0x042F
SLIM_CORE4_MODULE_MASK = 0x0427

CAPABILITY_FLAGS: Dict[str, int] = {
    "PINOCCHIO_SLIM": 0x0001,
    "RENOUNCED_POL_COIN": 0x0002,
    "MARKET_FROZEN_SNAPSHOT": 0x0004,
}

# Public SystemProgram-owned funded mainnet address used solely as a read-only
# feePayer for sigVerify=False simulateTransaction probes. Zero signing.
DEFAULT_SIMULATION_FEE_PAYER = "5tzFkiKscXHK5ZXCGbXZxdw7gTjjD1mBwuoFbhUvuAi9"


@dataclass(frozen=True)
class ModuleSpec:
    id: str
    prefix_byte: int
    key: str
    bit: int
    label: str
    monolith_name: str


MODULE_SPECS: Tuple[ModuleSpec, ...] = (
    ModuleSpec("0x01", MONOLITH_MODULE_PREFIX["kash_wrap"], "wrap", MODULE_BITS["wrap"], "0x01 WRAP", "kash_wrap"),
    ModuleSpec("0x02", MONOLITH_MODULE_PREFIX["kash_tranche"], "tranche", MODULE_BITS["tranche"], "0x02 TRANCHE", "kash_tranche"),
    ModuleSpec("0x03", MONOLITH_MODULE_PREFIX["kash_lending"], "lending", MODULE_BITS["lending"], "0x03 LEND", "kash_lending"),
    ModuleSpec("0x04", MONOLITH_MODULE_PREFIX["kash_perp"], "perp", MODULE_BITS["perp"], "0x04 PERP", "kash_perp"),
    ModuleSpec("0x05", MONOLITH_MODULE_PREFIX["kash_blender_bridge"], "bridge", MODULE_BITS["bridge"], "0x05 BRIDGE", "kash_blender_bridge"),
    ModuleSpec("0x06", MONOLITH_MODULE_PREFIX["kash_longtail"], "longtail", MODULE_BITS["longtail"], "0x06 LONGTAIL", "kash_longtail"),
    ModuleSpec("0x07", MONOLITH_MODULE_PREFIX["toro_protocol"], "toro", MODULE_BITS["toro"], "0x07 TORO", "toro_protocol"),
    ModuleSpec("0x08", MONOLITH_MODULE_PREFIX["blender_vaults"], "blender_vaults", MODULE_BITS["blender_vaults"], "0x08 VAULTS", "blender_vaults"),
    ModuleSpec("0x09", MONOLITH_MODULE_PREFIX["blender_venue"], "blender_venue", MODULE_BITS["blender_venue"], "0x09 VENUE", "blender_venue"),
    ModuleSpec("0x0A", MONOLITH_MODULE_PREFIX["blender_binary"], "blender_binary", MODULE_BITS["blender_binary"], "0x0A BINARY", "blender_binary"),
)

VALID_MODULE_KEYS = frozenset(spec.key for spec in MODULE_SPECS)


@dataclass(frozen=True)
class ResolvedModuleTarget:
    id: str
    key: str
    label: str
    live: bool
    mode: str
    program_id: str
    prefix_byte: Optional[int]
    use_monolith_prefix: bool


def _normalize_pubkey_or_none(value: Optional[str]) -> Optional[str]:
    if not value:
        return None
    trimmed = value.strip()
    if not trimmed:
        return None
    try:
        return b58encode(pubkey_bytes(trimmed))
    except Exception:
        return None


def is_placeholder_monolith_id(program_id: Optional[str]) -> bool:
    if not program_id:
        return True
    trimmed = program_id.strip()
    if not trimmed:
        return True
    return trimmed == KSHPRO_PLACEHOLDER_PROGRAM_ID


def encode_capabilities_return_data(
    module_mask: int,
    abi_version: int = 1,
    flags: int = 0,
) -> bytes:
    """Encode the canonical 12-byte little-endian KSHC capabilities payload."""
    return CAPABILITIES_MAGIC_BYTES + struct.pack(
        "<HHI",
        abi_version & 0xFFFF,
        module_mask & 0xFFFF,
        flags & 0xFFFFFFFF,
    )


def decode_capabilities_return_data(raw: bytes | str) -> Optional[Dict[str, object]]:
    """Decode the 12-byte little-endian KSHC capabilities payload from raw bytes or base64."""
    if isinstance(raw, str):
        try:
            data = base64.b64decode(raw)
        except Exception:
            return None
    else:
        data = bytes(raw)
    if len(data) < 12 or data[:4] != CAPABILITIES_MAGIC_BYTES:
        return None
    abi_version, module_mask, flags = struct.unpack_from("<HHI", data, 4)
    return {
        "magic": CAPABILITIES_MAGIC,
        "abi_version": abi_version,
        "module_mask": module_mask,
        "flags": flags,
        "has_slim_protocol_config": (module_mask & MODULE_BITS["toro_slim_config"]) != 0,
        "is_pinocchio_slim": (flags & CAPABILITY_FLAGS["PINOCCHIO_SLIM"]) != 0,
        "has_renounced_pol_coin": (flags & CAPABILITY_FLAGS["RENOUNCED_POL_COIN"]) != 0,
        "has_market_frozen_snapshot": (flags & CAPABILITY_FLAGS["MARKET_FROZEN_SNAPSHOT"]) != 0,
    }


def build_get_capabilities_ix(
    monolith_program_id: str = KASH_PROTOCOL_DEFAULT_PROGRAM_ID,
) -> Instruction:
    """Build the zero-account 1-byte [0x00] GET_CAPABILITIES probe instruction."""
    prog = b58encode(pubkey_bytes(monolith_program_id))
    return Instruction(
        program_id=prog,
        keys=(),
        data=bytes([CAPABILITIES_INSTRUCTION_BYTE]),
    )


def build_zero_key_capabilities_sim_tx_base64(
    monolith_program_id: str,
    fee_payer: str = DEFAULT_SIMULATION_FEE_PAYER,
) -> str:
    """Build the exact 170-byte unsigned legacy transaction base64 for zero-key
    simulateTransaction(sigVerify=False, replaceRecentBlockhash=True).
    """
    payer_bytes = pubkey_bytes(fee_payer)
    prog_bytes = pubkey_bytes(monolith_program_id)
    bh_bytes = pubkey_bytes(DEFAULT_BLOCKHASH)

    tx = bytearray()
    tx.append(1)  # compact-u16 signatures count = 1
    tx.extend(b"\x00" * 64)  # 1 zeroed signature slot
    if payer_bytes == prog_bytes:
        tx.extend(bytes([1, 0, 0]))  # header
        tx.append(1)  # 1 account key
        tx.extend(payer_bytes)
        prog_idx = 0
    else:
        tx.extend(bytes([1, 0, 1]))  # 1 req sig, 0 ro signed, 1 ro unsigned
        tx.append(2)  # 2 account keys
        tx.extend(payer_bytes)
        tx.extend(prog_bytes)
        prog_idx = 1
    tx.extend(bh_bytes)  # recent blockhash (32B)
    tx.append(1)  # 1 instruction
    tx.append(prog_idx)  # program_id_index
    tx.append(0)  # 0 account metas
    tx.append(1)  # 1 byte of data
    tx.append(CAPABILITIES_INSTRUCTION_BYTE)  # 0x00
    return base64.b64encode(bytes(tx)).decode("ascii")


def build_capability_manifest_from_state(
    *,
    kash_live: bool,
    monolith_deployed: bool,
    module_mask: int,
    rpc_url: str = "",
    kash_program_id: str = KASH_MAINNET_PROGRAM_ID,
    monolith_program_id: Optional[str] = None,
    protocol_config_pda: Optional[str] = None,
    protocol_config_initialized: bool = False,
    probe_method: str = "none",
    abi_version: int = 0,
    flags: int = 0,
    live_standalone_ids: Optional[Mapping[str, str]] = None,
    checked_at: Optional[str] = None,
) -> Dict[str, Any]:
    """Deterministically resolve all 10 modules (0x01..0x0A) from on-chain facts."""
    fallback_monolith = monolith_program_id or KASH_PROTOCOL_DEFAULT_PROGRAM_ID
    effective_mask = (module_mask & 0xFFFF) if monolith_deployed else 0
    effective_flags = (flags & 0xFFFFFFFF) if monolith_deployed else 0
    standalone_map = dict(live_standalone_ids or {})

    modules: List[Dict[str, Any]] = []
    by_key: Dict[str, Dict[str, Any]] = {}
    by_id: Dict[str, Dict[str, Any]] = {}
    live_count = 0

    for spec in MODULE_SPECS:
        in_monolith = monolith_deployed and monolith_program_id is not None and (effective_mask & spec.bit) != 0
        standalone_id = standalone_map.get(spec.key)
        if in_monolith:
            live_count += 1
            cap = {
                "id": spec.id,
                "key": spec.key,
                "label": spec.label,
                "bit": spec.bit,
                "live": True,
                "mode": "monolith",
                "program_id": monolith_program_id,
                "prefix_byte": spec.prefix_byte,
            }
        elif standalone_id:
            live_count += 1
            cap = {
                "id": spec.id,
                "key": spec.key,
                "label": spec.label,
                "bit": spec.bit,
                "live": True,
                "mode": "standalone",
                "program_id": standalone_id,
                "prefix_byte": None,
            }
        else:
            cap = {
                "id": spec.id,
                "key": spec.key,
                "label": spec.label,
                "bit": spec.bit,
                "live": False,
                "mode": "staged",
                "program_id": fallback_monolith,
                "prefix_byte": spec.prefix_byte,
            }
        modules.append(cap)
        by_key[spec.key] = cap
        by_id[spec.id] = cap

    eff_probe = probe_method
    if eff_probe == "none" and not monolith_deployed and live_count > 0:
        eff_probe = "standalone-only"

    ts = checked_at or datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    return {
        "kash_program_id": kash_program_id,
        "kash_live": bool(kash_live),
        "monolith_program_id": monolith_program_id,
        "monolith_deployed": bool(monolith_deployed),
        "protocol_config_pda": protocol_config_pda,
        "protocol_config_initialized": bool(protocol_config_initialized),
        "probe_method": eff_probe,
        "abi_version": abi_version if monolith_deployed else 0,
        "module_mask": effective_mask,
        "flags": effective_flags,
        "has_slim_protocol_config": (effective_mask & MODULE_BITS["toro_slim_config"]) != 0,
        "is_pinocchio_slim": (effective_flags & CAPABILITY_FLAGS["PINOCCHIO_SLIM"]) != 0,
        "has_renounced_pol_coin": (effective_flags & CAPABILITY_FLAGS["RENOUNCED_POL_COIN"]) != 0,
        "has_market_frozen_snapshot": (effective_flags & CAPABILITY_FLAGS["MARKET_FROZEN_SNAPSHOT"]) != 0,
        "live_count": live_count,
        "total_modules": len(MODULE_SPECS),
        "modules": modules,
        "by_key": by_key,
        "by_id": by_id,
        "checked_at": ts,
        "rpc_url": rpc_url,
    }


def create_staged_capability_manifest(
    monolith_program_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Synchronous default staged manifest (Kash live, 0/10 monolith confirmed)."""
    clean_id = (
        monolith_program_id.strip()
        if monolith_program_id and not is_placeholder_monolith_id(monolith_program_id)
        else None
    )
    return build_capability_manifest_from_state(
        kash_live=True,
        monolith_program_id=clean_id,
        monolith_deployed=False,
        module_mask=0,
        flags=0,
        probe_method="none",
        rpc_url="seed",
    )


def resolve_module_target(
    caps: Mapping[str, Any],
    key_or_id: str,
) -> ResolvedModuleTarget:
    """Resolve execution target for any module key (wrap..blender_binary) or hex ID (0x01..0x0A)."""
    by_key = caps["by_key"]
    by_id = caps["by_id"]
    if key_or_id in by_key:
        cap = by_key[key_or_id]
    elif key_or_id in by_id:
        cap = by_id[key_or_id]
    else:
        raise ValueError(f"Unknown module key or ID: {key_or_id!r}")
    return ResolvedModuleTarget(
        id=str(cap["id"]),
        key=str(cap["key"]),
        label=str(cap["label"]),
        live=bool(cap["live"]),
        mode=str(cap["mode"]),
        program_id=str(cap["program_id"]),
        prefix_byte=int(cap["prefix_byte"]) if cap["prefix_byte"] is not None else None,
        use_monolith_prefix=str(cap["mode"]) != "standalone",
    )


def resolve_renounced_pol_target(caps: Mapping[str, Any]) -> ResolvedModuleTarget:
    """Resolve target for 0x05 ix 26/27 renounced POL coin (full 0x05 or slim bridge-pol flag)."""
    base = resolve_module_target(caps, "bridge")
    if base.live:
        return base
    if caps.get("monolith_deployed") and caps.get("monolith_program_id") and caps.get("has_renounced_pol_coin"):
        return ResolvedModuleTarget(
            id="0x05",
            key="bridge",
            label="0x05 POL",
            live=True,
            mode="monolith",
            program_id=str(caps["monolith_program_id"]),
            prefix_byte=MONOLITH_MODULE_PREFIX["kash_blender_bridge"],
            use_monolith_prefix=True,
        )
    return base


def resolve_protocol_config_target(caps: Mapping[str, Any]) -> ResolvedModuleTarget:
    """Resolve target for 0x07 ix 0/53 ProtocolConfig (full Anchor v2 toro or slim 0x0400 toro_shim)."""
    base = resolve_module_target(caps, "toro")
    if base.live:
        return base
    if caps.get("monolith_deployed") and caps.get("monolith_program_id") and caps.get("has_slim_protocol_config"):
        return ResolvedModuleTarget(
            id="0x07",
            key="toro",
            label="0x07 CFG",
            live=True,
            mode="monolith",
            program_id=str(caps["monolith_program_id"]),
            prefix_byte=MONOLITH_MODULE_PREFIX["toro_protocol"],
            use_monolith_prefix=True,
        )
    return base


def wrap_instruction_for_target(
    target: ResolvedModuleTarget,
    inner_ix: Instruction,
) -> Instruction:
    """Wrap or retarget an inner module Instruction based on a ResolvedModuleTarget."""
    if not target.use_monolith_prefix or target.prefix_byte is None:
        return Instruction(
            program_id=target.program_id,
            keys=inner_ix.keys,
            data=bytes(inner_ix.data),
        )
    return Instruction(
        program_id=target.program_id,
        keys=inner_ix.keys,
        data=bytes([target.prefix_byte & 0xFF]) + bytes(inner_ix.data),
    )


def _default_rpc_post(rpc_url: str, method: str, params: Sequence[Any], timeout: float = 8.0) -> Any:
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": list(params)}).encode("utf-8")
    req = urllib_request.Request(
        rpc_url,
        data=body,
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        method="POST",
    )
    with urllib_request.urlopen(req, timeout=timeout) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    if "error" in payload and payload["error"] is not None:
        msg = payload["error"].get("message", str(payload["error"])) if isinstance(payload["error"], dict) else str(payload["error"])
        raise RuntimeError(f"RPC {method} error: {msg}")
    return payload["result"]


def _extract_return_data_b64(sim_value: Mapping[str, Any]) -> Optional[str]:
    rd = sim_value.get("returnData")
    if not rd:
        return None
    if isinstance(rd, list):
        return rd[0] if rd and isinstance(rd[0], str) else None
    if isinstance(rd, dict):
        data = rd.get("data")
        if isinstance(data, list) and data and isinstance(data[0], str):
            return data[0]
        if isinstance(data, str):
            return data
    return None


def _account_data_len(acc: Optional[Mapping[str, Any]]) -> int:
    if not acc:
        return 0
    data = acc.get("data")
    if not data:
        return 0
    b64 = data[0] if isinstance(data, list) else data
    if not isinstance(b64, str) or not b64:
        return 0
    try:
        return len(base64.b64decode(b64))
    except Exception:
        return 0


_UNSET: Any = object()


def _discover_single_rpc(
    rpc_url: str,
    *,
    monolith_program_id: Any,
    standalone_program_ids: Optional[Mapping[str, str]],
    kash_program_id: str,
    fee_payer: str,
    probe_placeholder: bool,
    rpc_post: Callable[[str, str, Sequence[Any]], Any],
) -> Dict[str, Any]:
    kash_pk = _normalize_pubkey_or_none(kash_program_id) or KASH_MAINNET_PROGRAM_ID
    if monolith_program_id is not _UNSET:
        candidate = monolith_program_id
    else:
        env_val = os.environ.get("KASH_PROTOCOL_PROGRAM_ID", "").strip()
        candidate = env_val if env_val else KASH_PROTOCOL_DEFAULT_PROGRAM_ID
    monolith_pk = (
        _normalize_pubkey_or_none(candidate)
        if candidate and (probe_placeholder or not is_placeholder_monolith_id(candidate))
        else None
    )
    proto_cfg_pda = derive_protocol_config_pda(monolith_pk) if monolith_pk else None

    addresses: List[str] = [kash_pk]
    monolith_idx = -1
    proto_cfg_idx = -1
    if monolith_pk:
        monolith_idx = len(addresses)
        addresses.append(monolith_pk)
    if proto_cfg_pda:
        proto_cfg_idx = len(addresses)
        addresses.append(proto_cfg_pda)

    standalone_entries: List[Tuple[str, str, int]] = []
    if standalone_program_ids:
        for spec in MODULE_SPECS:
            pk = _normalize_pubkey_or_none(standalone_program_ids.get(spec.key))
            if pk:
                standalone_entries.append((spec.key, pk, len(addresses)))
                addresses.append(pk)

    batch = rpc_post(rpc_url, "getMultipleAccounts", [addresses, {"encoding": "base64", "commitment": "confirmed"}])
    accounts = batch.get("value", []) if isinstance(batch, dict) else []

    kash_acc = accounts[0] if len(accounts) > 0 else None
    kash_live = bool(kash_acc and kash_acc.get("executable"))

    monolith_acc = accounts[monolith_idx] if 0 <= monolith_idx < len(accounts) else None
    monolith_deployed = bool(monolith_acc and monolith_acc.get("executable"))

    proto_cfg_acc = accounts[proto_cfg_idx] if 0 <= proto_cfg_idx < len(accounts) else None
    proto_cfg_init = _account_data_len(proto_cfg_acc) > 0

    live_standalone: Dict[str, str] = {}
    for key, pk, idx in standalone_entries:
        acc = accounts[idx] if idx < len(accounts) else None
        if acc and acc.get("executable"):
            live_standalone[key] = pk

    probe_method = "none"
    abi_version = 0
    module_mask = 0
    flags = 0

    if monolith_deployed and monolith_pk:
        tx_b64 = build_zero_key_capabilities_sim_tx_base64(monolith_pk, fee_payer=fee_payer)
        decoded: Optional[Dict[str, object]] = None
        try:
            sim = rpc_post(
                rpc_url,
                "simulateTransaction",
                [
                    tx_b64,
                    {
                        "encoding": "base64",
                        "sigVerify": False,
                        "replaceRecentBlockhash": True,
                        "commitment": "confirmed",
                    },
                ],
            )
            sim_val = sim.get("value") if isinstance(sim, dict) else None
            if isinstance(sim_val, dict) and sim_val.get("err") is None:
                rd_b64 = _extract_return_data_b64(sim_val)
                if rd_b64:
                    decoded = decode_capabilities_return_data(rd_b64)
        except Exception:
            decoded = None

        if decoded is not None:
            probe_method = "get-capabilities-0x00"
            abi_version = int(decoded["abi_version"])
            module_mask = int(decoded["module_mask"])
            flags = int(decoded["flags"])
        else:
            probe_method = "executable-fallback"
            abi_version = 0
            module_mask = FULL_MONOLITH_MODULE_MASK
            flags = 0

    return build_capability_manifest_from_state(
        rpc_url=rpc_url,
        kash_program_id=kash_pk,
        kash_live=kash_live,
        monolith_program_id=monolith_pk,
        monolith_deployed=monolith_deployed,
        protocol_config_pda=proto_cfg_pda,
        protocol_config_initialized=proto_cfg_init,
        probe_method=probe_method,
        abi_version=abi_version,
        module_mask=module_mask,
        flags=flags,
        live_standalone_ids=live_standalone,
    )


def discover_deployed_capabilities(
    rpc_url: str = DEFAULT_RPC_URL,
    *,
    monolith_program_id: Any = _UNSET,
    standalone_program_ids: Optional[Mapping[str, str]] = None,
    kash_program_id: str = KASH_MAINNET_PROGRAM_ID,
    fee_payer: str = DEFAULT_SIMULATION_FEE_PAYER,
    probe_placeholder: bool = False,
    rpc_post: Optional[Callable[[str, str, Sequence[Any]], Any]] = None,
) -> Dict[str, Any]:
    """Dynamically discover live on-chain Kash and monolith/standalone capabilities.

    Uses 1 batched getMultipleAccounts plus 1 optional zero-key [0x00] simulateTransaction.
    Automatically falls back from public api.mainnet-beta.solana.com to publicnode on HTTP 429.
    """
    post_fn = rpc_post if rpc_post is not None else _default_rpc_post
    effective = resolve_solana_rpc_url(rpc_url) if rpc_post is None else rpc_url
    try_urls = [effective]
    if rpc_url == DEFAULT_RPC_URL and rpc_post is None:
        if effective == DEFAULT_RPC_URL:
            trial_session = claim_holosol_trial_key(timeout=5.0)
            if trial_session:
                try_urls.append(trial_session)
        try_urls.extend(["https://api.mainnet-beta.solana.com", FALLBACK_RPC_URL])
    last_err: Optional[Exception] = None
    for url in try_urls:
        try:
            return _discover_single_rpc(
                url,
                monolith_program_id=monolith_program_id,
                standalone_program_ids=standalone_program_ids,
                kash_program_id=kash_program_id,
                fee_payer=fee_payer,
                probe_placeholder=probe_placeholder,
                rpc_post=post_fn,
            )
        except Exception as exc:
            last_err = exc
    assert last_err is not None
    raise last_err
