# Demo Video Notes — Long Tail Due-Diligence Agent

## File

- `demo-video.mp4` — 1280x720, H.264, 30 fps, no audio track
- **Duration: 2:33 (153 seconds)** — under the 3-minute limit
- **Size: 1.4 MB** — well under GitHub's 25 MB file limit
- Built 11 Dec 2026 with ffmpeg 8.1.2 (slides rendered with Python/PIL,
  DejaVu fonts). Verified with `ffprobe` (153.0 s) and a full
  `ffmpeg -f null -` decode pass — plays clean end to end.
- Frame spot-checks at 0:05, 0:45, 1:18, 2:00 and 2:30 all show the
  intended slide.

## What it shows

| Time | Scene |
|---|---|
| 0:00–0:08 | Title: Long Tail Token Due-Diligence Agent, Rudi Hartono (aripintu), AI Agents track |
| 0:08–0:30 | The problem: thousands of new Solana tokens, price/liquidity/holders scattered, checking one token takes 20 minutes and you still guess |
| 0:30–0:50 | Real terminal run, part 1: `python3 agent.py --token JUP` — the actual console output captured 11 Dec 2026 (public mode) |
| 0:50–1:10 | Real terminal run, part 2: the verdict and checklist as printed |
| 1:10–1:25 | With the Analyst key: top-10 holders own 64.7% of JUP = RISK, verdict flips LOW → MEDIUM-HIGH |
| 1:25–1:50 | The memo — JUP key facts: $0.1907 (-7.38% 24h), mcap $633.25M, 24h volume $35.83M, DEX liquidity $1.91M, 7-day $0.2281 → $0.1907, supply 6,861,485,327 verified on Solana RPC |
| 1:50–2:10 | Holder & security: GT Score 89.6, mint authority none, freeze authority none, honeypot unknown, 824,519 holders; top pools JUP/SOL Meteora $1.33M, JUP/SOL Orca $403K, JUP/USDC Meteora $174K |
| 2:10–2:25 | What made it possible: CoinGecko API + Solana RPC + GeckoTerminal; every figure sourced, never invented |
| 2:25–2:33 | Closing: `python3 agent.py --token JUP`, Long Tail AI Agents track, "Not financial advice." |

## How the numbers were sourced

- The terminal scenes are the **real console output** of a public-mode
  run of `agent.py --token JUP` on 11 Dec 2026 (JUP $0.1906, -7.41%
  24h, liquidity $1.91M, verdict LOW in public mode because holder
  data is UNKNOWN without a key).
- The keyed figures on the memo/holder slides come from the verified
  keyed run on 11 Dec 2026 (`examples/memo-jup.md`, generated 05:36
  UTC): JUP $0.1907 (-7.38% 24h), top-10 holders 64.7% = RISK,
  verdict MEDIUM-HIGH; SOL $57.70 (-5.12% 24h), liquidity $4.43B,
  top-10 59.8% = RISK. The video states the public run is public mode
  and the keyed numbers are the keyed run — the two are not mixed.
- The SOL figures are not shown on screen (only JUP is demoed); they
  are in `memo.md` for the judges to re-run.

## Safety

- **No API key appears anywhere in the video.** The terminal capture
  was run in public mode (`CoinGecko key: not set`), and the captured
  output was checked for key strings (none). The `.env` file was not
  opened, edited, or moved during video production (still mode 600,
  untouched since 05:19 UTC).
- No wallet, seed phrase, private key, or transaction appears.

## What is NOT in the video

- No voiceover and no music — slides + terminal only. A voiceover
  would need Rudi recording himself.
- No GitHub repo URL on screen — the repo link goes on the Superteam
  submission form and in the README, not in the video.
- No live screen recording — the terminal run is a faithful render of
  the real captured console output, not a video of a screen. The
  command and every output line are verbatim from the real run.

## Before submit

**Rudi still needs to watch this video once** (`demo-video.mp4`) and
confirm he is happy with it before it is linked in the README /
submitted via Superteam Earn (deadline 16 Dec 06:59 WIB).
