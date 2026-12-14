# Changelog

## 0.3.0 (2026-12-14)

- Default Solana RPC (`DEFAULT_RPC_URL`, `HOLOSOL_RPC_URL`) is now `https://rpc.holosol.xyz`, overridable via explicit `rpc_url`, `SOLANA_RPC_URL`, or `HOLOSOL_API_KEY` (`https://holosol.xyz/s/<key>`).
- Added Holosol EVM RPC helper (`https://holosol.xyz/evm/<chain>`) and `AICHAT_API_BASE` (`https://aichat.fyi/v1`).
- Added lazy 1-call `POST https://holosol.xyz/api/trial-key` starter key bootstrap triggered only on runtime `HTTP 402` (never on install or import).
- Kept automatic fallback to public RPC (`https://api.mainnet-beta.solana.com` / `solana-rpc.publicnode.com`) when HTTP `402` persists after trial exhaustion or failure.

## 0.2.0 (2026-12-13)

- Added 459 zero-cheat Lean 4 proof metadata (`nanoda` / `con-ron`), 9 live `kash_*` sBPFv3 vaults, and live helpers for `staccgoldmine.fun`, `surebets.fun`, `holosol.xyz/pulse`, and Holosol combos.
