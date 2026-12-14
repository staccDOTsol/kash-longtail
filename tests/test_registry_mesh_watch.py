"""Unit tests for v0.1.4 registry, 15-cycle arb mesh, 0.1.4 instruction builders, and pure-stdlib SSE/WSS watch."""

from __future__ import annotations

import base64
from contextlib import redirect_stdout
from http.server import BaseHTTPRequestHandler, HTTPServer
import io
import json
from pathlib import Path
import socket
import threading
import unittest

from kash_longtail import (
    ACTION_PRESET_MODULE_KEY,
    KASH_PROTOCOL_DEFAULT_PROGRAM_ID,
    LIVE_BASKET_PUMP_LEGS,
    LIVE_MAINNET_BOOTSTRAP_REGISTRY,
    LIVE_MAINNET_TOKEN_MINTS,
    LOCKED_BOUNDARY_LP_POOLS,
    ORCA_POL_MESH_CONFIG,
    ORCA_POL_MESH_EDGES,
    ORCA_SET_FEE_RATE_DISCRIMINATOR,
    V1_MAX_TX_BYTES,
    V1_VERSION_PREFIX,
    MinimalWebSocketClient,
    __version__,
    build_kash_basket_mint_ix,
    build_kash_basket_redeem_ix,
    build_kash_lending_borrow_usdc_ix,
    build_kash_lending_crank_liquidate_ix,
    build_kash_lending_deposit_usdc_ix,
    build_kash_lending_init_lender_pos_ix,
    build_kash_lending_init_pool_ix,
    build_kash_lending_repay_usdc_ix,
    build_kash_perp_init_market_ix,
    build_kash_perp_open_position_ix,
    build_kash_pol_init_ix,
    build_kash_pol_transfer_ix,
    build_kash_tranche_merge_ix,
    build_kash_tranche_mint_kset_ix,
    build_kash_tranche_redeem_kset_ix,
    build_kash_tranche_split_ix,
    build_kash_wrap_from_buy_ix,
    build_kash_wrap_unwrap_and_sell_ix,
    build_locked_lp_arb_mesh,
    build_orca_set_fee_rate_ix,
    build_solana_wss_subscriptions,
    build_unsigned_transaction_v1,
    compute_ws_accept_key,
    decode_ws_frame,
    derive_basket_mint_pda,
    derive_basket_usdc_pda,
    derive_basket_vault_pda,
    derive_kset_mint_pda,
    derive_kset_vault_pda,
    derive_lending_pool_pda,
    derive_lending_usdc_vault_pda,
    derive_orca_config_extension_pda,
    derive_orca_fee_tier_pda,
    derive_orca_pol_mesh_pools,
    derive_orca_whirlpool_pda,
    derive_perp_lp_vault_pda,
    derive_perp_market_pda,
    derive_pol_coin_mint_pda,
    derive_pol_coin_vault_pda,
    derive_protocol_config_pda,
    derive_tranche_junior_mint_pda,
    derive_tranche_senior_mint_pda,
    derive_tranche_vault_pda,
    derive_wrap_ksh_mint_pda,
    derive_wrap_vault_pda,
    encode_ws_frame,
    estimate_optimal_orca_fee_rate,
    format_watch_event,
    inspect_transaction_v1_wire,
    normalize_solana_wss_message,
    pack_action_v1,
    parse_sse_lines,
    sort_orca_token_mints,
    stream_sse,
    watch_stream,
    wrap_monolith_instruction,
)
from kash_longtail.cli import main as cli_main
from kash_longtail.watch import (
    WS_OP_CLOSE,
    WS_OP_CONTINUATION,
    WS_OP_PING,
    WS_OP_PONG,
    WS_OP_TEXT,
)

PAYER = "331nEBz4i3XjyaUHVyHnpw9xBoW7D6P1qMPnUPd76Mth"
FEE_AUTH = ORCA_POL_MESH_CONFIG["fee_authority"]


class TestRegistryAndPdas(unittest.TestCase):
    def test_rederive_all_bootstrapped_mainnet_monolith_pdas(self) -> None:
        reg = LIVE_MAINNET_BOOTSTRAP_REGISTRY
        self.assertEqual(reg["monolith"]["program_id"], KASH_PROTOCOL_DEFAULT_PROGRAM_ID)
        self.assertEqual(derive_protocol_config_pda(), reg["monolith"]["protocol_config"])

        # Stack 1 (#1153)
        s1 = reg["stack1_market_1153"]
        self.assertEqual(derive_wrap_vault_pda(1153, 0, 20), s1["wrap_yes_20bp"]["vault"])
        self.assertEqual(derive_wrap_ksh_mint_pda(1153, 0, 20), s1["wrap_yes_20bp"]["mint"])
        self.assertEqual(derive_wrap_vault_pda(1153, 1, 20), s1["wrap_no_20bp"]["vault"])
        self.assertEqual(derive_wrap_ksh_mint_pda(1153, 1, 20), s1["wrap_no_20bp"]["mint"])
        kset_vault = derive_kset_vault_pda(1153)
        self.assertEqual(kset_vault, s1["kset"]["vault"])
        self.assertEqual(derive_kset_mint_pda(kset_vault), s1["kset"]["mint"])
        tr_vault = derive_tranche_vault_pda(1153, 0)
        self.assertEqual(tr_vault, s1["tranche_yes"]["vault"])
        self.assertEqual(derive_tranche_senior_mint_pda(tr_vault), s1["tranche_yes"]["senior_mint"])
        self.assertEqual(derive_tranche_junior_mint_pda(tr_vault), s1["tranche_yes"]["junior_mint"])

        kset_pool = derive_lending_pool_pda(1153, s1["kset"]["mint"])
        self.assertEqual(kset_pool, s1["lending_kset_90"]["pool"])
        self.assertEqual(derive_lending_usdc_vault_pda(kset_pool), s1["lending_kset_90"]["usdc_vault"])

        toro_pool = derive_lending_pool_pda(1153, s1["wrap_yes_20bp"]["mint"])
        self.assertEqual(toro_pool, s1["lending_toro_ksh_yes_60"]["pool"])
        self.assertEqual(derive_lending_usdc_vault_pda(toro_pool), s1["lending_toro_ksh_yes_60"]["usdc_vault"])

        perp_mkt = derive_perp_market_pda(1153, 0, 0)
        self.assertEqual(perp_mkt, s1["perp_yes"]["market"])
        self.assertEqual(derive_perp_lp_vault_pda(perp_mkt), s1["perp_yes"]["usdc_vault"])

        # Stack 2 (bKSH-PUMP + 12 legs)
        s2 = reg["stack2_basket_pump"]
        b_vault = derive_basket_vault_pda(1)
        self.assertEqual(b_vault, s2["vault"])
        self.assertEqual(derive_basket_mint_pda(b_vault), s2["mint"])
        self.assertEqual(derive_basket_usdc_pda(b_vault), s2["usdc_vault"])
        self.assertEqual(len(LIVE_BASKET_PUMP_LEGS), 12)
        for leg in LIVE_BASKET_PUMP_LEGS:
            self.assertEqual(derive_wrap_ksh_mint_pda(leg["market_id"], 0, 0), leg["ksh_mint"])

        # Stack 3 (HQUDtkKd POL coin)
        s3 = reg["stack3_pol_coin"]
        self.assertEqual(derive_pol_coin_mint_pda(PAYER, 1), s3["mint"])
        self.assertEqual(derive_pol_coin_vault_pda(s3["mint"]), s3["vault"])

    def test_rederive_all_orca_12nqk2jy_pdas(self) -> None:
        self.assertEqual(derive_orca_config_extension_pda()[0], ORCA_POL_MESH_CONFIG["config_extension"])
        for ts, info in ORCA_POL_MESH_CONFIG["fee_tiers"].items():
            self.assertEqual(derive_orca_fee_tier_pda(ts)[0], info["pda"])

        # Verify sort_orca_token_mints symmetry
        s_ab = sort_orca_token_mints(LIVE_MAINNET_TOKEN_MINTS["wsol"], LIVE_MAINNET_TOKEN_MINTS["pol_coin"])
        s_ba = sort_orca_token_mints(LIVE_MAINNET_TOKEN_MINTS["pol_coin"], LIVE_MAINNET_TOKEN_MINTS["wsol"])
        self.assertEqual(s_ab["token_mint_a"], s_ba["token_mint_a"])
        self.assertEqual(s_ab["token_mint_b"], s_ba["token_mint_b"])
        self.assertNotEqual(s_ab["swapped"], s_ba["swapped"])

        pools_256 = derive_orca_pol_mesh_pools(tick_spacing=256)
        pools_64 = derive_orca_pol_mesh_pools(tick_spacing=64)
        self.assertEqual(len(pools_256), 6)
        self.assertEqual(len(pools_64), 6)
        for idx, edge in enumerate(ORCA_POL_MESH_EDGES):
            self.assertEqual(pools_256[idx]["whirlpool"], edge["whirlpool_ts256"])
            self.assertEqual(pools_256[idx]["pol_side"], "B")
            self.assertEqual(pools_64[idx]["whirlpool"], edge["whirlpool_ts64"])
            self.assertEqual(pools_64[idx]["pol_side"], "B")
            direct = derive_orca_whirlpool_pda(edge["pol_mint"], edge["quote_mint"], tick_spacing=256)
            self.assertEqual(direct["whirlpool"], edge["whirlpool_ts256"])

        # Verify all 3 locked boundary LP pools
        self.assertEqual(len(LOCKED_BOUNDARY_LP_POOLS), 3)
        self.assertEqual(LOCKED_BOUNDARY_LP_POOLS[0]["pool"], "8Pnv6wtWLc2ChUQpCvUUqHpJTJCbAdaufDfwzdA7bXNj")
        self.assertEqual(LOCKED_BOUNDARY_LP_POOLS[0]["stacc_fee_share_bps"], 10_000)
        self.assertEqual(LOCKED_BOUNDARY_LP_POOLS[1]["pool"], "GMHYkP8imvLHb4BmH68rpoj8stbpJ7JXPEUaBeaAUUHJ")
        self.assertEqual(LOCKED_BOUNDARY_LP_POOLS[1]["stacc_fee_share_bps"], 9_986)
        self.assertEqual(LOCKED_BOUNDARY_LP_POOLS[2]["pool"], "HMbiYcA9hrY72iMMejbfmPoqPNRb9jEFUMT8pJFeWBTM")
        self.assertEqual(LOCKED_BOUNDARY_LP_POOLS[2]["stacc_fee_share_bps"], 9_663)
        self.assertEqual(LOCKED_BOUNDARY_LP_POOLS[2]["token_b"], LIVE_MAINNET_TOKEN_MINTS["jar"])


class TestArbMesh(unittest.TestCase):
    def test_15_cycle_ranking_and_fee_estimator(self) -> None:
        mesh256 = build_locked_lp_arb_mesh(tick_spacing=256, volatility_bps_per_hour=120)
        self.assertEqual(mesh256["cycle_count"], 15)
        self.assertEqual(mesh256["locked_tvl_usd"], sum(p["tvl_usd"] for p in LOCKED_BOUNDARY_LP_POOLS))
        for i in range(1, len(mesh256["cycles"])):
            self.assertGreaterEqual(
                mesh256["cycles"][i - 1]["fee_capture_velocity_usd_per_day"],
                mesh256["cycles"][i]["fee_capture_velocity_usd_per_day"],
            )
        touched = {c["locked_pool_id"] for c in mesh256["cycles"] if c["locked_pool_id"]}
        self.assertEqual(touched, {"meteora-usdc-sol", "meteora-usdt-sol", "raydium-wsol-jar"})

        mesh64 = build_locked_lp_arb_mesh(tick_spacing=64, volatility_bps_per_hour=90)
        self.assertEqual(mesh64["cycle_count"], 15)
        self.assertIn(ORCA_POL_MESH_EDGES[0]["whirlpool_ts64"], mesh64["cycles"][0]["orca_pool_addresses"])

        calm = estimate_optimal_orca_fee_rate(40, 1_000, 20)
        self.assertEqual(calm["regime"], "calm")
        self.assertEqual(calm["fee_rate_hundredths_bps"], 2_500)

        active = estimate_optimal_orca_fee_rate(150, 5_646, 20)
        self.assertEqual(active["regime"], "active")
        self.assertEqual(active["fee_bps"], 78)
        self.assertEqual(active["fee_rate_hundredths_bps"], 7_800)

        surge = estimate_optimal_orca_fee_rate(600, 6_903, 20)
        self.assertEqual(surge["regime"], "surge")
        self.assertEqual(surge["fee_rate_hundredths_bps"], 25_000)


class TestBuilders014(unittest.TestCase):
    def test_all_014_instruction_builders_exact_layouts(self) -> None:
        kset_mint = LIVE_MAINNET_TOKEN_MINTS["kset_1153"]
        kset_vault = LIVE_MAINNET_BOOTSTRAP_REGISTRY["stack1_market_1153"]["kset"]["vault"]
        dest = LIVE_MAINNET_BOOTSTRAP_REGISTRY["stack3_pol_coin"]["vault"]

        wrap_ix = build_kash_wrap_from_buy_ix(trader=PAYER, market_id=1153, outcome=0, amount_usdc=5_000_000, transfer_fee_bps=20)
        self.assertEqual(len(wrap_ix.data), 50)
        self.assertEqual(wrap_ix.data[0], 1)
        self.assertEqual(len(wrap_ix.keys), 13)

        unwrap_ix = build_kash_wrap_unwrap_and_sell_ix(owner=PAYER, market_id=1153, outcome=0, shares_in=1_000_000, transfer_fee_bps=20)
        self.assertEqual(len(unwrap_ix.data), 34)
        self.assertEqual(unwrap_ix.data[0], 4)
        self.assertEqual(len(unwrap_ix.keys), 13)

        split_ix = build_kash_tranche_split_ix(user=PAYER, market_id=1153, outcome=0, assets_in_usdc=5_000_000)
        self.assertEqual(len(split_ix.data), 25)
        self.assertEqual(split_ix.data[0], 1)
        self.assertEqual(len(split_ix.keys), 15)

        merge_1 = build_kash_tranche_merge_ix(user=PAYER, market_id=1153, outcome=0, units=1_000_000, exit_mode=1, deadline=1_800_000_000)
        self.assertEqual(len(merge_1.data), 26)
        self.assertEqual(merge_1.data[0], 4)
        self.assertEqual(len(merge_1.keys), 15)

        merge_0 = build_kash_tranche_merge_ix(user=PAYER, market_id=1153, outcome=0, units=1_000_000, exit_mode=0, deadline=1_800_000_000)
        self.assertEqual(len(merge_0.data), 26)
        self.assertEqual(len(merge_0.keys), 12)

        kset_mint_ix = build_kash_tranche_mint_kset_ix(user=PAYER, market_id=1153, num_outcomes=2, max_total_usdc=2_000_000)
        self.assertEqual(len(kset_mint_ix.data), 20 + 8 * 2)
        self.assertEqual(kset_mint_ix.data[0], 11)
        self.assertEqual(len(kset_mint_ix.keys), 14)

        kset_redeem_1 = build_kash_tranche_redeem_kset_ix(user=PAYER, market_id=1153, num_outcomes=2, units=1_000_000, exit_mode=1, deadline=1_800_000_000)
        self.assertEqual(len(kset_redeem_1.data), 26)
        self.assertEqual(kset_redeem_1.data[0], 13)
        self.assertEqual(len(kset_redeem_1.keys), 14)

        init_pool = build_kash_lending_init_pool_ix(payer=PAYER, market_id=1153, collateral_mint=kset_mint, collateral_vault_source=kset_vault)
        self.assertEqual(len(init_pool.data), 49)
        self.assertEqual(init_pool.data[0], 0)
        self.assertEqual(len(init_pool.keys), 15)
        self.assertEqual(init_pool.keys[14].pubkey, LIVE_MAINNET_BOOTSTRAP_REGISTRY["monolith"]["protocol_config"])

        init_lender = build_kash_lending_init_lender_pos_ix(payer=PAYER, market_id=1153, collateral_mint=kset_mint)
        self.assertEqual(len(init_lender.data), 1)
        self.assertEqual(init_lender.data[0], 3)
        self.assertEqual(len(init_lender.keys), 5)

        deposit_ix = build_kash_lending_deposit_usdc_ix(owner=PAYER, market_id=1153, collateral_mint=kset_mint, amount_usdc=25_000_000)
        self.assertEqual(len(deposit_ix.data), 9)
        self.assertEqual(deposit_ix.data[0], 4)
        self.assertEqual(len(deposit_ix.keys), 7)

        borrow_ix = build_kash_lending_borrow_usdc_ix(owner=PAYER, market_id=1153, collateral_mint=kset_mint, collateral_vault_source=kset_vault, amount_usdc=10_000_000)
        self.assertEqual(len(borrow_ix.data), 9)
        self.assertEqual(borrow_ix.data[0], 9)
        self.assertEqual(len(borrow_ix.keys), 11)

        repay_ix = build_kash_lending_repay_usdc_ix(payer=PAYER, market_id=1153, collateral_mint=kset_mint, amount_usdc=10_000_000)
        self.assertEqual(len(repay_ix.data), 9)
        self.assertEqual(repay_ix.data[0], 10)
        self.assertEqual(len(repay_ix.keys), 7)

        liq_ix = build_kash_lending_crank_liquidate_ix(keeper=PAYER, borrower=FEE_AUTH, market_id=1153, collateral_mint=kset_mint, collateral_vault_source=kset_vault, repay_usdc=5_000_000)
        self.assertEqual(len(liq_ix.data), 9)
        self.assertEqual(liq_ix.data[0], 17)
        self.assertEqual(len(liq_ix.keys), 14)

        perp_init = build_kash_perp_init_market_ix(payer=PAYER, market_id=1153, outcome=0)
        self.assertEqual(len(perp_init.data), 73)
        self.assertEqual(perp_init.data[0], 0)
        self.assertEqual(len(perp_init.keys), 11)

        perp_open = build_kash_perp_open_position_ix(trader=PAYER, market_id=1153, outcome=0, side="long", margin_usdc=10_000_000)
        self.assertEqual(len(perp_open.data), 34)
        self.assertEqual(perp_open.data[0], 4)
        self.assertEqual(len(perp_open.keys), 11)

        pol_init = build_kash_pol_init_ix(payer=PAYER, coin_id=1)
        self.assertEqual(len(pol_init.data), 28)
        self.assertEqual(pol_init.data[0], 26)
        self.assertEqual(len(pol_init.keys), 6)

        pol_xfer = build_kash_pol_transfer_ix(creator=PAYER, coin_id=1, amount=500_000_000_000, destination_token_account=dest)
        self.assertEqual(len(pol_xfer.data), 17)
        self.assertEqual(pol_xfer.data[0], 27)
        self.assertEqual(len(pol_xfer.keys), 5)

        basket_mint = build_kash_basket_mint_ix(depositor=PAYER, basket_id=1, basket_units=1_000_000)
        self.assertEqual(len(basket_mint.data), 9 + 12 * 8)
        self.assertEqual(basket_mint.data[0], 0x32)
        self.assertEqual(len(basket_mint.keys), 6 + 12 * 3)

        basket_redeem = build_kash_basket_redeem_ix(user=PAYER, basket_id=1, burn_units=1_000_000, min_usdc_out=0)
        self.assertEqual(len(basket_redeem.data), 17)
        self.assertEqual(basket_redeem.data[0], 0x33)
        self.assertEqual(len(basket_redeem.keys), 9 + 12 * 3)

        orca_ix = build_orca_set_fee_rate_ix(
            whirlpools_config=ORCA_POL_MESH_CONFIG["whirlpools_config"],
            whirlpool=ORCA_POL_MESH_EDGES[0]["whirlpool_ts256"],
            fee_authority=FEE_AUTH,
            fee_rate_hundredths_bps=10_000,
        )
        self.assertEqual(len(orca_ix.data), 10)
        self.assertEqual(orca_ix.data[:8], ORCA_SET_FEE_RATE_DISCRIMINATOR)
        self.assertEqual(int.from_bytes(orca_ix.data[8:10], "little"), 10_000)
        self.assertEqual(len(orca_ix.keys), 3)
        self.assertTrue(orca_ix.keys[2].is_signer)
        with self.assertRaises(ValueError):
            build_orca_set_fee_rate_ix(
                whirlpools_config=ORCA_POL_MESH_CONFIG["whirlpools_config"],
                whirlpool=ORCA_POL_MESH_EDGES[0]["whirlpool_ts256"],
                fee_authority=FEE_AUTH,
                fee_rate_hundredths_bps=60_001,
            )

        # Multi-module 0x81 bundle parity (matches sdk/test/registry-mesh-builders.test.ts)
        v1 = build_unsigned_transaction_v1(
            fee_payer=PAYER,
            instructions=[
                wrap_monolith_instruction("kash_longtail", basket_redeem),
                wrap_monolith_instruction("kash_lending", deposit_ix),
                orca_ix,
            ],
        )
        self.assertEqual(v1.total_bytes, 1975)
        self.assertTrue(v1.fits_v1_limit)
        self.assertTrue(inspect_transaction_v1_wire(v1.unsigned_tx_bytes)["ok"])

        # Verify every single pack_action_v1 preset packs cleanly into 0x81 <= 4,096 B
        for action in ACTION_PRESET_MODULE_KEY:
            tx = pack_action_v1(action)
            self.assertEqual(tx.unsigned_tx_bytes[0], V1_VERSION_PREFIX, action)
            self.assertTrue(tx.fits_v1_limit, action)
            self.assertLessEqual(tx.total_bytes, V1_MAX_TX_BYTES, action)
            self.assertTrue(inspect_transaction_v1_wire(tx.unsigned_tx_bytes)["ok"], action)


class TestWatchStdlib(unittest.TestCase):
    def test_rfc6455_accept_key_and_frame_roundtrip(self) -> None:
        # RFC 6455 Section 1.3 canonical example
        self.assertEqual(
            compute_ws_accept_key("dGhlIHNhbXBsZSBub25jZQ=="),
            "s3pPLMBiTxaQ9kYGzzhZRbK+xOo=",
        )
        for payload in (b"", b"hello", b"A" * 200, b"B" * 70_000):
            for masked in (True, False):
                frame = encode_ws_frame(payload, opcode=WS_OP_TEXT, fin=True, masked=masked, mask_key=b"\x12\x34\x56\x78" if masked else None)
                dec = decode_ws_frame(frame)
                self.assertIsNotNone(dec)
                assert dec is not None
                fin, op, out, consumed = dec
                self.assertTrue(fin)
                self.assertEqual(op, WS_OP_TEXT)
                self.assertEqual(out, payload)
                self.assertEqual(consumed, len(frame))
                # Truncated frame returns None
                self.assertIsNone(decode_ws_frame(frame[:-1]))

    def test_sse_parser_and_solana_wss_normalizers(self) -> None:
        raw_lines = iter([
            ": heartbeat\n",
            "event: init\n",
            "id: 1\n",
            'data: {"slot":478821313,"transport":"edge-sse"}\n',
            "\n",
            "event: slot_tick\n",
            'data: {"seq":1,"slot":478821314,"rpcMs":42}\n',
            "\n",
        ])
        events = list(parse_sse_lines(raw_lines, source="http://127.0.0.1:4030/v1/stream"))
        self.assertEqual(len(events), 2)
        self.assertEqual(events[0]["event"], "init")
        self.assertEqual(events[0]["data"]["slot"], 478821313)
        self.assertEqual(events[1]["event"], "slot_tick")
        self.assertIn("slot=478821314", format_watch_event(events[1]))

        reqs, req_meta = build_solana_wss_subscriptions()
        self.assertEqual(len(reqs), 5)
        self.assertEqual(reqs[0]["method"], "slotSubscribe")
        self.assertEqual(reqs[1]["method"], "logsSubscribe")
        self.assertEqual(reqs[1]["params"][0]["mentions"], [KASH_PROTOCOL_DEFAULT_PROGRAM_ID])
        acct_addrs = [r["params"][0] for r in reqs[2:]]
        self.assertEqual(
            acct_addrs,
            [
                "8Pnv6wtWLc2ChUQpCvUUqHpJTJCbAdaufDfwzdA7bXNj",
                "GMHYkP8imvLHb4BmH68rpoj8stbpJ7JXPEUaBeaAUUHJ",
                "HMbiYcA9hrY72iMMejbfmPoqPNRb9jEFUMT8pJFeWBTM",
            ],
        )

        sub_meta = {101: req_meta[1], 102: req_meta[2], 103: req_meta[3]}
        slot_ev = normalize_solana_wss_message(
            {"method": "slotNotification", "params": {"subscription": 101, "result": {"slot": 500, "parent": 499, "root": 470}}},
            source="wss://mock",
            sub_meta=sub_meta,
        )
        assert slot_ev is not None
        self.assertEqual(slot_ev["event"], "slot")
        self.assertEqual(slot_ev["slot"], 500)
        self.assertIn("slot=500", format_watch_event(slot_ev))

        logs_ev = normalize_solana_wss_message(
            {"method": "logsNotification", "params": {"subscription": 102, "result": {"context": {"slot": 501}, "value": {"signature": "5abc", "err": None, "logs": ["Program log: ok"]}}}},
            source="wss://mock",
            sub_meta=sub_meta,
        )
        assert logs_ev is not None
        self.assertEqual(logs_ev["event"], "logs")
        self.assertEqual(logs_ev["program_id"], KASH_PROTOCOL_DEFAULT_PROGRAM_ID)

        acct_ev = normalize_solana_wss_message(
            {
                "method": "accountNotification",
                "params": {
                    "subscription": 103,
                    "result": {
                        "context": {"slot": 502},
                        "value": {
                            "lamports": 123456,
                            "owner": "Eo7WjKq67rjJQSZxS6z3YkapzY3eMj6Xy8X5EQVn5UaB",
                            "data": [base64.b64encode(b"\x01" * 16).decode("ascii"), "base64"],
                        },
                    },
                },
            },
            source="wss://mock",
            sub_meta=sub_meta,
        )
        assert acct_ev is not None
        self.assertEqual(acct_ev["event"], "account")
        self.assertEqual(acct_ev["pool_id"], "meteora-usdc-sol")
        self.assertEqual(acct_ev["data_len"], 16)

    def test_loopback_sse_and_rfc6455_ws_client(self) -> None:
        # 1. Local HTTP SSE server test
        class SseHandler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.end_headers()
                self.wfile.write(b'event: init\ndata: {"slot":100}\n\n')
                self.wfile.write(b'event: slot_tick\ndata: {"slot":101,"seq":1}\n\n')
                self.wfile.flush()

            def log_message(self, format: str, *args: object) -> None:
                pass

        httpd = HTTPServer(("127.0.0.1", 0), SseHandler)
        port = httpd.server_address[1]
        t_http = threading.Thread(target=httpd.handle_request, daemon=True)
        t_http.start()
        try:
            evs = list(stream_sse(f"http://127.0.0.1:{port}/v1/stream", max_events=2, duration_sec=3.0))
            self.assertEqual(len(evs), 2)
            self.assertEqual(evs[0]["data"]["slot"], 100)
            self.assertEqual(evs[1]["data"]["slot"], 101)
        finally:
            httpd.server_close()

        # 2. Local RFC 6455 WS server test (handshake + ping/pong + fragmented message)
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        srv.bind(("127.0.0.1", 0))
        srv.listen(1)
        ws_port = srv.getsockname()[1]
        received_from_client: list[str] = []
        pong_received = []

        def ws_server() -> None:
            conn, _ = srv.accept()
            try:
                req = b""
                while b"\r\n\r\n" not in req:
                    req += conn.recv(4096)
                ws_key = ""
                for line in req.decode("ascii").split("\r\n"):
                    if line.lower().startswith("sec-websocket-key:"):
                        ws_key = line.split(":", 1)[1].strip()
                accept = compute_ws_accept_key(ws_key)
                resp = (
                    "HTTP/1.1 101 Switching Protocols\r\n"
                    "Upgrade: websocket\r\n"
                    "Connection: Upgrade\r\n"
                    f"Sec-WebSocket-Accept: {accept}\r\n\r\n"
                ).encode("ascii")
                conn.sendall(resp)
                # Read client masked text frame
                buf = conn.recv(4096)
                dec = decode_ws_frame(buf)
                if dec is not None:
                    received_from_client.append(dec[2].decode("utf-8"))
                # Send PING + fragmented TEXT message
                conn.sendall(encode_ws_frame(b"hi", opcode=WS_OP_PING, fin=True, masked=False))
                conn.sendall(encode_ws_frame(b'{"slot":', opcode=WS_OP_TEXT, fin=False, masked=False))
                conn.sendall(encode_ws_frame(b"777}", opcode=WS_OP_CONTINUATION, fin=True, masked=False))
                # Read client PONG
                pong_buf = conn.recv(4096)
                pdec = decode_ws_frame(pong_buf)
                if pdec is not None and pdec[1] == WS_OP_PONG:
                    pong_received.append(pdec[2])
                conn.sendall(encode_ws_frame(b"", opcode=WS_OP_CLOSE, fin=True, masked=False))
            finally:
                conn.close()
                srv.close()

        t_ws = threading.Thread(target=ws_server, daemon=True)
        t_ws.start()
        client = MinimalWebSocketClient(f"ws://127.0.0.1:{ws_port}/", connect_timeout=3.0)
        client.connect()
        client.send_json({"method": "slotSubscribe"})
        msg = client.recv_text(timeout=3.0)
        client.close()
        t_ws.join(timeout=3.0)

        self.assertEqual(msg, '{"slot":777}')
        self.assertEqual(json.loads(received_from_client[0])["method"], "slotSubscribe")
        self.assertEqual(pong_received, [b"hi"])


class TestCli014(unittest.TestCase):
    def _run_json(self, argv: list[str]) -> dict:
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cli_main(argv)
        self.assertEqual(rc, 0)
        return json.loads(buf.getvalue())

    def test_new_014_cli_commands_and_all_tx_actions(self) -> None:
        self.assertEqual(__version__, "0.1.5")

        reg = self._run_json(["registry", "--verify-pdas", "--json"])
        self.assertEqual(reg["monolith"]["program_id"], KASH_PROTOCOL_DEFAULT_PROGRAM_ID)
        self.assertEqual(len(reg["derived_orca_pools"]), 6)

        mesh = self._run_json(["arb-mesh", "--tick-spacing", "256", "--vol-bps", "120", "--json"])
        self.assertEqual(mesh["cycle_count"], 15)

        ofr = self._run_json(["orca-fee-rate", "--edge", "wsol", "--vol-bps", "150", "--json"])
        self.assertEqual(ofr["ix_data_bytes"], 10)
        self.assertEqual(ofr["ix_accounts"], 3)
        self.assertEqual(ofr["selected_fee_rate_hundredths_bps"], 7_800)
        self.assertTrue(ofr["fits_v1_limit"])

        pp = self._run_json(["perp-probe", "--reserve-usd", "10000", "--pi0-bps", "5000", "--pi1-bps", "7000", "--json"])
        self.assertTrue(pp["meets_hard_min_reserve"])
        self.assertTrue(pp["manipulation_floor"]["one_slot_attack_unprofitable"])

        for action in ACTION_PRESET_MODULE_KEY:
            tx_res = self._run_json(["tx", action, "--json"])
            self.assertTrue(tx_res["fits_v1_limit"], action)
            self.assertEqual(tx_res["wire_inspection"]["version_byte"], 0x81, action)
            pv_res = self._run_json(["pack-v1", "--preset", action, "--json"])
            self.assertEqual(pv_res["v1_wire_bytes"], tx_res["v1_wire_bytes"], action)

    def test_zero_dependencies_and_zero_forbidden_dashes(self) -> None:
        root = Path(__file__).resolve().parents[1]
        pyproject = (root / "pyproject.toml").read_text(encoding="utf-8")
        self.assertIn("dependencies = []", pyproject)
        self.assertIn('version = "0.1.5"', pyproject)

        import re

        dbl = chr(45) * 2
        flag_pat = re.compile(re.escape(dbl) + r"[a-zA-Z0-9][a-zA-Z0-9_-]*")
        for path in [
            root / "README.md",
            root / "pyproject.toml",
            *sorted((root / "src" / "kash_longtail").glob("*.py")),
            *sorted((root / "tests").glob("*.py")),
        ]:
            text = path.read_text(encoding="utf-8")
            self.assertNotIn("\u2014", text, f"Forbidden em dash in {path}")
            self.assertNotIn("\u2013", text, f"Forbidden en dash in {path}")
            for lineno, line in enumerate(text.splitlines(), 1):
                cleaned = flag_pat.sub("", line)
                self.assertNotIn(dbl, cleaned, f"Forbidden double hyphen in {path}:{lineno}")


if __name__ == "__main__":
    unittest.main()
