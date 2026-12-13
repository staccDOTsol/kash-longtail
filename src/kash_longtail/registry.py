"""Canonical Live Mainnet Bootstrapped Registry for the Kash Longtail Stack.

Covers the live unified monolith (62c8kgj1MYxCsXqVkxBuTcdKZaBu5rwvkrH1uRpLAiHm,
deployed at slot 478,821,313), all 12 verified bKSH-PUMP leg mints (#1153..#1180),
stacc's permanently locked boundary LP pools (96.63% to 100% fee share), and the
grandfathered 12Nqk2jy 0%-DAO-cut Orca 6-edge POL CLMM mesh with deterministic
pure-Python PDA derivations.
"""

from __future__ import annotations

import struct
from typing import Any, Dict, List, Optional, Tuple

from .txv1 import (
    KASH_PROTOCOL_DEFAULT_PROGRAM_ID,
    LIVE_MONOLITH_DEPLOY_SLOT,
    LIVE_MONOLITH_PROGRAM_DATA,
    LIVE_MONOLITH_PROTOCOL_CONFIG,
    TOKEN_2022_PROGRAM_ID,
    TOKEN_PROGRAM_ID,
    USDC_MINT,
    b58decode,
    b58encode,
    find_pda,
    pubkey_bytes,
)

ORCA_WHIRLPOOL_PROGRAM_ID = "whirLbMiicVdio4qvUfM5KAg6Ct8VwpYzGff3uctyCc"
BLENDER_BINARY_PROGRAM_ID = "9ThRixp46TwtAhjxn2apyojMogQr3vvXUCBCsNrhFSgC"
BLENDER_BINARY_GENESIS_MARKET = "HN3AyB868bhP88weq8r9E5aq615pdr2xwzWgMjRkjxmV"

LIVE_MODULAR_SBPFV3_PROGRAMS: Tuple[Dict[str, Any], ...] = (
    {
        "key": "wrap",
        "id": "0x01",
        "name": "kash_wrap",
        "program_id": "6LkXTywAym1ZEM229yGMN3zXAMtgyDf5cZHVVbFtyTNm",
        "executable": True,
        "solscan_url": "https://solscan.io/account/6LkXTywAym1ZEM229yGMN3zXAMtgyDf5cZHVVbFtyTNm",
    },
    {
        "key": "tranche",
        "id": "0x02",
        "name": "kash_tranche",
        "program_id": "DrWbq9vYZwRJXEr9XZ2K2V2qaZAxxQdTWrdgwhfZPAzL",
        "executable": True,
        "solscan_url": "https://solscan.io/account/DrWbq9vYZwRJXEr9XZ2K2V2qaZAxxQdTWrdgwhfZPAzL",
    },
    {
        "key": "lending",
        "id": "0x03",
        "name": "kash_lending",
        "program_id": "Hn4eSdQBRFm8WbGBR9Hjnhqe5wsSR3ciFqXccQa6WExV",
        "executable": True,
        "solscan_url": "https://solscan.io/account/Hn4eSdQBRFm8WbGBR9Hjnhqe5wsSR3ciFqXccQa6WExV",
    },
    {
        "key": "perp",
        "id": "0x04",
        "name": "kash_perp",
        "program_id": "GuF6t23vMVp2aNahBynLtWCs44Zkkfz6QdvxaJ3vGdmR",
        "executable": True,
        "solscan_url": "https://solscan.io/account/GuF6t23vMVp2aNahBynLtWCs44Zkkfz6QdvxaJ3vGdmR",
    },
    {
        "key": "longtail",
        "id": "0x06",
        "name": "kash_longtail",
        "program_id": "826BVFL3MTKJgc81BbLhdQYBYYgDRzTBXJCTnoBpUX4H",
        "executable": True,
        "solscan_url": "https://solscan.io/account/826BVFL3MTKJgc81BbLhdQYBYYgDRzTBXJCTnoBpUX4H",
    },
    {
        "key": "blender_venue",
        "id": "0x09",
        "name": "blender_venue",
        "program_id": "34xEGh8xQdeovFrvP4owSYFsSFWRXyPbfeRe23qHWsbT",
        "executable": True,
        "solscan_url": "https://solscan.io/account/34xEGh8xQdeovFrvP4owSYFsSFWRXyPbfeRe23qHWsbT",
    },
)

LIVE_KASH_SBPFV3_VAULTS: Tuple[Dict[str, Any], ...] = (
    {
        "id": "kash_wrap_yes_1153",
        "program": "kash_wrap",
        "program_id": "6LkXTywAym1ZEM229yGMN3zXAMtgyDf5cZHVVbFtyTNm",
        "kind": "WrapVault",
        "short_label": "Wrap YES",
        "pda": "5di4sxx846gh9ynEBLEcQ2wtypnpeYg8hdLJ6d2GppDK",
        "market_id": 1153,
        "mint": "7mcNoEXzZBa2V96Gy5anEjcWNfD2nqK8aywhjXNmDEoT",
        "live": True,
        "owner_verified": True,
        "slot": 481_102_618,
        "tx_sig": "aFn918nN58BPCZY8q3bd3JJYAiyVhjCzhK1Re867eZbBochtjyPnS3DKLt3CjMoAUMWWTwSyQguUF7hJpCACkjA",
    },
    {
        "id": "kash_wrap_no_1153",
        "program": "kash_wrap",
        "program_id": "6LkXTywAym1ZEM229yGMN3zXAMtgyDf5cZHVVbFtyTNm",
        "kind": "WrapVault",
        "short_label": "Wrap NO",
        "pda": "3bJrp1FMuWdCwhUBH1dTzVQZ1Z6kHF7Wm8CCRjcqfvjA",
        "market_id": 1153,
        "mint": "CHLrDDsTpJ5qiJbCARW8eh7vriUaxxy2bCEBjMpngg2W",
        "live": True,
        "owner_verified": True,
        "slot": 481_102_630,
        "tx_sig": "3WyP84CgiLxR3oeM5NFcPwaJom5e6i5tAvsPbuwBTzAeuJM7sh2AhrqzsYyVKXMQJAuGnkpWXpVRR3yMcGTc1CDK",
    },
    {
        "id": "kash_tranche_kset_1153",
        "program": "kash_tranche",
        "program_id": "DrWbq9vYZwRJXEr9XZ2K2V2qaZAxxQdTWrdgwhfZPAzL",
        "kind": "KsetVault",
        "short_label": "kSET Vault",
        "pda": "Dki1jVBDbReStqjhWLuW5q96vd3dQW5K4Asq9rqandU7",
        "market_id": 1153,
        "mint": "GqiLgfEXjhjvtJzHc5WRKUhS49bNLFae6M7qkXZVFkpp",
        "live": True,
        "owner_verified": True,
        "slot": 481_102_644,
        "tx_sig": "2BstYCsCQz3LSe511ZfoAavcYDLjZyGsopqHrDaBxC5eJD1169es21Bfo6Fk4HkFVACGKz9BmSnQF585YQyyTegj",
    },
    {
        "id": "kash_tranche_yes_1153",
        "program": "kash_tranche",
        "program_id": "DrWbq9vYZwRJXEr9XZ2K2V2qaZAxxQdTWrdgwhfZPAzL",
        "kind": "TrancheVault",
        "short_label": "sKSH/jKSH",
        "pda": "22b4LqczL2Y4FsJVQtnscYTUx9YDGF87tEMter5PoKFx",
        "market_id": 1153,
        "mint": "AFKgiCmcKADCsi4D3vmENzGgH2AwHp2av9MPv7dCKBWj",
        "live": True,
        "owner_verified": True,
        "slot": 481_102_655,
        "tx_sig": "MPJr1rBcPpWYzW72h2JEpS5nVw9FXgXNXaZzhzGo3uUQRDwDqqHcPGBjsqZ51aZRFaQXJCn7Nu6Gsse5x7Mk5v2",
    },
    {
        "id": "kash_lending_ksh_yes_1153",
        "program": "kash_lending",
        "program_id": "Hn4eSdQBRFm8WbGBR9Hjnhqe5wsSR3ciFqXccQa6WExV",
        "kind": "LendingPool",
        "short_label": "Lend 60%",
        "pda": "EgG2y9b5H1iBp3JSCdhftnzmuw9UFnYXeGMmnDWBjzvb",
        "market_id": 1153,
        "mint": "7mcNoEXzZBa2V96Gy5anEjcWNfD2nqK8aywhjXNmDEoT",
        "live": True,
        "owner_verified": True,
        "slot": 481_102_669,
        "tx_sig": "59DZ6xCStSdVFQN8SkqfwBchG2AhJyGJQT1jPhxkXn96awKr1EQZ7uU293ziQSZne6WX3ZVjZrtfAn9skTVVbPnf",
    },
    {
        "id": "kash_longtail_carry_1153",
        "program": "kash_longtail",
        "program_id": "826BVFL3MTKJgc81BbLhdQYBYYgDRzTBXJCTnoBpUX4H",
        "kind": "CarryVault",
        "short_label": "Carry Vault",
        "pda": "Kh63SzP3k37wpz6xCJ49gPLvsq2KL97zzdMwFiMCKp6",
        "market_id": 1153,
        "mint": None,
        "live": True,
        "owner_verified": True,
        "slot": 481_103_097,
        "tx_sig": "2PJQzfDtqqo4fPH7rsQkeZ6Pt7bUEdCvgv2xs8YhPxZSetYgcRXoNSEjbBhDDUBQxPjVaM2QmRMsLitV52iMDD2d",
    },
    {
        "id": "kash_longtail_ins_1153",
        "program": "kash_longtail",
        "program_id": "826BVFL3MTKJgc81BbLhdQYBYYgDRzTBXJCTnoBpUX4H",
        "kind": "DisputeInsurancePool",
        "short_label": "Dispute Ins",
        "pda": "8pBifND4QsBmcdejJcZbCcsyAjX5Vqb7LsmXv9xj31oJ",
        "market_id": 1153,
        "mint": None,
        "live": True,
        "owner_verified": True,
        "slot": 481_103_111,
        "tx_sig": "34D9hgg1imUtqdUMjG9uYn7fEeefgP1PZw4vE6i5ou6g73ArW8MTXTpYKXpZyiHWuMpGG7F8urTQzQ4U1CvgHF28",
    },
    {
        "id": "kash_longtail_cancel_opt_1153",
        "program": "kash_longtail",
        "program_id": "826BVFL3MTKJgc81BbLhdQYBYYgDRzTBXJCTnoBpUX4H",
        "kind": "CancelOptVault",
        "short_label": "Cancel Opt",
        "pda": "5RtsjvEnXoot3gsnx9RpKZJG5JpUP6SzU1JZDYVg6goY",
        "market_id": 1153,
        "mint": "2v24PYES7CVwDpaoinWAGkfxZYicWcSX2BpKWEKS47M4",
        "live": True,
        "owner_verified": True,
        "slot": 481_103_124,
        "tx_sig": "5xbCHcKVbPCXDJRYKd85cuAhRqh77h9G877f7832ZscAGm2AbiqWTCch3hP6r5erfCpqaSjXrXDUss3CX8z2YvFV",
    },
    {
        "id": "kash_longtail_basket_1153",
        "program": "kash_longtail",
        "program_id": "826BVFL3MTKJgc81BbLhdQYBYYgDRzTBXJCTnoBpUX4H",
        "kind": "BasketVault",
        "short_label": "Basket Vault",
        "pda": "71yV5SLwn9bAcnH143Mmy4CJF3zY5qBSHVn5xTbokU4w",
        "market_id": 1153,
        "mint": "4GVqDG4LFGarHYxBZdU8XLR3az2BzvSd1YZ8x91Sgxep",
        "live": True,
        "owner_verified": True,
        "slot": 481_103_138,
        "tx_sig": "5ZMjETUK3nwKE7xUjk49fq51W74UanvUjpr1iFxmvSNHQxbtdPVJ97i5gZbceD7WuVDk4W9F7rEV7cFPzRpoWt7y",
    },
)

LIVE_MAINNET_TOKEN_MINTS: Dict[str, str] = {
    "usdc": USDC_MINT,
    "usdt": "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB",
    "wsol": "So11111111111111111111111111111111111111112",
    "jar": "Vc4ymSnz1zT9aW66ByAZiLv9F7CQs1SKpDfDz4tatpm",
    "pol_coin": "HQUDtkKdeQmdkhrLuygvMwu8fHfSqtmQKg5jX9EyAsoG",
    "toro_ksh_1153_yes": "8ahJ2D1VBGACB5y6JTenzDitQqMdGfUfUvZ7m4CV2Cnt",
    "toro_ksh_1153_no": "DrtTqumNBypB8fDWtUdwo75CFWNWYpDz5zD4e4WWH4on",
    "kset_1153": "4PPAngzp71WU2VF2XuXrGp4dZct5Ca7h9oJh6toFVmUi",
    "s_ksh_1153_yes": "H7A5et9ZJRhumt9a9vuL4DKpeugdpQBbzJ3GWxnihzWJ",
    "j_ksh_1153_yes": "8mw45rSUicPxKcpnqtyU3vJwdKAFkzw46qrcDYptMgb1",
    "b_ksh_pump": "84ox7hwf6UuVgLCzJY1rN2zDBhLP56xmSfrw4qiETRJf",
}

LIVE_BASKET_PUMP_LEGS: Tuple[Dict[str, Any], ...] = (
    {"leg_idx": 0, "market_id": 1153, "ksh_mint": "BsoE6EC8gqcgyLKvQiqczF43K5E6k4TCRLp2UTFjKjMc"},
    {"leg_idx": 1, "market_id": 1161, "ksh_mint": "DczNz1TQbirGEAtvmdFveGM3uTxWRzFGjy2GKQAGWBXp"},
    {"leg_idx": 2, "market_id": 1162, "ksh_mint": "3tHD1LA1W3Zkf7mea1qmddq6AhacbLDTntnQ8ujCDhcw"},
    {"leg_idx": 3, "market_id": 1163, "ksh_mint": "6pD55HNzfdqayjLpvXJUoybHG2t1FZKBbne6Q4Sqc6q"},
    {"leg_idx": 4, "market_id": 1164, "ksh_mint": "uirXRwE9nUPRY6MjqdPxN3T562uRLmZYnz2DLbJAqfP"},
    {"leg_idx": 5, "market_id": 1177, "ksh_mint": "BCXZCB4kE3BRZJTJ6jDPQLSMyUx8Cugo9Vjod5EFZxQ8"},
    {"leg_idx": 6, "market_id": 1178, "ksh_mint": "EkNwzFwuGkvL4yZ4nV7VA7qELJ5wb1nMKdeuhJiD2TbB"},
    {"leg_idx": 7, "market_id": 1165, "ksh_mint": "8mkr2ryHPDNGoAVg5exC8AczTh1JXnMBC8kzFcRu2hhJ"},
    {"leg_idx": 8, "market_id": 1166, "ksh_mint": "FetNULmQheUXGzAgAvtywiynyAh5hSgwWioAs3mR8AgE"},
    {"leg_idx": 9, "market_id": 1167, "ksh_mint": "E8ffMtTjedWpAbVseGTqRe92E2GQ21waAS5E1Msbi5jr"},
    {"leg_idx": 10, "market_id": 1168, "ksh_mint": "EyNKaBjgvehLEe1Ts47yrJusmLWUzKsLnzeaL3psAPfc"},
    {"leg_idx": 11, "market_id": 1180, "ksh_mint": "7zu9g6G19Qevza8swUQU94WegS5i2rgJ9yRCUuyksqFQ"},
)

LOCKED_BOUNDARY_LP_POOLS: Tuple[Dict[str, Any], ...] = (
    {
        "id": "meteora-usdc-sol",
        "label": "Meteora DAMM v1 USDC/SOL (100% locked)",
        "venue": "meteora-damm-v1",
        "pool": "8Pnv6wtWLc2ChUQpCvUUqHpJTJCbAdaufDfwzdA7bXNj",
        "lock_escrow": None,
        "program_id": "Eo7WjKq67rjJQSZxS6z3YkapzY3eMj6Xy8X5EQVn5UaB",
        "lock_program_id": None,
        "token_a": LIVE_MAINNET_TOKEN_MINTS["usdc"],
        "token_a_symbol": "USDC",
        "token_b": LIVE_MAINNET_TOKEN_MINTS["wsol"],
        "token_b_symbol": "WSOL",
        "stacc_fee_share_bps": 10_000,
        "pool_fee_bps": 25,
        "tvl_usd": 5_646,
    },
    {
        "id": "meteora-usdt-sol",
        "label": "Meteora DAMM v1 USDT/SOL (99.86% locked)",
        "venue": "meteora-damm-v1",
        "pool": "GMHYkP8imvLHb4BmH68rpoj8stbpJ7JXPEUaBeaAUUHJ",
        "lock_escrow": None,
        "program_id": "Eo7WjKq67rjJQSZxS6z3YkapzY3eMj6Xy8X5EQVn5UaB",
        "lock_program_id": None,
        "token_a": LIVE_MAINNET_TOKEN_MINTS["usdt"],
        "token_a_symbol": "USDT",
        "token_b": LIVE_MAINNET_TOKEN_MINTS["wsol"],
        "token_b_symbol": "WSOL",
        "stacc_fee_share_bps": 9_986,
        "pool_fee_bps": 25,
        "tvl_usd": 5_058,
    },
    {
        "id": "raydium-wsol-jar",
        "label": "Raydium LockCPMM WSOL/JAR (96.63% locked)",
        "venue": "raydium-lock-cpmm",
        "pool": "HMbiYcA9hrY72iMMejbfmPoqPNRb9jEFUMT8pJFeWBTM",
        "lock_escrow": "AMeTbFELBnkGtijZ4wKhcLcqMEBfDSFAFmDhM4KcVD1Q",
        "program_id": "CPMMoo8L3F4NbTegBCKVNunggL7H1ZpdTHKxQB5qKP1C",
        "lock_program_id": "LockrWmn6K5twhz3y9w1dQERbmgSaRkfnTeTKbpofwE",
        "token_a": LIVE_MAINNET_TOKEN_MINTS["wsol"],
        "token_a_symbol": "WSOL",
        "token_b": LIVE_MAINNET_TOKEN_MINTS["jar"],
        "token_b_symbol": "JAR",
        "stacc_fee_share_bps": 9_663,
        "pool_fee_bps": 25,
        "tvl_usd": 6_903,
    },
)

ORCA_POL_MESH_CONFIG: Dict[str, Any] = {
    "program_id": ORCA_WHIRLPOOL_PROGRAM_ID,
    "fee_authority": "12Nqk2jyA3XNe3rPxAaLFixytmohnMrBfCsdwrCfWNm2",
    "whirlpools_config": "2JFwRaPCGHEaMKBqHWzAx4bZS8ZRQ9GohUzG3fKYB52Z",
    "config_extension": "8X9bjQd7Dbu9Mhj7hVyrEF14GfT7fvBsoUoRnfdSUYiT",
    "default_tick_spacing": 256,
    "default_fee_rate_hundredths_bps": 10_000,
    "default_protocol_fee_rate": 2_500,
    "fee_tiers": {
        1: {"pda": "5Kbd7csPMaFKVWUfrUtiuhsaKNxdGnTJq7ePTxmY4CEm", "default_fee_rate": 0},
        8: {"pda": "GTtbiQsmFC69EwnUEvspvnuxChzR6cSYssBnqAxJSM8S", "default_fee_rate": 500},
        16: {"pda": "3cvVNczeMz932e2uFQmgjZYJHP4iP2wXkq4bK25e2A7z", "default_fee_rate": 1_250},
        64: {"pda": "4pLLB1mYt8VXw2PmuboGyy3mwtqgLeK3WtJGQf27M4LR", "default_fee_rate": 5_000},
        128: {"pda": "663tQvgwXcX2KdqQRLwGBEwCcnJqugUiqbAusHqFXKW2", "default_fee_rate": 0},
        256: {"pda": "8iMBLCYLRNuLTaznFwPrJDFZvr3haKy1qLWeEGyaESL4", "default_fee_rate": 10_000},
    },
}

ORCA_POL_MESH_EDGES: Tuple[Dict[str, Any], ...] = (
    {
        "key": "wsol",
        "quote_symbol": "WSOL",
        "quote_mint": LIVE_MAINNET_TOKEN_MINTS["wsol"],
        "quote_decimals": 9,
        "quote_token_program": TOKEN_PROGRAM_ID,
        "quote_transfer_fee_bps": 0,
        "pol_mint": LIVE_MAINNET_TOKEN_MINTS["pol_coin"],
        "pol_transfer_fee_bps": 20,
        "whirlpool_ts256": "7freVYQieYQrnQMHDm5SqRPej7NGqmVwaKKdMdZZ1241",
        "whirlpool_ts64": "9fJe5JniEECXEfh4kFxzMf6oH7WHxwdQ8VVJRzwt6wSR",
        "linked_locked_pool_id": "meteora-usdc-sol",
    },
    {
        "key": "usdc",
        "quote_symbol": "USDC",
        "quote_mint": LIVE_MAINNET_TOKEN_MINTS["usdc"],
        "quote_decimals": 6,
        "quote_token_program": TOKEN_PROGRAM_ID,
        "quote_transfer_fee_bps": 0,
        "pol_mint": LIVE_MAINNET_TOKEN_MINTS["pol_coin"],
        "pol_transfer_fee_bps": 20,
        "whirlpool_ts256": "Be13HCKWjiLz3VYuQxaPGQz4ENeBFajWRuSDttBtzWh5",
        "whirlpool_ts64": "3E8mxwD41dCUTNoUERVUVRo6X6js8WQmHJNny73Xmh5X",
        "linked_locked_pool_id": "meteora-usdc-sol",
    },
    {
        "key": "usdt",
        "quote_symbol": "USDT",
        "quote_mint": LIVE_MAINNET_TOKEN_MINTS["usdt"],
        "quote_decimals": 6,
        "quote_token_program": TOKEN_PROGRAM_ID,
        "quote_transfer_fee_bps": 0,
        "pol_mint": LIVE_MAINNET_TOKEN_MINTS["pol_coin"],
        "pol_transfer_fee_bps": 20,
        "whirlpool_ts256": "5zbquAfKFYgFaPwms69ubxRHdFECfvaYpCxeeNLtdm41",
        "whirlpool_ts64": "CxaTb6FjxYUdiPv4gsRNtvWrB93fmdsaVb6gykKCMcbc",
        "linked_locked_pool_id": "meteora-usdt-sol",
    },
    {
        "key": "jar",
        "quote_symbol": "JAR",
        "quote_mint": LIVE_MAINNET_TOKEN_MINTS["jar"],
        "quote_decimals": 6,
        "quote_token_program": TOKEN_2022_PROGRAM_ID,
        "quote_transfer_fee_bps": 660,
        "pol_mint": LIVE_MAINNET_TOKEN_MINTS["pol_coin"],
        "pol_transfer_fee_bps": 20,
        "whirlpool_ts256": "BNezqt3ovFMhGTez7wL17f45U4TVgvEyQ3Ji3GpQY2Hk",
        "whirlpool_ts64": "9jHTnbtZQxJ4dfFUjGkUKGuPRHmjaK8yLX2xnHaKoLSK",
        "linked_locked_pool_id": "raydium-wsol-jar",
    },
    {
        "key": "toro-ksh",
        "quote_symbol": "toro-kSH",
        "quote_mint": LIVE_MAINNET_TOKEN_MINTS["toro_ksh_1153_yes"],
        "quote_decimals": 6,
        "quote_token_program": TOKEN_2022_PROGRAM_ID,
        "quote_transfer_fee_bps": 20,
        "pol_mint": LIVE_MAINNET_TOKEN_MINTS["pol_coin"],
        "pol_transfer_fee_bps": 20,
        "whirlpool_ts256": "39baqrJm3nTpoDbSQeP3P9bTPEgViyRy6TMPnatGCh23",
        "whirlpool_ts64": "HAdBj1GoVMpzPNYJPX5Xbi1SMJDQ91Y3cX6pSnnvdz8W",
        "linked_locked_pool_id": None,
    },
    {
        "key": "bksh-pump",
        "quote_symbol": "bKSH-PUMP",
        "quote_mint": LIVE_MAINNET_TOKEN_MINTS["b_ksh_pump"],
        "quote_decimals": 6,
        "quote_token_program": TOKEN_2022_PROGRAM_ID,
        "quote_transfer_fee_bps": 0,
        "pol_mint": LIVE_MAINNET_TOKEN_MINTS["pol_coin"],
        "pol_transfer_fee_bps": 20,
        "whirlpool_ts256": "7kdE6fSi31WqA1CFC7oV3PXxemu348L6Jcp9yzqStEaC",
        "whirlpool_ts64": "HoHsHdHkxakTAGV5P1Fpy7G5BRPYLFyZAZ8i9R4vWdFZ",
        "linked_locked_pool_id": None,
    },
)

LIVE_MAINNET_BOOTSTRAP_REGISTRY: Dict[str, Any] = {
    "monolith": {
        "program_id": KASH_PROTOCOL_DEFAULT_PROGRAM_ID,
        "program_data": LIVE_MONOLITH_PROGRAM_DATA,
        "protocol_config": LIVE_MONOLITH_PROTOCOL_CONFIG,
        "deploy_slot": LIVE_MONOLITH_DEPLOY_SLOT,
        "verified_capabilities_mask": 0x043F,
        "verified_capabilities_flags": 0x07,
        "live_modules_count": 6,
    },
    "stack1_market_1153": {
        "market_id": 1153,
        "wrap_yes_20bp": {
            "vault": "7pPgetpi3mLJGYAyGZ9Fy98vNk7AGUHKXbFGjFZNgPP",
            "mint": LIVE_MAINNET_TOKEN_MINTS["toro_ksh_1153_yes"],
            "outcome": 0,
            "fee_bps": 20,
        },
        "wrap_no_20bp": {
            "vault": "3AsBXawzMCUPKqkwoojyvFgskAyy365uEWmKAqU9NTm3",
            "mint": LIVE_MAINNET_TOKEN_MINTS["toro_ksh_1153_no"],
            "outcome": 1,
            "fee_bps": 20,
        },
        "kset": {
            "vault": "3vNRNSoyaea8ELeEbWc3EgAt2isJChdPA6WYdiCHWL5Z",
            "mint": LIVE_MAINNET_TOKEN_MINTS["kset_1153"],
        },
        "tranche_yes": {
            "vault": "3WpvbrTSuFRzqTWwTZQWc94uuZWhESH1HErDx7DyDPFy",
            "senior_mint": LIVE_MAINNET_TOKEN_MINTS["s_ksh_1153_yes"],
            "junior_mint": LIVE_MAINNET_TOKEN_MINTS["j_ksh_1153_yes"],
            "outcome": 0,
            "senior_cap_usdc": 1.0,
        },
        "lending_kset_90": {
            "pool": "2Z6byhaxhhSKqt515ZuhRNamQgSAobeM2YpP5jKVmwxn",
            "usdc_vault": "6CY2Z1z9FyojGRBojtd5o23RyaBR1rucDXBtnC69T4HM",
            "collateral_mint": LIVE_MAINNET_TOKEN_MINTS["kset_1153"],
            "max_ltv_bps": 9_000,
        },
        "lending_toro_ksh_yes_60": {
            "pool": "BJWcvPKQ5WFDT7rY9wJ3uGDyVPF4aPMdbfWR3JvQuf99",
            "usdc_vault": "2Z5LqBui8Eywg416btCpzaNXipS4jPazMPKk4u1CXDVQ",
            "collateral_mint": LIVE_MAINNET_TOKEN_MINTS["toro_ksh_1153_yes"],
            "max_ltv_bps": 6_000,
        },
        "perp_yes": {
            "market": "FaA5RRWVvxaHxCvZZ2Tn86LGraENe8s9XetJcnC8hwV5",
            "usdc_vault": "2mLqWEcFfSXyNfzPg2RhRFWUBEKWFySpKoL8xb1ryX3a",
            "outcome": 0,
            "hard_min_reserve_usdc": 10_000,
        },
    },
    "stack2_basket_pump": {
        "basket_id": 1,
        "vault": "M7TsrZLAQjY94JqAArqBsD8DvHXC7PCBKZZ1fk5HxTa",
        "mint": LIVE_MAINNET_TOKEN_MINTS["b_ksh_pump"],
        "usdc_vault": "FAU2QTqjRjNek86Bm243HTPmQSru5RNvjZyei9j1B92N",
        "legs": list(LIVE_BASKET_PUMP_LEGS),
    },
    "stack3_pol_coin": {
        "coin_id": 1,
        "mint": LIVE_MAINNET_TOKEN_MINTS["pol_coin"],
        "vault": "9wU9NJgsfBBoRHe1UbteLNd68fmjQWoVrc3hsHaz7Kpj",
        "decimals": 6,
        "transfer_fee_bps": 20,
        "max_fee_atoms": 10_000_000_000,
        "initial_supply_atoms": 1_000_000_000_000_000,
        "renounced": True,
    },
    "locked_boundary_pools": list(LOCKED_BOUNDARY_LP_POOLS),
    "orca_pol_mesh": {
        "config": ORCA_POL_MESH_CONFIG,
        "edges": list(ORCA_POL_MESH_EDGES),
    },
    "modular_programs": list(LIVE_MODULAR_SBPFV3_PROGRAMS),
    "modular_vaults": list(LIVE_KASH_SBPFV3_VAULTS),
    "blender_binary": {
        "program_id": BLENDER_BINARY_PROGRAM_ID,
        "genesis_market": BLENDER_BINARY_GENESIS_MARKET,
    },
    "lean_proofs": {
        "count": 459,
        "sorry": 0,
        "verifiers": ["nanoda", "con-ron"],
    },
}


def sort_orca_token_mints(mint_x: str, mint_y: str) -> Dict[str, Any]:
    """Canonically order two token mints for Orca Whirlpools (token_mint_a <= token_mint_b by raw 32-byte key)."""
    raw_x = pubkey_bytes(mint_x)
    raw_y = pubkey_bytes(mint_y)
    b58_x = b58encode(raw_x)
    b58_y = b58encode(raw_y)
    if raw_x <= raw_y:
        return {"token_mint_a": b58_x, "token_mint_b": b58_y, "swapped": False}
    return {"token_mint_a": b58_y, "token_mint_b": b58_x, "swapped": True}


def derive_orca_whirlpool_pda(
    mint_x: str,
    mint_y: str,
    *,
    whirlpools_config: Optional[str] = None,
    tick_spacing: Optional[int] = None,
    program_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Derive deterministic Orca Whirlpool PDA:
    ["whirlpool", whirlpools_config, token_mint_a, token_mint_b, tick_spacing_le_u16].
    """
    cfg = whirlpools_config or str(ORCA_POL_MESH_CONFIG["whirlpools_config"])
    prog = program_id or str(ORCA_POL_MESH_CONFIG["program_id"])
    ts = int(ORCA_POL_MESH_CONFIG["default_tick_spacing"] if tick_spacing is None else tick_spacing)
    ordered = sort_orca_token_mints(mint_x, mint_y)
    whirlpool, bump = find_pda(
        [
            b"whirlpool",
            b58decode(cfg),
            b58decode(ordered["token_mint_a"]),
            b58decode(ordered["token_mint_b"]),
            struct.pack("<H", ts & 0xFFFF),
        ],
        prog,
    )
    return {
        "whirlpool": whirlpool,
        "bump": bump,
        "token_mint_a": ordered["token_mint_a"],
        "token_mint_b": ordered["token_mint_b"],
        "swapped": ordered["swapped"],
    }


def derive_orca_fee_tier_pda(
    tick_spacing: int,
    whirlpools_config: Optional[str] = None,
    program_id: Optional[str] = None,
) -> Tuple[str, int]:
    """Derive deterministic Orca FeeTier PDA: ["fee_tier", whirlpools_config, tick_spacing_le_u16]."""
    cfg = whirlpools_config or str(ORCA_POL_MESH_CONFIG["whirlpools_config"])
    prog = program_id or str(ORCA_POL_MESH_CONFIG["program_id"])
    return find_pda([b"fee_tier", b58decode(cfg), struct.pack("<H", tick_spacing & 0xFFFF)], prog)


def derive_orca_config_extension_pda(
    whirlpools_config: Optional[str] = None,
    program_id: Optional[str] = None,
) -> Tuple[str, int]:
    """Derive deterministic Orca WhirlpoolsConfigExtension PDA: ["config_extension", whirlpools_config]."""
    cfg = whirlpools_config or str(ORCA_POL_MESH_CONFIG["whirlpools_config"])
    prog = program_id or str(ORCA_POL_MESH_CONFIG["program_id"])
    return find_pda([b"config_extension", b58decode(cfg)], prog)


def derive_orca_pol_mesh_pools(
    whirlpools_config: Optional[str] = None,
    tick_spacing: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """Derive all 6 Orca POL CLMM Whirlpool PDAs for a given config and tick_spacing."""
    cfg = whirlpools_config or str(ORCA_POL_MESH_CONFIG["whirlpools_config"])
    ts = int(ORCA_POL_MESH_CONFIG["default_tick_spacing"] if tick_spacing is None else tick_spacing)
    out: List[Dict[str, Any]] = []
    for edge in ORCA_POL_MESH_EDGES:
        derived = derive_orca_whirlpool_pda(
            edge["quote_mint"],
            edge["pol_mint"],
            whirlpools_config=cfg,
            tick_spacing=ts,
        )
        pol_side = "A" if derived["token_mint_a"] == edge["pol_mint"] else "B"
        out.append(
            {
                "key": edge["key"],
                "quote_symbol": edge["quote_symbol"],
                "whirlpool": derived["whirlpool"],
                "bump": derived["bump"],
                "token_mint_a": derived["token_mint_a"],
                "token_mint_b": derived["token_mint_b"],
                "pol_side": pol_side,
            }
        )
    return out
