"""Byte-exact SIMD-0385 0x81 TransactionV1 (4,096 B) serialization and packing tests."""

from __future__ import annotations

import unittest

from kash_longtail import (
    DEFAULT_LOADED_ACCOUNTS_DATA_SIZE,
    KASH_PROTOCOL_MONOLITH_BYTES,
    KASH_PROTOCOL_MONOLITH_RENT_SOL_1X,
    KASH_PROTOCOL_MONOLITH_SHA256,
    LEAN_THEOREM_COUNT,
    STACC_GOLDMINE_URL,
    V0_MAX_TX_BYTES,
    V1_CFG_CU_LIMIT,
    V1_CFG_LOADED_ACCOUNTS_DATA_SIZE,
    V1_CFG_PRIORITY_FEE,
    V1_MAX_TX_BYTES,
    V1_VERSION_PREFIX,
    AccountMeta,
    Instruction,
    V1TxConfig,
    build_create_market_v1,
    build_unsigned_transaction_v1,
    deterministic_pubkey,
    inspect_transaction_v1_wire,
    pack_basket_mint_v1,
    pack_kset_mint_v1,
    pack_lending_withdraw_reserves_v1,
    pack_renounced_pol_coin_v1,
    pack_snapshot_market_frozen_v1,
    pack_toro_init_protocol_config_v1,
    pack_w5_split_sell_v1,
)


class TestTransactionV1(unittest.TestCase):
    def test_header_dedup_and_config_mask(self) -> None:
        payer = deterministic_pubkey("payer")
        acct = deterministic_pubkey("shared")
        prog = deterministic_pubkey("prog")
        ix1 = Instruction(
            program_id=prog,
            keys=(AccountMeta(payer, True, True), AccountMeta(acct, False, False)),
            data=b"\x01\x02\x03",
        )
        ix2 = Instruction(
            program_id=prog,
            keys=(AccountMeta(acct, False, True),),
            data=b"\x04\x05",
        )
        tx = build_unsigned_transaction_v1(
            fee_payer=payer,
            instructions=[ix1, ix2],
            config=V1TxConfig(
                priority_fee_lamports=10_000,
                compute_unit_limit=300_000,
                loaded_accounts_data_size_limit=DEFAULT_LOADED_ACCOUNTS_DATA_SIZE,
            ),
        )
        self.assertEqual(tx.unsigned_tx_bytes[0], V1_VERSION_PREFIX)
        self.assertEqual(tx.num_signers, 1)
        self.assertEqual(tx.num_addresses, 3)  # payer, shared (upgraded to writable), prog
        self.assertEqual(tx.num_instructions, 2)
        self.assertEqual(
            tx.config_mask,
            V1_CFG_PRIORITY_FEE | V1_CFG_CU_LIMIT | V1_CFG_LOADED_ACCOUNTS_DATA_SIZE,
        )
        insp = inspect_transaction_v1_wire(tx.unsigned_tx_bytes)
        self.assertTrue(insp["ok"])
        self.assertTrue(insp["is_v1"])
        self.assertEqual(insp["fee_payer"], payer)
        self.assertEqual(insp["num_addresses"], 3)

    def test_w5_16_chunk_split_sell_fits_4kb_v1_and_beats_v0_limit(self) -> None:
        tx = pack_w5_split_sell_v1(chunks=16)
        self.assertEqual(tx.unsigned_tx_bytes[0], 0x81)
        self.assertEqual(tx.num_instructions, 16)
        self.assertEqual(tx.num_addresses, 9)
        self.assertEqual(tx.total_bytes, 1402)
        self.assertEqual(tx.v0_equivalent_bytes, 1368)
        self.assertTrue(tx.fits_v1_limit)
        self.assertFalse(tx.fits_v0_limit)
        self.assertLessEqual(tx.total_bytes, V1_MAX_TX_BYTES)

    def test_basket_12_leg_mint_fits_4kb_v1_exceeds_v0_without_alt(self) -> None:
        tx = pack_basket_mint_v1(legs=12)
        self.assertEqual(tx.unsigned_tx_bytes[0], 0x81)
        self.assertEqual(tx.num_addresses, 43)
        self.assertEqual(tx.total_bytes, 1650)
        self.assertEqual(tx.v0_equivalent_bytes, 1631)
        self.assertTrue(tx.fits_v1_limit)
        self.assertLessEqual(tx.total_bytes, V1_MAX_TX_BYTES)
        self.assertGreater(tx.v0_equivalent_bytes, V0_MAX_TX_BYTES)
        self.assertFalse(tx.fits_v0_limit)

    def test_kset_10_outcome_mint_fits_4kb_v1(self) -> None:
        tx = pack_kset_mint_v1(num_outcomes=10)
        self.assertEqual(tx.unsigned_tx_bytes[0], 0x81)
        self.assertTrue(tx.fits_v1_limit)
        self.assertLessEqual(tx.total_bytes, V1_MAX_TX_BYTES)

    def test_final_monolith_abi_0x81_cross_language_parity(self) -> None:
        self.assertEqual(KASH_PROTOCOL_MONOLITH_SHA256, "149d0cf6b56fea4af90b5761ba199a1356bdd3a24a8c8b074406ed218dc4ec84")
        self.assertEqual(KASH_PROTOCOL_MONOLITH_BYTES, 837_024)
        self.assertAlmostEqual(KASH_PROTOCOL_MONOLITH_RENT_SOL_1X, 4.2538, places=4)
        self.assertEqual(LEAN_THEOREM_COUNT, 459)
        self.assertEqual(STACC_GOLDMINE_URL, "https://staccgoldmine.fun")

        pol = pack_renounced_pol_coin_v1()
        self.assertEqual(pol.total_bytes, 400)
        self.assertEqual(pol.num_addresses, 7)
        self.assertEqual(pol.num_instructions, 2)
        self.assertEqual(pol.config_mask, V1_CFG_LOADED_ACCOUNTS_DATA_SIZE)
        self.assertTrue(inspect_transaction_v1_wire(pol.unsigned_tx_bytes)["ok"])

        snap = pack_snapshot_market_frozen_v1()
        self.assertEqual(snap.total_bytes, 320)
        self.assertEqual(snap.num_addresses, 5)
        self.assertEqual(snap.num_instructions, 1)
        self.assertEqual(snap.config_mask, V1_CFG_LOADED_ACCOUNTS_DATA_SIZE)

        toro = pack_toro_init_protocol_config_v1()
        self.assertEqual(toro.total_bytes, 314)
        self.assertEqual(toro.num_addresses, 6)
        self.assertEqual(toro.num_instructions, 1)
        self.assertEqual(toro.config_mask, V1_CFG_LOADED_ACCOUNTS_DATA_SIZE)

        lend = pack_lending_withdraw_reserves_v1()
        self.assertEqual(lend.total_bytes, 387)
        self.assertEqual(lend.num_addresses, 8)
        self.assertEqual(lend.num_instructions, 1)
        self.assertEqual(lend.config_mask, V1_CFG_LOADED_ACCOUNTS_DATA_SIZE)

        cm = build_create_market_v1(template_id=5, num_outcomes=100, resolve_time=1_900_000_000, seed_usdc=20_000_000)
        self.assertEqual(cm["compute_unit_limit"], 300_000)
        self.assertEqual(cm["tx"].total_bytes, 582)

    def test_ceiling_enforcement(self) -> None:
        payer = deterministic_pubkey("payer")
        prog = deterministic_pubkey("prog")
        huge_ix = Instruction(
            program_id=prog,
            keys=(AccountMeta(payer, True, True),),
            data=b"\xab" * 4100,
        )
        with self.assertRaises(ValueError):
            build_unsigned_transaction_v1(payer, [huge_ix], enforce_limit=True)


if __name__ == "__main__":
    unittest.main()
