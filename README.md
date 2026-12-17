<a href="https://fullstacc.fun"><img src="https://fullstacc.fun/hero.svg" alt="FullStacc Radio — Night Shift 24/7. Listen live." width="100%"></a>

▶ **[Listen live — FullStacc Radio 24/7](https://fullstacc.fun)** · [Embed the player](https://fullstacc.fun/embed) · [Stream URL](https://fullstacc.fun/stream)

---

# kash-longtail (v0.1.5)

Zero-dependency (`dependencies = []`), 0-wei bit-exact Python library and read-only CLI (`kash-longtail-py`) for the Kash Pythagorean L2 AMM (`Jr8Bd8efPfNYHW65vZrVzeLbYkzy1oo3QB3i8cYdDcy`), **459 zero-cheat Lean 4 proofs** independently verified via `nanoda` and `con-ron`, **9 live `kash_*` sBPFv3 vaults** across **6 executable modular sBPFv3 programs**, `https://rpc.holosol.xyz` default Solana RPC (`HOLOSOL_API_KEY` `/s/<key>` + automatic 1-call `POST https://holosol.xyz/api/trial-key` starter key + graceful fallback), live helpers for `staccgoldmine.fun`, `surebets.fun`, Holosol x402 Combos, and Holosol Pulse, pure-stdlib SSE/WSS streaming, and SIMD-0385 `0x81` `TransactionV1` 4KB unsigned packing.

## Live Headliner Endpoints

- **Stacc Goldmine (Kash terminal & modular vault board)**: [https://staccgoldmine.fun](https://staccgoldmine.fun)
- **SureBets (verifiable positive-EV surebets & `blender_binary` pm-AMM)**: [https://surebets.fun](https://surebets.fun)
- **Holosol x402 Combos**: [https://holosol.xyz/combos](https://holosol.xyz/combos) (JSON API: [https://holosol.xyz/api/x402/combos](https://holosol.xyz/api/x402/combos) and [https://holosol-combos.jarettrsdunn.workers.dev/api/x402/combos](https://holosol-combos.jarettrsdunn.workers.dev/api/x402/combos))
- **Holosol Live Ecosystem Pulse**: [https://holosol.xyz/pulse](https://holosol.xyz/pulse)
- **Default Solana SuperRPC (`DEFAULT_RPC_URL`)**: [https://rpc.holosol.xyz](https://rpc.holosol.xyz) (supports `HOLOSOL_API_KEY` via `https://holosol.xyz/s/<key>`, automatic 1-call `POST https://holosol.xyz/api/trial-key` 50-call starter key on `402`, and graceful fallback to `https://api.mainnet-beta.solana.com`; EVM chains at `https://holosol.xyz/evm/<chain>`, AI inference at `https://aichat.fyi/v1`)

## What Is New in v0.2.0

- **459 Zero-Cheat Lean 4 Proofs (`nanoda` / `con-ron`)**: `LEAN_THEOREM_COUNT = 459`, `LEAN_PROOF_VERIFIERS = ("nanoda", "con-ron")`, zero `sorry`, standard axioms only.
- **6 Live Modular sBPFv3 Programs (`LIVE_MODULAR_SBPFV3_PROGRAMS`)**:
  - `kash_wrap` (`0x01`): `6LkXTywAym1ZEM229yGMN3zXAMtgyDf5cZHVVbFtyTNm`
  - `kash_tranche` (`0x02`): `DrWbq9vYZwRJXEr9XZ2K2V2qaZAxxQdTWrdgwhfZPAzL`
  - `kash_lending` (`0x03`): `Hn4eSdQBRFm8WbGBR9Hjnhqe5wsSR3ciFqXccQa6WExV`
  - `kash_perp` (`0x04`): `GuF6t23vMVp2aNahBynLtWCs44Zkkfz6QdvxaJ3vGdmR`
  - `kash_longtail` (`0x06`): `826BVFL3MTKJgc81BbLhdQYBYYgDRzTBXJCTnoBpUX4H`
  - `blender_venue` (`0x09`): `34xEGh8xQdeovFrvP4owSYFsSFWRXyPbfeRe23qHWsbT`
  - Plus live `blender_binary` pm-AMM (`9ThRixp46TwtAhjxn2apyojMogQr3vvXUCBCsNrhFSgC`, genesis `BinaryMarket` `HN3AyB868bhP88weq8r9E5aq615pdr2xwzWgMjRkjxmV`).
- **9 Live Bootstrapped `kash_*` sBPFv3 Vaults (`LIVE_KASH_SBPFV3_VAULTS`, Kash `mid=1153`, slots `481,102,618` to `481,103,138`)**:
  1. `kash_wrap_yes_1153` (`WrapVault`): `5di4sxx846gh9ynEBLEcQ2wtypnpeYg8hdLJ6d2GppDK`
  2. `kash_wrap_no_1153` (`WrapVault`): `3bJrp1FMuWdCwhUBH1dTzVQZ1Z6kHF7Wm8CCRjcqfvjA`
  3. `kash_tranche_kset_1153` (`KsetVault`): `Dki1jVBDbReStqjhWLuW5q96vd3dQW5K4Asq9rqandU7`
  4. `kash_tranche_yes_1153` (`TrancheVault`): `22b4LqczL2Y4FsJVQtnscYTUx9YDGF87tEMter5PoKFx`
  5. `kash_lending_ksh_yes_1153` (`LendingPool`): `EgG2y9b5H1iBp3JSCdhftnzmuw9UFnYXeGMmnDWBjzvb`
  6. `kash_longtail_carry_1153` (`CarryVault`): `Kh63SzP3k37wpz6xCJ49gPLvsq2KL97zzdMwFiMCKp6`
  7. `kash_longtail_ins_1153` (`DisputeInsurancePool`): `8pBifND4QsBmcdejJcZbCcsyAjX5Vqb7LsmXv9xj31oJ`
  8. `kash_longtail_cancel_opt_1153` (`CancelOptVault`): `5RtsjvEnXoot3gsnx9RpKZJG5JpUP6SzU1JZDYVg6goY`
  9. `kash_longtail_basket_1153` (`BasketVault`): `71yV5SLwn9bAcnH143Mmy4CJF3zY5qBSHVn5xTbokU4w`
- **Default RPC Upgrade (`https://rpc.holosol.xyz`)**: `DEFAULT_RPC_URL` now points to `https://rpc.holosol.xyz` with `SOLANA_RPC_URL` override, `HOLOSOL_API_KEY` (`/s/<key>`) session routing, automatic 1-call `POST https://holosol.xyz/api/trial-key` starter key bootstrap on HTTP `402`, and graceful fallback to `https://api.mainnet-beta.solana.com`.
- **Zero-Dependency Live Helpers (`kash_longtail.live`)**: `fetch_goldmine_games`, `fetch_goldmine_hot`, `fetch_goldmine_beacon`, `fetch_goldmine_mesh`, `fetch_surebets_games`, `fetch_surebets_live`, `fetch_surebets_activity`, `fetch_holosol_combos`, `fetch_holosol_pulse`, `fetch_holosol_pulse_loop`, and `get_live_endpoints`.

## Install

```bash
pip install kash-longtail
```

## Quick Start (Python & CLI)

```python
from kash_longtail import (
    DEFAULT_RPC_URL,
    LEAN_THEOREM_COUNT,
    LEAN_PROOF_VERIFIERS,
    LIVE_KASH_SBPFV3_VAULTS,
    fetch_goldmine_games,
    fetch_surebets_live,
    fetch_holosol_combos,
    fetch_holosol_pulse,
)

assert DEFAULT_RPC_URL == "https://rpc.holosol.xyz"
assert LEAN_THEOREM_COUNT == 459
assert LEAN_PROOF_VERIFIERS == ("nanoda", "con-ron")
assert len(LIVE_KASH_SBPFV3_VAULTS) == 9
```

```bash
kash-longtail-py --help
kash-longtail-py vaults --json
kash-longtail-py goldmine --feed games --json
kash-longtail-py surebets --feed live --json
kash-longtail-py combos --json
kash-longtail-py pulse --json
kash-longtail-py registry --verify-pdas --json
kash-longtail-py arb-mesh --tick-spacing 256 --vol-bps 120 --json
kash-longtail-py pack-v1 --preset basket-12 --tx-version v1
kash-longtail-py caps --json
kash-longtail-py scan --limit 5
kash-longtail-py quote 1153 buy 1 5
```

## Safety

Strictly read-only and unsigned. Never accesses private keys, never signs transactions, and never broadcasts to Solana mainnet.

## License

MIT
