# Test Log — Long Tail Due-Diligence Agent

All runs below were done on **11 Dec 2026** (around 12:00 WIB / 05:00 UTC),
in public mode (no API key), from `~/workspace/long-tail-due-diligence-agent/`.
Every number is copied from the real API responses — nothing was invented.
Full memos are in `examples/`.

## Environment

- `python3 --version` → Python 3.12.3
- `python3 -m py_compile agent.py` → OK, no errors
- Dependencies: none (stdlib only). `requirements.txt` says so.

## Run 1 — SOL (ticker), 11 Dec 2026 ~12:00 WIB

Command: `python3 agent.py --token SOL --output memo.md`
Runtime: ~6 seconds. Exit: 0. Memo: `memo.md` (also `examples/memo-sol.md`).

| Figure | Value (real, from API) |
|---|---|
| Price | $57.97, -4.82% in 24h |
| Market cap | $34.44B |
| 7-day change | -14.98% (chart: $66.77 → $57.93 over 7 days) |
| 24h volume / market cap | 7.1% — [OK] active trading |
| DEX liquidity (sum of top 3 pools) | $4.46B — [OK] |
| Holder concentration | UNKNOWN — needs Analyst key |
| Supply cross-check | UNKNOWN — `getTokenSupply` returns 0 for the native SOL mint, so the check does not apply (handled, not flagged as a mismatch) |
| Verdict | **LOW data risk — no red flags** |

## Run 2 — JUP (ticker), 11 Dec 2026 ~12:00 WIB

Command: `python3 agent.py --token JUP --output examples/memo-jup.md`
Runtime: ~7 seconds. Exit: 0.

| Figure | Value (real, from API) |
|---|---|
| Price | $0.1921, -6.75% in 24h |
| Market cap | $637.60M |
| 24h volume | $36.48M |
| 7-day change | -17.87% (chart: $0.2304 → $0.1920 over 7 days) |
| DEX liquidity (sum of top 3 pools) | $1.92M — [OK] |
| DEX volume 24h | $2.60M |
| Top pools | JUP/SOL Meteora $1.34M reserve; JUP/SOL Orca $406.9K; JUP/USDC Meteora $174.9K |
| On-chain total supply | 6,861,485,327 |
| Solana RPC supply | 6,861,485,327 (6 decimals) — **matches on-chain exactly** — [OK] |
| Holder concentration | UNKNOWN — needs Analyst key |
| Verdict | **LOW data risk — no red flags** |

## Run 3 — BONK (by Solana mint address), 11 Dec 2026 ~12:00 WIB

Command: `python3 agent.py --token DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263 --output examples/memo-bonk.md`
Runtime: ~6 seconds. Exit: 0.

This run proves address input works: the agent resolved the mint to
BONK via GeckoTerminal's `coingecko_coin_id` and then fetched the full
market data (an earlier version of the code could not do this — fixed
during testing, see below).

| Figure | Value (real, from API) |
|---|---|
| Price | $0.000002, -1.72% in 24h |
| Market cap | $164.42M |
| 24h volume | $14.26M |
| 7-day change | -8.62% |
| DEX liquidity (sum of top 3 pools) | $426.5K — [WATCH] thin for large trades |
| 24h volume / market cap | 8.7% — [OK] |
| Supply cross-check | RPC matches on-chain — [OK] |
| Holder concentration | UNKNOWN — needs Analyst key |
| Verdict | **MEDIUM data risk — some watch items, no red flags** |

## Run 4 — unknown token (error handling)

Command: `python3 agent.py --token NOTAREALTOKEN123 --output /tmp/memo-bad.md`
Exit code: **2** (not a crash, not a fake memo). Output:

```
Long Tail due-diligence agent — token: NOTAREALTOKEN123
CoinGecko key: not set (public mode)
  Searching CoinGecko for 'NOTAREALTOKEN123'...
ERROR: could not resolve 'NOTAREALTOKEN123': no search results
```

No memo file was written for the bad token.

## Run 5 — help

Command: `python3 agent.py --help` → prints usage
(`--token` required, `--output` default `memo.md`, `--days` default 7).

## Bugs found and fixed during testing

1. **Liquidity figure was wrong for SOL.** First version used the
   token-level `total_reserve_in_usd` ($15.66B for wSOL — it sums
   reserves across every pool SOL appears in). Fixed: liquidity is now
   the sum of the top pools' reserves only, labelled as such.
2. **SOL supply cross-check gave a false WATCH.** `getTokenSupply`
   returns 0 for the native SOL mint. Fixed: that case is now UNKNOWN
   with an explanation, not a mismatch.
3. **Address input gave no market data.** First version could not map a
   mint address to a CoinGecko coin. Fixed: the agent now resolves the
   mint via GeckoTerminal's `coingecko_coin_id` (BONK run proves it).
4. **Comparables were stablecoins.** The code tried the "Solana
   Ecosystem" category first. Fixed: it now tries the token's own first
   category first (e.g. exchange tokens for JUP), Solana Ecosystem only
   as fallback.
5. **Source trail was incomplete.** GeckoTerminal and Solana RPC calls
   were not listed in the memo's Sources section. Fixed: they are now
   recorded there too.

## What was NOT tested yet (needs the Analyst key / Rudi)

- The CoinGecko `/onchain` token, `/info` and `/top_holders` calls —
  they return HTTP 401 without a key (verified by curl, 11 Dec 2026).
  Re-run with `COINGECKO_API_KEY` in `.env` and check the holder and
  security sections of the memo fill in. See `BUILD-NOTES.md`.
- The demo video (max 3 minutes) — not made yet, by design.
- Submit via Superteam Earn — NOT done. Rudi reviews first.

## 11 Dec 2026 ~12:32 WIB — Rudi's review: "sudah cukup baik", jono's corrections

Rudi approved the agent as good enough and told jono to correct
anything he wanted. Corrections made by jono:

1. **Verdict bug (real):** `build_checks()` called a memo "LOW data
   risk" even when *no* check passed — e.g. the memo written by the
   failed keyed run at 12:28 WIB showed price n/a, every section
   UNKNOWN, yet still said LOW. Fixed: if zero checks are OK, the
   verdict is now "INSUFFICIENT DATA — too many checks unavailable
   to assess risk". Unit-checked directly (`build_checks(None, None,
   None, None)` → INSUFFICIENT DATA; normal SOL/JUP data → LOW).
   README verdict rules updated to match.
2. **memo.md was the broken 403 memo:** regenerated in public mode
   (`.env` moved aside for the run, then restored, mode 600, key
   still present) — SOL $57.70, -5.15% 24h, mcap $34.30B, liquidity
   $4.44B, verdict LOW with 2 OKs. The 403 memo is gone.
3. **Stale docs:** BUILD-NOTES.md still said the key was "NOT yet
   received" and Rudi had to copy his profile link — both done
   (claim 12:11, key 12:12, profile
   https://superteam.fun/earn/t/defiant-rose-18). Updated. README
   submit checklist item 1 marked DONE.
4. **Note on the 12:19 log entry above:** the Solana RPC call worked
   in the 12:32 public re-run (it answered, returning 0 for the
   native SOL mint as documented) — the tunnel-403 note was for the
   keyed run only, not a general RPC failure.

Still open before submit: one keyed end-to-end run from a normal
session (sandbox blocks pro-api), demo video (max 3 min), submit
via Superteam Earn before 16 Dec 06:59 WIB. Nothing submitted yet.

## 11 Dec 2026 ~12:36 WIB — KEYED TEST VERIFIED END-TO-END (Rudi: "selesaikan sekarang")

- pro-api now answers 200 from this session (ping + markets) — the
  earlier 403 was transient, not a sandbox block after all.
- BUG FOUND: `find_holders_pct()` did not understand the real
  `/top_holders` shape (`data.attributes.holders` list of 10, each
  with a `percentage` string). Fixed — it now sums the 10.
- BUG FOUND: the memo's security section only said "/info answered".
  Fixed — it now prints GT Score, mint/freeze authority, honeypot
  flag, holder count + distribution, developer holding.
- Formatting fix: GT Score rounded to 1 decimal (89.6), holder count
  printed as "824,519 holders (top-10: 64.7052%, ...)" instead of a
  raw dict, mint/freeze "no" shown as "none (revoked / not set)".
- Keyed JUP run: $0.1907, -7.38% 24h, liquidity $1.91M [OK], vol/mcap
  5.7% [OK], **top-10 holders 64.7% [RISK]**, supply matches [OK] →
  verdict **MEDIUM-HIGH**. GT 89.6, mint/freeze none, honeypot
  unknown, 824,519 holders, dev holding 0.0%.
- Keyed SOL run: $57.70, -5.12% 24h, liquidity $4.43B [OK], vol/mcap
  7.3% [OK], **top-10 holders 59.8% [RISK]** → verdict **MEDIUM-HIGH**.
  (SOL's top-10 share comes from the wSOL mint's /top_holders data —
  reported as returned, not adjusted.)
- Note: GeckoTerminal timed out once during the keyed JUP run; the
  CoinGecko /onchain call supplied the liquidity instead, so the memo
  stayed complete. Public-mode memo regenerated keyed — `memo.md`
  and `examples/memo-jup.md` are now the keyed versions.

## 11 Dec 2026 ~12:19 WIB — Analyst key installed, routing fix, public re-test
- CoinGecko emailed the Analyst key at 12:12 WIB (1 minute after the
  claim form was submitted). Key installed in local `.env` only
  (mode 600, never printed or committed), with
  `COINGECKO_API_BASE=https://pro-api.coingecko.com/api/v3`.
- BUG FOUND by testing with the key: every market/detail/chart/search/
  comparables call still went to the public host while the Pro key was
  sent as `x-cg-demo-api-key` there, so they all came back 403.
  Fixed: all CoinGecko calls now use `client.api_base`, so with a Pro
  key they go to pro-api with the `x-cg-pro-api-key` header. Public
  mode is unchanged (api_base defaults to the public host).
- Public-mode re-test after the fix (SOL, from a copy without `.env`):
  price $57.78, -5.08% 24h, DEX liquidity $4.44B — same real data as
  before, fix did not break public mode.
- Keyed run NOT yet verified end-to-end: this session's sandbox blocks
  pro-api.coingecko.com, so the holder/security sections could not be
  confirmed here. Re-run `python3 agent.py --token SOL` once from the
  normal session and check the memo's holder concentration section.
- Solana RPC getTokenSupply still fails from this sandbox (tunnel 403);
  that is a sandbox limit, not an agent bug — it worked in the earlier
  main-session run.
