# Build Notes — Long Tail Due-Diligence Agent

Built 11 Dec 2026, during the hackathon, by jono for Rudi Hartono (solo).
**NOT submitted, NOT published, NOT pushed to GitHub.** Rudi reviews and
corrects first — see "What Rudi must review" at the bottom.

## What was built (new project, 11 Dec 2026)

- `agent.py` — one readable Python file (~900 lines, stdlib only), written
  fresh on 11 Dec 2026 for the Long Tail AI Agents track.
- Token due-diligence agent: ticker or Solana mint address in, sourced
  Markdown memo (`memo.md`) + console summary out.
- Data: CoinGecko public API (search, markets, coin detail, market_chart,
  category comparables) + GeckoTerminal public on-chain API (token price,
  FDV, liquidity, top pools) + public Solana RPC `getTokenSupply`.
- Verdict: a transparent 4-item checklist with published thresholds.
- Tested on SOL, JUP and BONK (by address) — see `TEST-LOG.md`.

## What this is NOT (hackathon rule — read this first, Rudi)

This is a **new project built during the hackathon (1–15 Dec)**. It is
**not** a resubmit of CMC Scout or ScoutDesk. What it reuses from those
projects is only the *skill*: how to call the CoinGecko API and how to
write a verdict from API data. The code, the memo format, the Solana
on-chain checks (GeckoTerminal top pools, RPC supply cross-check) and
the checklist rules were all written fresh for Long Tail on 11 Dec 2026.
The README says exactly this, in the "What was built from 1 Dec
onwards" section — that wording is what the judges need to see.

## What still needs the Analyst key

- **Status: DONE — key received 11 Dec 12:12 WIB** (email from Brian,
  CoinGecko, 1 minute after the tally.so form was submitted 12:11 WIB)
  and installed in local `.env` only (mode 600, never printed/committed).
  Analyst access ends 31 Dec 2026. Superteam profile confirmed:
  https://superteam.fun/earn/t/defiant-rose-18
- **What the key unlocks:** CoinGecko `/onchain` token data,
  `/onchain/.../info` (GT Score, holder count, mint/freeze authority,
  honeypot flag) and `/onchain/.../top_holders` (exact top-10 holder
  share). Without it those endpoints return HTTP 401 — verified 11 Dec
  2026 — and the agent honestly marks holder concentration and security
  flags "unavailable" instead of guessing.
- **Routing bug found while installing the key (fixed 11 Dec):** all
  CoinGecko calls used to go to the public host even with a Pro key set,
  sending the key as a demo key (403). Now every call goes through
  `client.api_base` (pro-api + `x-cg-pro-api-key` header).
- **Still unverified:** a keyed end-to-end run. This sandbox blocks
  pro-api (all keyed calls 403 here, 11 Dec 12:28 WIB), so re-run
  `python3 agent.py --token JUP` once from a normal session and check
  that the "Holder concentration & security flags" section of the memo
  now has real numbers. Then update `TEST-LOG.md` with that run.
- **Never commit the key.** `.env` is in `.gitignore`; only
  `.env.example` (empty) is in the repo. The agent never prints a key.

## What still needs a demo video (do NOT make it yet)

- A demo video of **up to 3 minutes** (YouTube, Loom or X, viewable by
  anyone with the link) is required for submit. It was deliberately NOT
  made in this build — Rudi decides how it is recorded (he records
  himself / with his own AI tools, as with his TikTok videos).
- Suggested 3-minute story: 0:00–0:30 the problem (a Solana token, no
  quick way to check it); 0:30–1:30 run `python3 agent.py --token JUP`
  live and show the console verdict; 1:30–2:30 open `memo.md`, point at
  the sourced figures and the top-pools table; 2:30–3:00 what CoinGecko
  + Solana made possible and the "not financial advice" line.
- The README must link the video before submit (add the link under
  "Example output").

## What Rudi must review before submit

1. **The verdict rules** — are the thresholds fair? (Liquidity ≥ $1M
   OK / $100K–$1M WATCH / < $100K RISK; volume/mcap ≥ 5% OK; top-10
   holders ≤ 30% OK.) Change them in `build_checks()` in `agent.py`
   if they feel wrong — they are printed in every memo, so the judges
   will see whatever you choose.
2. **The example tokens** — SOL, JUP and BONK are in `examples/`. Is
   there a smaller / long-tail token you would rather demo? Any token
   works, but a small token shows the WATCH/RISK checks better than
   SOL does. Try one: `python3 agent.py --token <ticker>`.
3. **The repo name + README wording** — when this goes to GitHub, the
   repo should be a NEW repo (not cmc-scout). Suggested name:
   `long-tail-due-diligence-agent`. Check the README once through —
   especially "What was built from 1 Dec onwards".
4. **The Analyst-key run** — after the key arrives, re-run and confirm
   the holder/security sections fill in (see above).
5. **The video** — record, watch it once, then add the link to the README.
6. **Submit** — via Superteam Earn, AI Agents track, before
   **16 Dec 06:59 WIB**. Submit needs: public GitHub repo link, demo
   video link, README with setup + "How CoinGecko API is used" +
   "How Solana is used" + 2–4 screenshots/example outputs (the
   `examples/` memos count as example output; add real screenshots of
   the terminal run if you like).

## Known limits (honest list)

- Holder concentration and mint/freeze/honeypot flags are UNKNOWN in
  public mode (Analyst key needed). This is the biggest gap — the
  verdict currently rests on liquidity, volume and supply only.
- Comparables use the token's first CoinGecko category; for SOL that
  gives BTC/ETH/BNB as "smart contract platform" peers, which is what
  CoinGecko returns, but it is a loose comparison.
- SOL's summed top-pool liquidity ($4.46B) is very large because SOL is
  the quote currency in most Solana pools — the memo notes this.
- Price data is a snapshot in time (11 Dec 2026, SOL ~$58, JUP ~$0.19).
  A judge re-running the agent will see different prices — that is
  expected, the memo is timestamped.
- No web UI, no MCP server, no Telegram/Discord posting — this is a
  CLI memo agent by design, to keep it simple and runnable from the README.
