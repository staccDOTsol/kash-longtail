# Changelog

## 0.1.5 (2026-12-14)

- Backwards-compatible `0.1.x` release over `0.1.4`: default Solana RPC (`DEFAULT_RPC_URL`, `HOLOSOL_RPC_URL`) is now `https://rpc.holosol.xyz`, overridable via explicit `rpc_url`, `SOLANA_RPC_URL`, or `HOLOSOL_API_KEY` (`https://holosol.xyz/s/<key>`).
- Added Holosol EVM RPC helper (`https://holosol.xyz/evm/<chain>`) and `AICHAT_API_BASE` (`https://aichat.fyi/v1`).
- Added lazy 1-call `POST https://holosol.xyz/api/trial-key` starter key bootstrap triggered only on runtime `HTTP 402` (never on install or import), with direct cached trial-key routing on Calls 2..50.
- Added process-level sticky public-RPC fallback latch (`15m` TTL): if trial claim fails or returns `HTTP 402` exhausted, subsequent calls route directly to `https://api.mainnet-beta.solana.com` / `solana-rpc.publicnode.com` with `0` extra `402` round trips to `https://rpc.holosol.xyz`.
- Added 459 zero-cheat Lean 4 proof metadata (`nanoda` / `con-ron`), 9 live `kash_*` sBPFv3 vaults, and live helpers for `staccgoldmine.fun`, `surebets.fun`, `holosol.xyz/pulse`, and Holosol combos.
