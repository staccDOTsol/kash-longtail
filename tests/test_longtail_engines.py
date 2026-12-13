"""Unit tests for all longtail calculators in kash_longtail.engines."""

from __future__ import annotations

import unittest

from kash_longtail import (
    WAD,
    SplitVault,
    analytic_genesis_snipe,
    buy,
    cancel,
    cancellation_crossover,
    claim,
    creator_rebate_corridor,
    dispute_insurance_breakeven,
    genesis,
    genesis_snipe_exact,
    kset_cancel_crossover,
    kset_floor_wad,
    l1_vs_l2_distortion,
    levered_carry_apr_on_cost,
    levered_carry_apr_on_par,
    optimal_kset_unwind_order,
    post_freeze_carry_quote,
    resolve_mask,
    resolve_single,
    simulate_kset_skewed_convexity,
    split_sell_rebate_report,
    unlevered_carry_apr,
    wrap_mint_shares_virtual_floor,
    wrap_redeem_pos_virtual_floor,
)


class TestLongtailEngines(unittest.TestCase):
    def test_kset_skewed_convexity_and_distortion(self) -> None:
        m0 = genesis(2, 20_000_000)
        m1, _ = buy(m0, 0, 400_000_000)
        floor = kset_floor_wad(m1.reserve, m1.aggregate, 2, WAD)
        self.assertGreater(floor, 0)
        sim = simulate_kset_skewed_convexity(m1, quantity_wad=WAD, ltv_bps=9_000)
        self.assertGreater(sim.max_safe_borrow_usdc, 0)
        self.assertGreater(sim.max_underdog_multiple_bps, 10_000)

        m_mod, _ = buy(m0, 0, 50_000_000)
        dist = l1_vs_l2_distortion(m_mod)
        self.assertEqual(dist["top_underdog_outcome"], 1)
        self.assertGreater(dist["top_underdog_gap_bps"], 1000)
        dist_ext = l1_vs_l2_distortion(m1)
        self.assertGreater(dist_ext["top_underdog_gap_bps"], 250)

    def test_w5_split_sell_super_additivity_and_unwind_order(self) -> None:
        m0 = genesis(2, 1_000_000_000, fee_bps=100, sell_fee_bps=50)
        m1, bought = buy(m0, 0, 100_000_000_000)
        rep = split_sell_rebate_report(m1, 0, int(bought * 0.90), k_chunks=16)
        self.assertGreater(rep["split_net_usdc"], rep["single_shot_net_usdc"])
        self.assertGreater(rep["gain_bps"], 10.0)

        m3 = genesis(3, 1_000_000_000)
        m3, t0 = buy(m3, 0, 80_000_000_000)
        m3, t1 = buy(m3, 1, 20_000_000_000)
        m3, t2 = buy(m3, 2, 5_000_000_000)
        order = optimal_kset_unwind_order(m3, [t0 // 2, t1 // 2, t2 // 2])
        self.assertGreater(order["best_usdc"], order["worst_usdc"])

    def test_w9_genesis_snipe_exact_zero_sum(self) -> None:
        exact = genesis_snipe_exact(10, 20_000_000, fee_bps=100, rebate_rate=0.90)
        ana = analytic_genesis_snipe(10, 20.0, fee_bps=100, rebate_rate=0.90)
        self.assertTrue(exact["zero_sum_exact"])
        self.assertAlmostEqual(exact["net_profit_usd"], ana["profit_opt"], delta=0.05)
        self.assertGreater(exact["seed_recovery_pct"], 67.0)

    def test_carry_and_dispute_insurance(self) -> None:
        hpr, apr_u = unlevered_carry_apr(0.03, 24.0)
        _, apr_lc = levered_carry_apr_on_cost(0.03, 24.0, 0.80, 0.10)
        _, apr_lp = levered_carry_apr_on_par(0.03, 24.0, 0.80, 0.10)
        self.assertGreater(apr_lc, apr_u)
        self.assertGreater(apr_lp, apr_lc)
        self.assertGreater(hpr, 0.03)

        ins = dispute_insurance_breakeven(0.03, 0.02, 0.80)
        self.assertAlmostEqual(ins["escrow_solvency_ratio"], 1.0, places=12)
        self.assertAlmostEqual(ins["breakeven_reversal_prob"], 0.026, places=6)

        m = genesis(2, 100_000_000)
        m, _ = buy(m, 0, 500_000_000)
        q = post_freeze_carry_quote(m.reserve, m.supplies[0], 100 * WAD, 300, 24)
        self.assertGreater(q["net_carry_profit_usdc"], 0)
        self.assertGreater(q["annualized_net_apr_bps"], 50_000)

    def test_cancel_crossover_and_split_vault_conservation(self) -> None:
        m = genesis(4, 50_000_000)
        m, tok0 = buy(m, 0, 200_000_000)
        m, tok1 = buy(m, 1, 10_000_000)

        xover = cancellation_crossover(m.reserve, m.aggregate, m.supplies, 0, WAD, int(0.10 * WAD))
        self.assertTrue(xover["prefer_cancel"])
        ks_x = kset_cancel_crossover(m, WAD)
        self.assertGreater(ks_x["cancel_bonus_vs_fav_pct"], 0.0)

        for mode in ("res0", "res1", "multi", "cancel"):
            sv = SplitVault(outcome=0)
            r_a, c_a = sv.split(tok0 // 2)
            r_b, c_b = sv.split(tok0 - tok0 // 2)
            term_m = (
                resolve_single(m, 0)
                if mode == "res0"
                else (resolve_single(m, 1) if mode == "res1" else (resolve_mask(m, 0b0011) if mode == "multi" else cancel(m)))
            )
            _, direct = claim(term_m, 0, tok0)
            sv.settle(term_m)
            paid = sv.claim_r(r_a) + sv.claim_c(c_a) + sv.claim_r(r_b) + sv.claim_c(c_b)
            self.assertEqual(paid, direct)

    def test_creator_rebate_corridor_and_virtual_wrap(self) -> None:
        cor = creator_rebate_corridor(0.90)
        self.assertAlmostEqual(cor["structural_edge_bps"], 178.02, delta=0.1)
        self.assertAlmostEqual(cor["breakeven_volume_usd"], 2222.2222, delta=0.01)

        shares = wrap_mint_shares_virtual_floor(10 * WAD, 0, 0)
        redeemed = wrap_redeem_pos_virtual_floor(shares, shares, 10 * WAD)
        self.assertEqual(redeemed, 10 * WAD)


if __name__ == "__main__":
    unittest.main()
