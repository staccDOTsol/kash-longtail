"""Dynamic on-chain capability discovery unit tests (zero-deployed, slim 0x043F, standalone mix, full 0x03FF, fallback)."""

from __future__ import annotations

import base64
import unittest

from kash_longtail import (
    CAPABILITY_FLAGS,
    FULL_MONOLITH_MODULE_MASK,
    KASH_MAINNET_PROGRAM_ID,
    KASH_PROTOCOL_DEFAULT_PROGRAM_ID,
    LIVE_MONOLITH_PROTOCOL_CONFIG,
    MODULE_BITS,
    SLIM_CORE4_MODULE_MASK,
    SLIM_DAY1_3SOL_MODULE_MASK,
    SLIM_PINOCCHIO_MODULE_MASK,
    Instruction,
    build_get_capabilities_ix,
    build_zero_key_capabilities_sim_tx_base64,
    create_staged_capability_manifest,
    decode_capabilities_return_data,
    deterministic_pubkey,
    discover_deployed_capabilities,
    encode_capabilities_return_data,
    resolve_module_target,
    resolve_protocol_config_target,
    resolve_renounced_pol_target,
    wrap_instruction_for_target,
)


class TestCapabilities(unittest.TestCase):
    def test_encode_decode_kshc_and_170b_sim_tx(self) -> None:
        raw = encode_capabilities_return_data(
            module_mask=SLIM_PINOCCHIO_MODULE_MASK,
            abi_version=1,
            flags=(
                CAPABILITY_FLAGS["PINOCCHIO_SLIM"]
                | CAPABILITY_FLAGS["RENOUNCED_POL_COIN"]
                | CAPABILITY_FLAGS["MARKET_FROZEN_SNAPSHOT"]
            ),
        )
        self.assertEqual(len(raw), 12)
        self.assertEqual(raw[:4], b"KSHC")
        dec = decode_capabilities_return_data(base64.b64encode(raw).decode("ascii"))
        self.assertIsNotNone(dec)
        assert dec is not None
        self.assertEqual(dec["abi_version"], 1)
        self.assertEqual(dec["module_mask"], SLIM_PINOCCHIO_MODULE_MASK)
        self.assertTrue(dec["has_slim_protocol_config"])
        self.assertTrue(dec["is_pinocchio_slim"])
        self.assertTrue(dec["has_renounced_pol_coin"])
        self.assertTrue(dec["has_market_frozen_snapshot"])
        self.assertIsNone(decode_capabilities_return_data(b"NOPE00000000"))

        ix = build_get_capabilities_ix(KASH_MAINNET_PROGRAM_ID)
        self.assertEqual(ix.data, b"\x00")
        self.assertEqual(len(ix.keys), 0)

        sim_b64 = build_zero_key_capabilities_sim_tx_base64(KASH_MAINNET_PROGRAM_ID)
        self.assertEqual(len(base64.b64decode(sim_b64)), 170)

    def test_zero_deployed_kash_only(self) -> None:
        self.assertEqual(KASH_PROTOCOL_DEFAULT_PROGRAM_ID, "62c8kgj1MYxCsXqVkxBuTcdKZaBu5rwvkrH1uRpLAiHm")
        self.assertEqual(LIVE_MONOLITH_PROTOCOL_CONFIG, "3sfxQh1CJWFrxAGY9z5fVkS38xxMArPHq4aFgZQ6rKXs")

        def mock_rpc(_url: str, method: str, params: object) -> object:
            self.assertEqual(method, "getMultipleAccounts")
            return {"value": [{"executable": True, "data": ["", "base64"]}]}

        caps = discover_deployed_capabilities("https://mock.rpc", monolith_program_id=None, rpc_post=mock_rpc)
        self.assertTrue(caps["kash_live"])
        self.assertFalse(caps["monolith_deployed"])
        self.assertEqual(caps["live_count"], 0)
        self.assertEqual(caps["probe_method"], "none")
        t = resolve_module_target(caps, "bridge")
        self.assertFalse(t.live)
        self.assertEqual(t.mode, "staged")
        self.assertTrue(t.use_monolith_prefix)
        self.assertEqual(t.prefix_byte, 0x05)

    def test_slim_pinocchio_0x043f_monolith(self) -> None:
        mono = deterministic_pubkey("kash:test:slim_mono")
        kshc_b64 = base64.b64encode(
            encode_capabilities_return_data(
                module_mask=SLIM_PINOCCHIO_MODULE_MASK,
                abi_version=1,
                flags=CAPABILITY_FLAGS["PINOCCHIO_SLIM"] | CAPABILITY_FLAGS["RENOUNCED_POL_COIN"] | CAPABILITY_FLAGS["MARKET_FROZEN_SNAPSHOT"],
            )
        ).decode("ascii")

        def mock_rpc(_url: str, method: str, _params: object) -> object:
            if method == "getMultipleAccounts":
                return {
                    "value": [
                        {"executable": True, "data": ["", "base64"]},
                        {"executable": True, "data": ["", "base64"]},
                        {"executable": False, "data": [base64.b64encode(b"\x01" * 64).decode("ascii"), "base64"]},
                    ]
                }
            if method == "simulateTransaction":
                return {"value": {"err": None, "returnData": {"data": [kshc_b64, "base64"]}}}
            raise AssertionError(method)

        caps = discover_deployed_capabilities("https://mock.rpc", monolith_program_id=mono, rpc_post=mock_rpc)
        self.assertEqual(caps["probe_method"], "get-capabilities-0x00")
        self.assertEqual(caps["module_mask"], 0x043F)
        self.assertEqual(caps["live_count"], 6)
        self.assertTrue(caps["has_slim_protocol_config"])
        self.assertTrue(caps["is_pinocchio_slim"])
        self.assertTrue(caps["protocol_config_initialized"])
        self.assertTrue(resolve_module_target(caps, "wrap").live)
        self.assertTrue(resolve_module_target(caps, "longtail").live)
        self.assertFalse(resolve_module_target(caps, "toro").live)
        self.assertTrue(resolve_protocol_config_target(caps).live)
        self.assertEqual(resolve_protocol_config_target(caps).label, "0x07 CFG")
        self.assertFalse(resolve_module_target(caps, "blender_binary").live)

        # day1-3sol (0x042F) has bridge bit=0 but flags & RENOUNCED_POL_COIN=1
        day1_b64 = base64.b64encode(
            encode_capabilities_return_data(
                module_mask=SLIM_DAY1_3SOL_MODULE_MASK,
                abi_version=1,
                flags=CAPABILITY_FLAGS["PINOCCHIO_SLIM"] | CAPABILITY_FLAGS["RENOUNCED_POL_COIN"] | CAPABILITY_FLAGS["MARKET_FROZEN_SNAPSHOT"],
            )
        ).decode("ascii")

        def mock_day1(_url: str, method: str, _params: object) -> object:
            if method == "getMultipleAccounts":
                return {"value": [{"executable": True}, {"executable": True}, None]}
            return {"value": {"err": None, "returnData": {"data": [day1_b64, "base64"]}}}

        caps_d1 = discover_deployed_capabilities("https://mock.rpc", monolith_program_id=mono, rpc_post=mock_day1)
        self.assertEqual(SLIM_DAY1_3SOL_MODULE_MASK, 0x042F)
        self.assertEqual(SLIM_CORE4_MODULE_MASK, 0x0427)
        self.assertEqual(caps_d1["live_count"], 5)
        self.assertFalse(resolve_module_target(caps_d1, "bridge").live)
        pol_t = resolve_renounced_pol_target(caps_d1)
        self.assertTrue(pol_t.live)
        self.assertEqual(pol_t.label, "0x05 POL")
        self.assertEqual(pol_t.prefix_byte, 0x05)

    def test_standalone_mix_unprefixed_wrapping(self) -> None:
        wrap_id = deterministic_pubkey("kash:test:standalone_wrap")
        lt_id = deterministic_pubkey("kash:test:standalone_longtail")

        def mock_rpc(_url: str, method: str, _params: object) -> object:
            self.assertEqual(method, "getMultipleAccounts")
            return {
                "value": [
                    {"executable": True, "data": ["", "base64"]},
                    {"executable": True, "data": ["", "base64"]},
                    {"executable": True, "data": ["", "base64"]},
                ]
            }

        caps = discover_deployed_capabilities(
            "https://mock.rpc",
            monolith_program_id=None,
            standalone_program_ids={"wrap": wrap_id, "longtail": lt_id},
            rpc_post=mock_rpc,
        )
        self.assertEqual(caps["probe_method"], "standalone-only")
        self.assertEqual(caps["live_count"], 2)
        t_lt = resolve_module_target(caps, "0x06")
        self.assertTrue(t_lt.live)
        self.assertEqual(t_lt.mode, "standalone")
        self.assertEqual(t_lt.program_id, lt_id)
        self.assertIsNone(t_lt.prefix_byte)
        self.assertFalse(t_lt.use_monolith_prefix)

        inner = Instruction(program_id=deterministic_pubkey("placeholder"), keys=(), data=b"\x32\x01")
        wrapped = wrap_instruction_for_target(t_lt, inner)
        self.assertEqual(wrapped.program_id, lt_id)
        self.assertEqual(wrapped.data, b"\x32\x01")

        t_staged = resolve_module_target(caps, "bridge")
        wrapped_staged = wrap_instruction_for_target(t_staged, inner)
        self.assertEqual(wrapped_staged.data, b"\x05\x32\x01")

    def test_full_monolith_0x03ff_and_executable_fallback(self) -> None:
        mono = deterministic_pubkey("kash:test:full_mono")
        full_b64 = base64.b64encode(
            encode_capabilities_return_data(module_mask=FULL_MONOLITH_MODULE_MASK, abi_version=1, flags=0x06)
        ).decode("ascii")

        def mock_full(_url: str, method: str, _params: object) -> object:
            if method == "getMultipleAccounts":
                return {"value": [{"executable": True}, {"executable": True}, None]}
            return {"value": {"err": None, "returnData": {"data": [full_b64, "base64"]}}}

        caps_full = discover_deployed_capabilities("https://mock.rpc", monolith_program_id=mono, rpc_post=mock_full)
        self.assertEqual(caps_full["live_count"], 10)
        self.assertEqual(caps_full["module_mask"], 0x03FF)
        self.assertEqual(caps_full["probe_method"], "get-capabilities-0x00")
        self.assertFalse(caps_full["is_pinocchio_slim"])

        def mock_fallback(_url: str, method: str, _params: object) -> object:
            if method == "getMultipleAccounts":
                return {"value": [{"executable": True}, {"executable": True}, None]}
            return {"value": {"err": {"InstructionError": [0, "InvalidInstructionData"]}}}

        caps_fb = discover_deployed_capabilities("https://mock.rpc", monolith_program_id=mono, rpc_post=mock_fallback)
        self.assertEqual(caps_fb["live_count"], 10)
        self.assertEqual(caps_fb["probe_method"], "executable-fallback")
        self.assertEqual(caps_fb["module_mask"], FULL_MONOLITH_MODULE_MASK)

        staged = create_staged_capability_manifest()
        self.assertEqual(staged["live_count"], 0)
        self.assertEqual(MODULE_BITS["toro_slim_config"], 0x0400)


if __name__ == "__main__":
    unittest.main()
