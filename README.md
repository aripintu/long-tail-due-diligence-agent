# Long Tail — Token Due-Diligence Agent

**Track:** AI Agents (Long Tail: CoinGecko API hackathon on Solana, Superteam + CoinGecko)
**Author:** Rudi Hartono (solo, username `aripintu`)
**Deadline:** 15 Dec 2026, 23:59 UTC (16 Dec 06:59 WIB)

A simple CLI agent that does due diligence on a Solana token and writes
a short, fully sourced memo. Give it a ticker or a Solana mint address —
it checks the price, market, 7-day history, Solana DEX liquidity and top
pools, holder concentration and security flags (when the data is
available), and same-category comparables. Every figure in the memo names
its source. If a figure cannot be fetched, the memo says "unavailable" —
it never invents a number.

> **Not financial advice.** This is a research memo, not a buy/sell call.

Market & Onchain Data Powered by CoinGecko API — https://www.coingecko.com/en/api

## Quick start

```bash
# 1. You need Python 3.9+ only. No pip install — stdlib only.
python3 --version

# 2. (Optional) If you have the hackathon Analyst key, copy the example
#    env file and paste your key. Without a key the agent still works
#    in public mode (see "What the Analyst key unlocks" below).
cp .env.example .env

# 3. Run it — SOL is the built-in example.
python3 agent.py --token SOL

# 4. Read the memo it just wrote.
cat memo.md
```

More examples:

```bash
python3 agent.py --token JUP
python3 agent.py --token BONK --output examples/memo-bonk.md
# By Solana mint address (works too — the agent resolves the coin itself):
python3 agent.py --token JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN
python3 agent.py --token RAY --days 30
```

## What you get

| File | What it is |
|---|---|
| `agent.py` | The whole agent — one readable Python file, stdlib only |
| `memo.md` | The latest memo (SOL, generated 11 Dec 2026) |
| `examples/memo-sol.md` | Example memo — SOL |
| `examples/memo-jup.md` | Example memo — JUP (Jupiter) |
| `examples/memo-bonk.md` | Example memo — BONK (by mint address) |
| `.env.example` | Env template — **no real keys in this repo, ever** |
| `TEST-LOG.md` | The test runs that prove it works, with real numbers |
| `BUILD-NOTES.md` | What still needs the Analyst key, the demo video, and Rudi's review |

## Example output

Console summary for `python3 agent.py --token JUP`:

```
Token: Jupiter (JUP)
Price:  $0.1921 (-6.75% 24h)
Verdict: LOW data risk — no red flags in the checks above
  [OK] DEX liquidity (total reserve) — $1.92M (sum of top 3 pools' reserves)
  [OK] 24h volume / market cap — 5.7% — active trading
  [UNKNOWN] Holder concentration (top-10 share) — unavailable in public mode
  [OK] Supply cross-check (RPC vs on-chain) — Solana RPC supply matches on-chain data
Memo written to: examples/memo-jup.md
```

And the memo it writes (`examples/memo-jup.md`, key facts):

| Figure | Value |
|---|---|
| Price (USD) | $0.1921 |
| Market cap | $637.60M |
| 24h volume | $36.48M |
| 7d change | -17.87% |
| DEX liquidity (sum of top 3 pools' reserves) | $1.92M |
| DEX volume 24h | $2.60M |
| On-chain total supply | 6,861,485,327 |
| Supply verified on Solana RPC | 6,861,485,327 (6 decimals) |

Top pools in the same memo (JUP / SOL on Meteora, $1.34M reserve;
JUP / SOL on Orca, $406.9K reserve; JUP / USDC on Meteora, $174.9K
reserve) — each with 24h volume, price change and buys/sells, all
sourced from GeckoTerminal. Full memos: `examples/memo-sol.md`,
`examples/memo-jup.md`, `examples/memo-bonk.md`.
## Demo video
Watch the agent run (2:33, no audio): [demo-video.mp4](https://github.com/aripintu/long-tail-due-diligence-agent/blob/main/demo-video.mp4)
It runs `python3 agent.py --token JUP` live, shows the sourced memo, and  the holder/security section unlocked by the Analyst key.

## How CoinGecko API is used

CoinGecko is the core of every answer — the agent calls it for:

| Endpoint | Used for |
|---|---|
| `GET /search?query=` | Resolve a ticker/word to a CoinGecko coin id |
| `GET /coins/markets?ids=&price_change_percentage=24h,7d` | Price, market cap, 24h volume, 24h/7d change, rank, supplies |
| `GET /coins/{id}` | Categories, description, homepage, Solana mint address |
| `GET /coins/{id}/market_chart?days=7` | 7-day price history (start/end, high/low) |
| `GET /coins/markets?category=` | Same-category comparables (top 5 by market cap) |
| `GET /onchain/networks/solana/tokens/{mint}?include=top_pools` | On-chain price, FDV, liquidity, top pools — **Analyst key only** |
| `GET /onchain/networks/solana/tokens/{mint}/info` | GT Score, holder count, mint/freeze authority — **Analyst key only** |
| `GET /onchain/networks/solana/tokens/{mint}/top_holders` | Exact top-10 holder share — **Analyst key only** |

Two things a judge should know:

1. **The on-chain endpoints return HTTP 401 without a key**
   (verified 11 Dec 2026). So in public mode the agent uses
   **GeckoTerminal** (`api.geckoterminal.com/api/v2/networks/solana/...`),
   CoinGecko's public on-chain API — same data shape, no key — for the
   token price, FDV, liquidity and top pools. The memo labels which
   source each figure came from.
2. **Holder concentration and security flags are honestly "unavailable"**
   in public mode. The agent does not guess them. With the Analyst key
   (`.env`, `COINGECKO_API_KEY`) it calls `/info` and `/top_holders`
   automatically. See `BUILD-NOTES.md`.

Attribution: every figure in `memo.md` links to the exact API URL or
page it came from, and the memo ends with "Market & Onchain Data
Powered by CoinGecko API".

## How Solana is used

- **Identity is the Solana mint address.** Every on-chain lookup is on
  network `solana` — the token is looked up by its SPL mint, not just
  by name.
- **Public Solana RPC (read-only).** `getTokenSupply` on
  `https://api.mainnet-beta.solana.com` verifies the mint really exists
  on Solana mainnet and returns its real supply and decimals. The agent
  cross-checks that supply against the on-chain supply from
  GeckoTerminal — for JUP both said exactly 6,861,485,327.
  (One honest edge case: the native SOL mint returns 0 from
  `getTokenSupply`, so for SOL the memo says the cross-check does not
  apply instead of flagging a false mismatch.)
- **Solana DEX data.** Liquidity and top pools come from Solana DEXes
  (Raydium, Orca, Meteora, …) as returned per pool, with reserve,
  24h volume, price change and buys/sells.
- **No wallet, no trade.** The agent never asks for a wallet, private
  key or seed phrase, never signs anything and never sends a
  transaction. It only reads public data.

## What was built from 1 Dec onwards (hackathon rule)

This is a **new project, built 11 Dec 2026 during the hackathon** for
the AI Agents track. It is **not** a resubmit of CMC Scout or
ScoutDesk. What it reuses is only the *skill* from those projects
(CoinGecko API + agent verdicts) — the code, the memo format and the
Solana on-chain checks in this repo were written fresh for Long Tail
on 11 Dec 2026. See `BUILD-NOTES.md` for the exact split.

## The verdict rules (shown in every memo)

The agent's checklist is deliberately simple and public, so a reader
can disagree with it:

- DEX liquidity ≥ $1M = OK, $100K–$1M = WATCH, < $100K = RISK
- 24h volume / market cap ≥ 5% = OK, 1–5% = WATCH, < 1% = RISK
- Top-10 holders ≤ 30% = OK, 30–50% = WATCH, > 50% = RISK

0 RISK flags = LOW, 1 RISK flag = MEDIUM-HIGH, 2+ = HIGH data risk.
UNKNOWN items (holder data without a key) never count as a pass or a
fail — they are listed as unknown. One guardrail added 11 Dec: if
**no check at all passes** (e.g. every API call failed), the verdict
is "INSUFFICIENT DATA" instead of LOW — an empty memo must never
look safe.

## Rate limits & errors

- The agent waits ~1 second between CoinGecko calls and retries once
  after a 429 (rate-limit) response, then marks that section
  "unavailable" instead of crashing or inventing data.
- Unknown token? It exits with code 2 and a clear error:
  `ERROR: could not resolve 'NOTAREALTOKEN123': no search results`
- No API key is ever printed, logged or committed. `.env` is in
  `.gitignore`; the repo only ships `.env.example`.

## Submit checklist (for Rudi — do NOT submit before this)

1. ~~Claim the Analyst key (tally.so form, before 13 Dec 06:59 WIB)~~ —
   DONE 11 Dec 12:11 WIB, key arrived 12:12 WIB and is in local `.env`
   only. Keyed re-run still needs one verification from a normal
   session (this sandbox blocks pro-api, see `TEST-LOG.md`).
2. Record the demo video (max 3 minutes) — see `BUILD-NOTES.md`.
3. Read `BUILD-NOTES.md` — it lists everything Rudi must review
   before submit. Submit via Superteam Earn before 16 Dec 06:59 WIB.
