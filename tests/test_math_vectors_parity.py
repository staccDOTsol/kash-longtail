"""100% bit-exact 0-wei differential parity tests across ALL 11 suites of formal/math-vectors.json."""

from __future__ import annotations

import json
from pathlib import Path
import unittest

from kash_longtail import (
    BPS,
    WAD,
    CurveMarket,
    Snapshot,
    aggregate,
    buy,
    cancel,
    capital_shares,
    claim,
    distribute_tranche_claims,
    evaluate_cascade_band_exact,
    freeze_cliff_max_ltv_bps,
    genesis,
    isqrt,
    kset_floor_from_lambda_wad,
    kset_floor_wad,
    liquidity_coeff,
    marginal_prices_all,
    mul_div,
    multi_winner_kset_floor_wad,
    multi_winner_winning_supply,
    perp_manipulation_floor,
    protocol_fee,
    sell,
    sell_quote,
    single_leg_net_sell_value_usdc,
    snapshot_refund_wad,
    to_usdc,
    weight,
    winning_payout_per_token_wad,
)

VECTORS_PATH = Path(__file__).resolve().parents[3] / "formal" / "math-vectors.json"


class TestMathVectorsParity(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        if not VECTORS_PATH.exists():
            raise unittest.SkipTest(f"formal/math-vectors.json not present at {VECTORS_PATH}")
        cls.vectors = json.loads(VECTORS_PATH.read_text(encoding="utf-8"))

    def assert_state_matches(self, actual: CurveMarket, expected: dict) -> None:
        n = expected["n"]
        self.assertEqual(actual.n, n)
        self.assertEqual([str(s) for s in actual.supplies], expected["supplies_wad"])
        self.assertEqual([str(weight(n, i)) for i in range(n)], expected["weights_wad"])
        self.assertEqual(str(actual.reserve), expected["reserve_wad"])
        self.assertEqual(str(actual.aggregate), expected["aggregate"])
        self.assertEqual(str(isqrt(actual.aggregate)), expected["norm"])
        lam = liquidity_coeff(actual.reserve, actual.aggregate)
        self.assertEqual(str(lam), expected["lambda_wad"])
        self.assertEqual(str(actual.balance_usdc), expected["balance_usdc"])
        self.assertEqual(str(actual.fees_usdc), expected["fees_usdc"])

        prices = marginal_prices_all(actual.supplies, actual.reserve, actual.aggregate)
        self.assertEqual([str(p) for p in prices], expected["marginal_prices_wad"])
        shares = capital_shares(actual.supplies)
        self.assertEqual([str(s) for s in shares], expected["capital_shares_wad"])
        self.assertEqual(sum(shares), WAD)

        single_win = [winning_payout_per_token_wad(actual.reserve, s) for s in actual.supplies]
        self.assertEqual([str(v) for v in single_win], expected["single_winner_payout_per_wad"])

        kset_exact = kset_floor_wad(actual.reserve, actual.aggregate, n, WAD)
        self.assertEqual(str(kset_exact), expected["kset_floor_exact_lower_per_wad"])
        self.assertEqual(str(kset_floor_from_lambda_wad(lam, n, WAD)), expected["kset_floor_from_lambda_per_wad"])

        cancel_sum = sum(prices)
        self.assertEqual(str(cancel_sum), expected["kset_cancel_payout_per_wad"])
        min_resolved = min(single_win)
        self.assertEqual(str(min_resolved), expected["kset_min_resolved_payout_per_wad"])
        self.assertGreaterEqual(min_resolved, kset_exact)
        self.assertGreaterEqual(cancel_sum, kset_exact)

    def test_suite_1_genesis(self) -> None:
        for v in self.vectors["genesis"]:
            m = genesis(
                v["input"]["n"],
                int(v["input"]["raw_seed_usdc"]),
                int(v["input"]["fee_bps"]),
                int(v["input"]["sell_fee_bps"]),
            )
            self.assert_state_matches(m, v["output"])

    def test_suite_2_buy_sell_sequences(self) -> None:
        for seq in self.vectors["buy_sell_sequences"]:
            m = genesis(seq["initial_n"], int(seq["initial_seed_usdc"]), int(seq["fee_bps"]), int(seq["sell_fee_bps"]))
            for step in seq["steps"]:
                if step["action"] == "buy":
                    m, tok = buy(m, step["outcome"], int(step["gross_usdc"]))
                    self.assertEqual(str(tok), step["quote"]["tokens_wad"])
                    self.assert_state_matches(m, step["state_after"])
                elif step["action"] == "sell":
                    m, net = sell(m, step["outcome"], int(step["tokens_wad"]))
                    self.assertEqual(str(net), step["quote"]["net_usdc"])
                    self.assert_state_matches(m, step["state_after"])

    def test_suite_3_extreme_skew(self) -> None:
        for v in self.vectors["extreme_skew"]:
            m0 = genesis(2, int(v["seed_usdc"]))
            m1, tok = buy(m0, 0, int(v["buy_outcome_0_usdc"]))
            self.assertEqual(str(tok), v["tokens_0_minted_wad"])
            self.assert_state_matches(m1, v["state"])
            self.assertEqual(str(mul_div(m1.supplies[0], WAD, m1.supplies[1])), v["skew_ratio_s0_over_s1_wad"])
            prices = m1.prices()
            kset_cost = prices[0] + prices[1]
            self.assertEqual(str(kset_cost), v["kset_marginal_cost_per_wad"])
            floor = kset_floor_wad(m1.reserve, m1.aggregate, 2, WAD)
            self.assertEqual(str(kset_cost - floor), v["kset_cost_minus_floor_wad"])

    def test_suite_4_max_outcomes_100(self) -> None:
        v = self.vectors["max_outcomes_100"]
        m0 = genesis(v["n"], int(v["initial_seed_usdc"]))
        self.assertEqual(str(weight(v["n"], 0)), v["weight_0_wad"])
        self.assertEqual(str(weight(v["n"], 99)), v["weight_99_wad"])
        self.assertEqual(str(m0.aggregate), v["genesis_aggregate"])
        self.assertEqual(str(m0.lam()), v["genesis_lambda_wad"])
        self.assertEqual(str(kset_floor_wad(m0.reserve, m0.aggregate, v["n"], WAD)), v["genesis_kset_floor_per_wad"])

        m1, t1 = buy(m0, 0, 500_000_000)
        self.assertEqual(str(t1), v["after_buy_0_500usdc_tokens_wad"])
        m2, t2 = buy(m1, 99, 250_000_000)
        self.assertEqual(str(t2), v["after_buy_99_250usdc_tokens_wad"])
        mf, net = sell(m2, 0, 50 * WAD)
        self.assertEqual(str(net), v["after_sell_0_50tok_net_usdc"])

        self.assertEqual(str(mf.reserve), v["final_reserve_wad"])
        self.assertEqual(str(mf.aggregate), v["final_aggregate"])
        self.assertEqual(str(mf.lam()), v["final_lambda_wad"])
        self.assertEqual(str(kset_floor_from_lambda_wad(mf.lam(), v["n"], WAD)), v["kset_floor_1_winner_per_wad"])
        self.assertEqual(str(multi_winner_kset_floor_wad(mf.reserve, mf.aggregate, v["n"], 5, WAD)), v["kset_floor_5_winners_per_wad"])
        mw_mask = (1 << 0) | (1 << 1) | (1 << 2) | (1 << 3) | (1 << 99)
        mw_sum = multi_winner_winning_supply(mf.supplies, mw_mask)
        self.assertEqual(str(mw_sum), v["multi_winner_5_sum_supply_wad"])
        self.assertEqual(str(mul_div(mf.reserve, 5 * WAD, mw_sum)), v["multi_winner_5_kset_payout_per_wad"])

    def test_suite_5_sell_fee_lambda_drift(self) -> None:
        for v in self.vectors["sell_fee_lambda_drift"]:
            m = genesis(2, int(v["seed_usdc"]), int(v["fee_bps"]), int(v["sell_fee_bps"]))
            for r in v["rounds"]:
                lam_before = m.lam()
                self.assertEqual(str(lam_before), r["lambda_before_wad"])
                mb, tok = buy(m, 0, 500_000_000)
                self.assertEqual(str(tok), r["bought_tokens_wad"])
                self.assertEqual(str(mb.lam()), r["lambda_after_buy_wad"])
                m, net = sell(mb, 0, tok)
                self.assertEqual(str(net), r["sell_net_usdc"])
                lam_after = m.lam()
                self.assertEqual(str(lam_after), r["lambda_after_sell_wad"])
                self.assertEqual(str(lam_after - lam_before), r["lambda_gain_wad"])
                self.assertGreater(lam_after, lam_before)

    def test_suite_6_cancellation(self) -> None:
        c0 = self.vectors["cancellation"][0]
        st = c0["state"]
        supplies = tuple(int(x) for x in st["supplies_wad"])
        reserve = int(st["reserve_wad"])
        agg = int(st["aggregate"])
        self.assertEqual(aggregate(supplies), agg)
        snap = Snapshot(reserve, agg, supplies)
        snap_per_wad = [snapshot_refund_wad(snap, i, WAD) for i in range(len(supplies))]
        self.assertEqual([str(x) for x in snap_per_wad], c0["snapshot_refund_per_wad"])
        full_ref = [to_usdc(snapshot_refund_wad(snap, i, s)) for i, s in enumerate(supplies)]
        self.assertEqual([str(x) for x in full_ref], c0["full_supply_refunds_usdc"])
        self.assertEqual(str(sum(full_ref)), c0["sum_full_refunds_usdc"])

        c1 = self.vectors["cancellation"][1]
        m = genesis(2, 50_000_000)
        m, tok = buy(m, 0, 200_000_000)
        m = cancel(m)
        self.assertEqual(str(m.balance_usdc - m.fees_usdc), c1["initial_available_usdc"])
        m, p_u = claim(m, 0, tok)
        self.assertEqual(str(p_u), c1["claim_user_0_usdc"])
        m, p_g0 = claim(m, 0, m.genesis_leg_wad, genesis_leg=True)
        self.assertEqual(str(p_g0), c1["claim_genesis_0_usdc"])
        m, p_g1 = claim(m, 1, m.genesis_leg_wad, genesis_leg=True)
        self.assertEqual(str(p_g1), c1["claim_genesis_1_usdc"])
        self.assertEqual(str(m.balance_usdc - m.fees_usdc), c1["remaining_available_usdc"])
        self.assertEqual(str(m.reserve), c1["remaining_reserve_wad"])

    def test_suite_7_multi_winner(self) -> None:
        for v in self.vectors["multi_winner"]:
            supplies = tuple(int(x) for x in v["supplies_wad"])
            reserve = int(v["reserve_wad"])
            agg = int(v["aggregate"])
            mask = int(v["winning_mask"])
            sum_win = multi_winner_winning_supply(supplies, mask)
            self.assertEqual(str(sum_win), v["sum_winning_supply_wad"])
            self.assertEqual(str(mul_div(reserve, WAD, sum_win)), v["payout_per_winning_wad"])
            kset_pay = mul_div(reserve, v["k"] * WAD, sum_win)
            self.assertEqual(str(kset_pay), v["kset_payout_per_wad"])
            mw_floor = multi_winner_kset_floor_wad(reserve, agg, v["n"], v["k"], WAD)
            self.assertEqual(str(mw_floor), v["kset_multi_winner_floor_wad"])
            self.assertEqual(kset_pay > mw_floor, v["strictly_above_floor"])

    def test_suite_8_tranches(self) -> None:
        for v in self.vectors["tranches"]:
            res = distribute_tranche_claims(
                total_units_wad=int(v["total_units_wad"]),
                senior_cap_per_unit_wad=int(v["senior_cap_per_unit_wad"]),
                total_redeemed_usdc=int(v["total_redeemed_usdc"]),
                senior_holders_wad=[int(x) for x in v["senior_holders_wad"]],
                junior_holders_wad=[int(x) for x in v["junior_holders_wad"]],
            )
            self.assertEqual(str(res["senior_cap_total_usdc"]), v["senior_cap_total_usdc"])
            self.assertEqual(str(res["senior_pool_usdc"]), v["senior_pool_usdc"])
            self.assertEqual(str(res["junior_pool_usdc"]), v["junior_pool_usdc"])
            self.assertEqual([str(x) for x in res["senior_claims_usdc"]], v["senior_claims_usdc"])
            self.assertEqual([str(x) for x in res["junior_claims_usdc"]], v["junior_claims_usdc"])
            self.assertEqual(str(res["senior_dust_usdc"]), v["senior_dust_usdc"])
            self.assertEqual(str(res["junior_dust_usdc"]), v["junior_dust_usdc"])
            self.assertEqual(res["total_claimed_le_redeemed"], v["total_claimed_le_redeemed"])

    def test_suite_9_ltv_and_freeze_cliff(self) -> None:
        for v in self.vectors["ltv_and_freeze_cliff"]:
            st = v["market_state"]
            supplies = tuple(int(x) for x in st["supplies_wad"])
            reserve = int(st["reserve_wad"])
            agg = int(st["aggregate"])
            coll = int(v["collateral_tokens_wad"])
            floor_wad = kset_floor_wad(reserve, agg, st["n"], coll)
            self.assertEqual(str(floor_wad), v["kset_floor_wad"])
            self.assertEqual(str(to_usdc(floor_wad)), v["kset_floor_usdc"])
            self.assertEqual(str(mul_div(to_usdc(floor_wad), int(v["kset_alpha_bps"]), BPS)), v["kset_max_debt_usdc"])

            _, rel, net_wad = sell_quote(agg, reserve, weight(st["n"], v["single_leg_outcome"]), supplies[v["single_leg_outcome"]], coll, int(st["sell_fee_bps"]))
            self.assertEqual(str(rel), v["sell_quote_release_wad"])
            self.assertEqual(str(net_wad), v["sell_quote_net_wad"])
            gross_u = to_usdc(net_wad)
            pf = protocol_fee(gross_u, int(st["fee_bps"]))
            net_u = gross_u - pf
            self.assertEqual(str(net_u), v["sell_quote_net_usdc"])

            m_state = CurveMarket(
                supplies=supplies,
                reserve=reserve,
                aggregate=agg,
                genesis_leg_wad=1_000 * WAD,
                genesis_unharvested=3,
                balance_usdc=int(st["balance_usdc"]),
                fees_usdc=int(st["fees_usdc"]),
                volume_wad=0,
                fee_bps=int(st["fee_bps"]),
                sell_fee_bps=int(st["sell_fee_bps"]),
                status="active",
                snapshot=None,
                winning_mask=0,
                winning_supply=0,
            )
            self.assertEqual(single_leg_net_sell_value_usdc(m_state, v["single_leg_outcome"], coll), net_u)

            for pt in v["ramp_schedule"]:
                ltv = freeze_cliff_max_ltv_bps(
                    now_secs=int(pt["t"]),
                    initial_max_ltv_bps=int(v["ltv0_bps"]),
                    freeze_time=int(v["freeze_time"]),
                    freeze_buffer_secs=int(v["freeze_time"] - v["t_liq"]),
                    ramp_duration_secs=int(v["t_liq"] - v["t_start"]),
                )
                self.assertEqual(ltv, int(pt["max_ltv_bps"]))
                self.assertEqual(str(mul_div(net_u, ltv, BPS)), pt["max_debt_usdc"])

    def test_suite_10_perp_manipulation_floor(self) -> None:
        for v in self.vectors["perp_manipulation_floor"]:
            res = perp_manipulation_floor(
                reserve_wad=int(v["reserve_wad"]),
                pi0_bps=int(v["pi0_bps"]),
                pi1_bps=int(v["pi1_bps"]),
                fee_bps=int(v["fee_bps"]),
                sell_fee_bps=int(v["sell_fee_bps"]),
                twap_slots=int(v["twap_slots"]),
                perp_oi_usdc=int(v["perp_oi_usdc"]),
            )
            self.assertEqual(str(res["r1_wad"]), v["r1_wad"])
            self.assertEqual(str(res["delta_r_wad"]), v["delta_r_wad"])
            self.assertEqual(str(res["attacker_gross_buy_wad"]), v["attacker_gross_buy_wad"])
            self.assertEqual(str(res["attacker_round_trip_burn_wad"]), v["attacker_round_trip_burn_wad"])
            self.assertEqual(str(res["max_one_slot_twap_extract_wad"]), v["max_one_slot_twap_extract_wad"])
            self.assertEqual(res["one_slot_attack_unprofitable"], v["one_slot_attack_unprofitable"])

    def test_suite_11_cascade_band(self) -> None:
        for v in self.vectors["cascade_band"]:
            res = evaluate_cascade_band_exact(
                f_bps=int(v["f_bps"]),
                phi_bps=int(v["phi_bps"]),
                w=int(v["w"]),
                kr=int(v["kr"]),
                n=int(v["n"]),
                shock_r_bps=int(v["shock_r_bps"]),
                eff_shock_bps=int(v["eff_shock_bps"]),
                kash_outer_band_bps=int(v["kash_outer_band_bps"]),
            )
            self.assertEqual(res["c_tri_bps"], v["c_tri_bps"])
            self.assertEqual(res["secondary_tri_cost_bps"], v["secondary_tri_cost_bps"])
            self.assertEqual(res["cascade_breakeven_shock_bps_num"], v["cascade_breakeven_shock_bps_num"])
            self.assertEqual(res["cascade_breakeven_shock_bps_den"], v["cascade_breakeven_shock_bps_den"])
            self.assertEqual(res["inside_kash_outer_band"], v["inside_kash_outer_band"])
            self.assertEqual(res["below_tax_choke"], v["below_tax_choke"])
            self.assertEqual(res["positive_net_burn_pnl"], v["positive_net_burn_pnl"])
            self.assertEqual(res["all_band_conditions_hold"], v["all_band_conditions_hold"])


if __name__ == "__main__":
    unittest.main()
