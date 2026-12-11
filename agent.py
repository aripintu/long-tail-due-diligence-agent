#!/usr/bin/env python3
"""
Long Tail — Token Due-Diligence Agent (AI Agents track)
=====================================================
A simple, beginner-readable CLI agent for Solana tokens.

What it does
------------
Give it a ticker (SOL, JUP, BONK ...) or a Solana token address
(mint address) and it:

  1. Resolves the token with the CoinGecko API.
  2. Gathers price, market cap, volume and 7-day price history.
  3. Gathers Solana on-chain data: DEX liquidity, top pools,
     24h volume and (via public Solana RPC) the real token supply.
  4. Gathers same-category comparables.
  5. Writes a short memo (memo.md) where EVERY figure names its
     source, plus a plain-English checklist verdict.

What it does NOT do
-------------------
No wallet, no private key, no seed phrase, no trade, no payment,
no mainnet transaction. It only READS public data. It is not
financial advice — it is a research memo.

API keys
--------
Works with NO key at all (CoinGecko public endpoints + the public
GeckoTerminal on-chain API, which is CoinGecko's on-chain service).
If you have the hackathon Analyst key, put it in a .env file
(see .env.example). With a key the agent also tries the
CoinGecko on-chain /info and /top_holders endpoints, which
return HTTP 401 without a key (verified 11 Dec 2026).

Usage
-----
    python3 agent.py --token SOL
    python3 agent.py --token JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN
    python3 agent.py --token BONK --output examples/memo-bonk.md

Only the Python standard library is used — no pip install needed.
"""

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

COINGECKO_BASE = "https://api.coingecko.com/api/v3"
# GeckoTerminal is CoinGecko's public on-chain API. It needs no key and
# returns the same JSON shape as CoinGecko's /onchain endpoints.
GECKOTERMINAL_BASE = "https://api.geckoterminal.com/api/v2"
SOLANA_RPC_URL = "https://api.mainnet-beta.solana.com"

# Small built-in map so common tickers work even if search is slow.
# symbol -> (coingecko coin id, solana mint address)
KNOWN_TOKENS = {
    "SOL": ("solana", "So11111111111111111111111111111111111111112"),  # wrapped SOL
    "WSOL": ("wrapped-solana", "So11111111111111111111111111111111111111112"),
    "JUP": ("jupiter-exchange-solana", "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN"),
    "RAY": ("raydium", "4k3Dyjzvzp8eMZWUXbBCjEvwSkfaJJjAuCNmXbZvV"),
    "BONK": ("bonk", "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"),
    "WIF": ("dogwifcoin", "EKpQGSJtjMFqKZ9KQanSqYXRcF8fBopzLHYxdM65zcjm"),
    "ORCA": ("orca", "orcaEKTdK7LKz57vaAYr9QeNsVEPfiu6QeMU1kektZEQ"),
    "USDC": ("usd-coin", "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"),
    "USDT": ("tether", "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB"),
}

BASE58 = set("123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz")


def looks_like_solana_address(text):
    """A Solana mint address is 32-44 base58 characters."""
    return 32 <= len(text) <= 44 and all(c in BASE58 for c in text)


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------

def load_dotenv(path=".env"):
    """Read KEY=VALUE lines from .env into os.environ (no overwrite)."""
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def fmt_usd(value):
    if value is None:
        return "n/a"
    try:
        value = float(value)
    except (TypeError, ValueError):
        return "n/a"
    if abs(value) >= 1_000_000_000:
        return f"${value / 1_000_000_000:.2f}B"
    if abs(value) >= 1_000_000:
        return f"${value / 1_000_000:.2f}M"
    if abs(value) >= 1_000:
        return f"${value / 1_000:.1f}K"
    return f"${value:,.2f}"


def fmt_price(value):
    if value is None:
        return "n/a"
    try:
        value = float(value)
    except (TypeError, ValueError):
        return "n/a"
    if value == 0:
        return "$0"
    if abs(value) < 0.01:
        return f"${value:.6f}"
    if abs(value) < 1:
        return f"${value:.4f}"
    return f"${value:,.2f}"


def fmt_pct(value):
    if value is None:
        return "n/a"
    try:
        return f"{float(value):+.2f}%"
    except (TypeError, ValueError):
        return "n/a"


def fmt_num(value):
    if value is None:
        return "n/a"
    try:
        return f"{float(value):,.0f}"
    except (TypeError, ValueError):
        return "n/a"


def now_utc():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


# ---------------------------------------------------------------------------
# HTTP layer — one place for all API calls, with polite rate-limit handling
# ---------------------------------------------------------------------------

class ApiClient:
    """Tiny wrapper around urllib with CoinGecko key support + 429 retry."""

    def __init__(self, api_key=None, api_base=None):
        self.api_key = api_key or os.environ.get("COINGECKO_API_KEY", "")
        # Analyst / Pro keys use the pro host; demo keys use the public host.
        self.api_base = api_base or os.environ.get(
            "COINGECKO_API_BASE", COINGECKO_BASE
        )
        self.calls = []  # (url, status) — used for the memo's source trail

    def headers(self):
        headers = {"Accept": "application/json", "User-Agent": "long-tail-dd-agent/1.0"}
        if self.api_key:
            if "pro-api.coingecko.com" in self.api_base:
                headers["x-cg-pro-api-key"] = self.api_key
            else:
                headers["x-cg-demo-api-key"] = self.api_key
        return headers

    def get(self, url, retries=1):
        """GET JSON. Returns (data, error_string). error is None on success."""
        for attempt in range(retries + 1):
            try:
                req = urllib.request.Request(url, headers=self.headers())
                with urllib.request.urlopen(req, timeout=25) as resp:
                    self.calls.append((url, resp.status))
                    return json.loads(resp.read().decode("utf-8")), None
            except urllib.error.HTTPError as e:
                self.calls.append((url, e.code))
                if e.code == 429 and attempt < retries:
                    wait = 10
                    try:
                        wait = int(e.headers.get("Retry-After", "10"))
                    except ValueError:
                        pass
                    print(f"  [rate-limited 429] waiting {wait}s, retrying once...")
                    time.sleep(min(wait, 30))
                    continue
                if e.code == 401:
                    return None, "401 Unauthorized — this endpoint needs an API key"
                if e.code == 404:
                    return None, "404 Not found"
                return None, f"HTTP {e.code}"
            except Exception as e:  # network error, timeout, bad JSON, ...
                self.calls.append((url, "error"))
                return None, f"request failed: {e}"
            time.sleep(1.0)  # be polite: ~1 call per second to CoinGecko
        return None, "rate-limited (429) after retry"

    def post_json(self, url, payload):
        """POST JSON (used for Solana RPC). Returns (data, error_string)."""
        body = json.dumps(payload).encode("utf-8")
        for attempt in range(2):
            try:
                req = urllib.request.Request(
                    url, data=body,
                    headers={"Content-Type": "application/json",
                             "User-Agent": "long-tail-dd-agent/1.0"},
                )
                with urllib.request.urlopen(req, timeout=25) as resp:
                    return json.loads(resp.read().decode("utf-8")), None
            except Exception as e:
                if attempt == 0:
                    time.sleep(2)
                    continue
                return None, f"request failed: {e}"
        return None, "request failed"


# ---------------------------------------------------------------------------
# Step 1 — resolve the token (ticker -> CoinGecko id + Solana mint)
# ---------------------------------------------------------------------------

def resolve_token(client, raw):
    """Return dict with symbol, coin_id, mint, name. Raises SystemExit if unknown."""
    raw = raw.strip()
    if looks_like_solana_address(raw):
        # Try to match the mint to a CoinGecko coin via GeckoTerminal's
        # coingecko_coin_id field, so an address input still gets the
        # full market data (price, market cap, categories, chart).
        # Uses the caller's client so the call shows in the source trail.
        data, _err = client.get(
            f"{GECKOTERMINAL_BASE}/networks/solana/tokens/{raw}")
        attrs = ((data or {}).get("data") or {}).get("attributes") or {}
        coin_id = attrs.get("coingecko_coin_id")
        name = attrs.get("name") or ("Solana token " + raw[:8])
        symbol = (attrs.get("symbol") or "").upper() or raw[:4] + "…" + raw[-4:]
        return {"input": raw, "symbol": symbol,
                "coin_id": coin_id, "mint": raw, "name": name}

    symbol = raw.upper()
    if symbol in KNOWN_TOKENS:
        coin_id, mint = KNOWN_TOKENS[symbol]
        return {"input": raw, "symbol": symbol, "coin_id": coin_id,
                "mint": mint, "name": symbol}

    # Fall back to CoinGecko search: pick the best Solana match.
    print(f"  Searching CoinGecko for '{raw}'...")
    url = client.api_base + "/search?query=" + urllib.parse.quote(raw)
    data, err = client.get(url)
    if err or not data or not data.get("coins"):
        print(f"ERROR: could not resolve '{raw}': {err or 'no search results'}")
        sys.exit(2)
    coins = data["coins"]
    exact = [c for c in coins if c.get("symbol", "").upper() == symbol]
    pick = exact[0] if exact else coins[0]
    coin_id = pick["id"]
    # The mint address comes from the coin detail page (platforms.solana).
    detail, err2 = client.get(
        f"{client.api_base}/coins/{coin_id}"
        "?localization=false&tickers=false&community_data=false&developer_data=false"
    )
    mint = None
    if detail:
        mint = (detail.get("platforms") or {}).get("solana")
    return {"input": raw, "symbol": pick.get("symbol", "").upper() or symbol,
            "coin_id": coin_id, "mint": mint, "name": pick.get("name", coin_id)}


# ---------------------------------------------------------------------------
# Step 2 — gather the data (each function returns plain data + source URL)
# ---------------------------------------------------------------------------

def fetch_market(client, coin_id):
    """Price / market cap / volume from /coins/markets."""
    url = (f"{client.api_base}/coins/markets?vs_currency=usd&ids={coin_id}"
           "&price_change_percentage=24h,7d")
    data, err = client.get(url)
    if err or not data:
        return None, err or "empty response", url
    return data[0], None, url


def fetch_coin_detail(client, coin_id):
    url = (f"{client.api_base}/coins/{coin_id}"
           "?localization=false&tickers=false&community_data=false&developer_data=false")
    data, err = client.get(url)
    return data, err, url


def fetch_chart(client, coin_id, days=7):
    url = (f"{client.api_base}/coins/{coin_id}/market_chart"
           f"?vs_currency=usd&days={days}")
    data, err = client.get(url)
    if err or not data or not data.get("prices"):
        return None, err or "empty response", url
    prices = [p for _, p in data["prices"]]
    return {
        "start": prices[0], "end": prices[-1],
        "high": max(prices), "low": min(prices),
        "change_pct": (prices[-1] / prices[0] - 1) * 100 if prices[0] else None,
        "points": len(prices),
    }, None, url


def fetch_onchain_coingecko(client, mint):
    """CoinGecko /onchain endpoints. Needs a key — 401 without one.

    Returns (token_data, info_data, holders_data, notes list).
    """
    base = client.api_base + "/onchain/networks/solana/tokens"
    notes = []
    if not client.api_key:
        notes.append("CoinGecko /onchain needs an API key (HTTP 401 without "
                     "one, verified 11 Dec 2026) — skipped in public mode. "
                     "Set COINGECKO_API_KEY in .env to enable it.")
        return None, None, None, notes
    token, err = client.get(f"{base}/{mint}?include=top_pools")
    info, err2 = client.get(f"{base}/{mint}/info")
    holders, err3 = client.get(f"{base}/{mint}/top_holders")
    if err:
        notes.append(f"CoinGecko /onchain token call failed: {err}")
    if err2:
        notes.append(f"CoinGecko /onchain info call failed: {err2} "
                     "(GT Score / mint authority unavailable)")
    if err3:
        notes.append("CoinGecko /top_holders failed — exact top-10 holder "
                     "share needs the Analyst plan.")
    return token, info, holders, notes


def fetch_onchain_public(mint):
    """GeckoTerminal public on-chain API — no key needed.

    Same data shape as CoinGecko /onchain: price, FDV, market cap,
    total reserve (liquidity) and top DEX pools.
    """
    client = ApiClient()  # no key on purpose
    url = (f"{GECKOTERMINAL_BASE}/networks/solana/tokens/{mint}"
           "?include=top_pools")
    data, err = client.get(url)
    return data, err, url


def fetch_solana_supply(mint):
    """Public Solana RPC: getTokenSupply — verifies the mint really exists
    on Solana and what its real supply/decimals are. Read-only."""
    client = ApiClient()
    payload = {"jsonrpc": "2.0", "id": 1, "method": "getTokenSupply",
               "params": [mint]}
    rpc_url = os.environ.get("SOLANA_RPC_URL", SOLANA_RPC_URL)
    data, err = client.post_json(rpc_url, payload)
    if err or not data or "result" not in data:
        return None, err or "no result from RPC", rpc_url
    value = data["result"]["value"]
    return {"amount": value.get("amount"), "decimals": value.get("decimals"),
            "ui_amount": value.get("uiAmount"),
            "ui_amount_string": value.get("uiAmountString")}, None, rpc_url


def fetch_comparables(client, coin_id, categories):
    """Top coins in the same CoinGecko category (Solana Ecosystem first)."""
    slugs = []
    for cat in categories or []:
        slug = cat.lower().replace(" ", "-").replace("(", "").replace(")", "")
        slugs.append(slug)
    # Try the token's own first category first (e.g. DEX for JUP) — it
    # gives real peers. "Solana Ecosystem" is only the fallback: its top
    # coins are mostly stablecoins, which are poor comparables.
    for slug in slugs + ["solana-ecosystem"]:
        url = (f"{client.api_base}/coins/markets?vs_currency=usd&category={slug}"
               "&order=market_cap_desc&per_page=6&page=1")
        data, err = client.get(url)
        if data:
            peers = [c for c in data if c.get("id") != coin_id][:5]
            if peers:
                return peers, slug, url
    return [], None, None


# ---------------------------------------------------------------------------
# Step 3 — verdict: a transparent checklist, not investment advice
# ---------------------------------------------------------------------------

def onchain_liquidity(onchain):
    """Usable liquidity = sum of the top pools' reserves.

    The token-level `total_reserve_in_usd` figure counts reserves across
    EVERY pool the token appears in (for wSOL that is thousands of pools,
    so it is far too big to call "liquidity"). Summing only the top
    pools returned with the token is the honest, checkable number.
    Returns (value_or_None, label).
    """
    if not onchain:
        return None, "n/a"
    pools = onchain.get("included") or []
    if pools:
        total = 0.0
        ok = False
        for pool in pools:
            reserve = (pool.get("attributes") or {}).get("reserve_in_usd")
            if reserve is not None:
                try:
                    total += float(reserve)
                    ok = True
                except (TypeError, ValueError):
                    pass
        if ok:
            return total, f"sum of top {len(pools)} pools' reserves"
    attrs = (onchain.get("data") or {}).get("attributes") or {}
    total = attrs.get("total_reserve_in_usd")
    if total is not None:
        try:
            return float(total), "total reserve (all pools)"
        except (TypeError, ValueError):
            pass
    return None, "n/a"


def build_checks(market, onchain, rpc_supply, holders_pct):
    """Each check is (label, result OK/WATCH/RISK/UNKNOWN, evidence text).

    Thresholds are the agent's own published rules, shown in the memo
    so a reader can disagree with them. Nothing here is a buy/sell call.
    """
    checks = []
    # Liquidity = sum of top pools' reserves (see onchain_liquidity).
    liq, liq_label = onchain_liquidity(onchain)
    if liq is None:
        checks.append(("DEX liquidity (total reserve)",
                       "UNKNOWN", "no on-chain liquidity figure returned"))
    elif liq >= 1_000_000:
        checks.append(("DEX liquidity (total reserve)", "OK",
                       f"{fmt_usd(liq)} ({liq_label})"))
    elif liq >= 100_000:
        checks.append(("DEX liquidity (total reserve)", "WATCH",
                       f"{fmt_usd(liq)} ({liq_label}) — thin for large trades"))
    else:
        checks.append(("DEX liquidity (total reserve)", "RISK",
                       f"only {fmt_usd(liq)} ({liq_label}) — very thin, slippage risk"))

    # 24h volume vs market cap: is anyone actually trading it?
    if market:
        vol = market.get("total_volume")
        mcap = market.get("market_cap")
        if vol and mcap and mcap > 0:
            ratio = vol / mcap
            if ratio >= 0.05:
                checks.append(("24h volume / market cap", "OK",
                               f"{ratio:.1%} — active trading"))
            elif ratio >= 0.01:
                checks.append(("24h volume / market cap", "WATCH",
                               f"{ratio:.1%} — modest trading"))
            else:
                checks.append(("24h volume / market cap", "RISK",
                               f"{ratio:.1%} — very quiet vs its size"))
        else:
            checks.append(("24h volume / market cap", "UNKNOWN",
                           "volume or market cap missing"))
    else:
        checks.append(("24h volume / market cap", "UNKNOWN",
                       "no CoinGecko market data"))

    # Holder concentration — only if the Analyst endpoint answered.
    if holders_pct is None:
        checks.append(("Holder concentration (top-10 share)", "UNKNOWN",
                       "unavailable in public mode — needs CoinGecko "
                       "Analyst key (/top_holders)"))
    elif holders_pct <= 30:
        checks.append(("Holder concentration (top-10 share)", "OK",
                       f"top-10 holders own {holders_pct:.1f}%"))
    elif holders_pct <= 50:
        checks.append(("Holder concentration (top-10 share)", "WATCH",
                       f"top-10 holders own {holders_pct:.1f}%"))
    else:
        checks.append(("Holder concentration (top-10 share)", "RISK",
                       f"top-10 holders own {holders_pct:.1f}% — concentrated"))

    # Supply cross-check: Solana RPC vs on-chain data.
    # Special case: the native SOL mint (wSOL) returns 0 from
    # getTokenSupply — the cross-check simply does not apply to it.
    rpc_amount = rpc_supply.get("ui_amount") if rpc_supply else None
    if rpc_amount is not None and float(rpc_amount) == 0:
        checks.append(("Supply cross-check (RPC vs on-chain)", "UNKNOWN",
                       "RPC returned 0 supply — getTokenSupply does not "
                       "apply to the native SOL mint"))
    elif rpc_supply and onchain:
        attrs = (onchain.get("data") or {}).get("attributes") or {}
        oc_supply = attrs.get("normalized_total_supply")
        rpc = rpc_supply.get("ui_amount")
        if oc_supply is not None and rpc is not None:
            diff = abs(float(oc_supply) - float(rpc)) / max(float(rpc), 1)
            if diff < 0.01:
                checks.append(("Supply cross-check (RPC vs on-chain)", "OK",
                               "Solana RPC supply matches on-chain data"))
            else:
                checks.append(("Supply cross-check (RPC vs on-chain)", "WATCH",
                               f"RPC {fmt_num(rpc)} vs on-chain "
                               f"{fmt_num(oc_supply)} — differ"))
        else:
            checks.append(("Supply cross-check (RPC vs on-chain)", "UNKNOWN",
                           "one side did not return a supply figure"))
    elif rpc_supply:
        checks.append(("Supply cross-check (RPC vs on-chain)", "OK",
                       "mint verified on Solana RPC "
                       f"(supply {fmt_num(rpc_supply.get('ui_amount'))}, "
                       f"{rpc_supply.get('decimals')} decimals)"))
    else:
        checks.append(("Supply cross-check (RPC vs on-chain)", "UNKNOWN",
                       "Solana RPC did not answer"))

    risks = sum(1 for _, r, _ in checks if r == "RISK")
    watches = sum(1 for _, r, _ in checks if r == "WATCH")
    oks = sum(1 for _, r, _ in checks if r == "OK")
    if oks == 0:
        # No check passed at all (e.g. every API call failed): calling
        # this "LOW risk" would be a lie. Say so plainly instead.
        verdict = "INSUFFICIENT DATA — too many checks unavailable to assess risk"
    elif risks == 0 and watches == 0:
        verdict = "LOW data risk — no red flags in the checks above"
    elif risks == 0:
        verdict = "MEDIUM data risk — some watch items, no red flags"
    elif risks == 1:
        verdict = "MEDIUM-HIGH data risk — 1 red flag, read it before deciding"
    else:
        verdict = "HIGH data risk — multiple red flags"
    return checks, verdict


def find_holders_pct(holders_data, info_data):
    """Best-effort extraction of a top-10 holder share from Analyst data.

    Returns a float percent or None. Never guesses — None means unknown.
    """
    for blob in (holders_data, info_data):
        if not isinstance(blob, dict):
            continue
        text = json.dumps(blob)
        # Some responses carry an explicit top-10 percentage field.
        for key in ("top_10_holder_percentage", "top10_percentage",
                    "top_10_percentage"):
            if key in blob:
                try:
                    return float(blob[key])
                except (TypeError, ValueError):
                    pass
        data = blob.get("data")
        # Real CoinGecko shape (verified 11 Dec 2026, JUP):
        # {"data": {"attributes": {"holders": [{"rank": 1, "percentage":
        # "24.776", ...}, ...]}} — sum the first 10 percentages.
        if isinstance(data, dict):
            attrs = data.get("attributes") or {}
            holders = attrs.get("holders")
            if isinstance(holders, list) and holders:
                pcts = []
                for item in holders[:10]:
                    if isinstance(item, dict):
                        try:
                            pcts.append(float(item.get("percentage")))
                        except (TypeError, ValueError):
                            pass
                if pcts:
                    return sum(pcts)
        if isinstance(data, list) and data:
            pcts = []
            for item in data[:10]:
                attrs = item.get("attributes") or {}
                for k in ("percentage", "percent", "share"):
                    if k in attrs:
                        try:
                            pcts.append(float(attrs[k]))
                        except (TypeError, ValueError):
                            pass
            if pcts:
                return sum(pcts)
    return None


# ---------------------------------------------------------------------------
# Step 4 — write the memo
# ---------------------------------------------------------------------------

def build_memo(token, market, detail, chart, onchain_pub, onchain_cg,
               info, holders_pct, rpc_supply, peers, peer_category,
               checks, verdict, sources, unavailable):
    """Build the Markdown memo. Every figure cites its source URL."""
    name = token["name"]
    symbol = token["symbol"]
    coin_id = token["coin_id"]
    mint = token["mint"]
    coin_url = (f"https://www.coingecko.com/en/coins/{coin_id}"
                if coin_id else "n/a")
    gt_url = (f"https://www.geckoterminal.com/solana/tokens/{mint}"
              if mint else "n/a")
    solscan_url = (f"https://solscan.io/token/{mint}" if mint else "n/a")

    md = token.get("market_cap_rank")
    lines = []
    lines.append(f"# Due-Diligence Memo: {name} ({symbol})")
    lines.append("")
    lines.append(f"Generated: {now_utc()}  |  Input: `{token['input']}`")
    lines.append(f"CoinGecko coin: [{coin_id or 'n/a'}]({coin_url})  |  "
                 f"Solana mint: `{mint or 'n/a'}`")
    lines.append(f"GeckoTerminal: [{gt_url}]({gt_url})  |  "
                 f"Solscan: [{solscan_url}]({solscan_url})")
    lines.append("")
    lines.append("> **Not financial advice.** This memo only reports what "
                 "public APIs returned at the time above. Every figure "
                 "below names its source — if a figure says “unavailable”, "
                 "the agent could not get it, it did not invent it.")
    lines.append("")
    lines.append("Market & Onchain Data Powered by CoinGecko API — "
                 "https://www.coingecko.com/en/api")
    lines.append("")

    # ---- key facts ----
    lines.append("## Key facts")
    lines.append("")
    lines.append("| Figure | Value | Source |")
    lines.append("|---|---|---|")
    price = market.get("current_price") if market else None
    if price is None and onchain_pub:
        attrs = (onchain_pub.get("data") or {}).get("attributes") or {}
        price = attrs.get("price_usd")
    lines.append(f"| Price (USD) | {fmt_price(price)} | [CoinGecko markets]({sources.get('market', coin_url)}) |")
    if market:
        lines.append(f"| Market cap | {fmt_usd(market.get('market_cap'))} | [CoinGecko markets]({sources.get('market', coin_url)}) |")
        lines.append(f"| 24h volume | {fmt_usd(market.get('total_volume'))} | [CoinGecko markets]({sources.get('market', coin_url)}) |")
        lines.append(f"| 24h change | {fmt_pct(market.get('price_change_percentage_24h'))} | [CoinGecko markets]({sources.get('market', coin_url)}) |")
        lines.append(f"| 7d change | {fmt_pct(market.get('price_change_percentage_7d_in_currency'))} | [CoinGecko markets]({sources.get('market', coin_url)}) |")
        lines.append(f"| Market-cap rank | #{market.get('market_cap_rank') or 'n/a'} | [CoinGecko markets]({sources.get('market', coin_url)}) |")
        lines.append(f"| Circulating supply | {fmt_num(market.get('circulating_supply'))} | [CoinGecko markets]({sources.get('market', coin_url)}) |")
    if onchain_pub:
        attrs = (onchain_pub.get("data") or {}).get("attributes") or {}
        lines.append(f"| On-chain price (DEX) | {fmt_price(attrs.get('price_usd'))} | [GeckoTerminal token]({sources.get('onchain_public', gt_url)}) |")
        lines.append(f"| Fully diluted valuation | {fmt_usd(attrs.get('fdv_usd'))} | [GeckoTerminal token]({sources.get('onchain_public', gt_url)}) |")
        liq_val, liq_label = onchain_liquidity(onchain_pub)
        lines.append(f"| DEX liquidity ({liq_label}) | {fmt_usd(liq_val)} | [GeckoTerminal token]({sources.get('onchain_public', gt_url)}) |")
        vol = (attrs.get("volume_usd") or {}).get("h24")
        lines.append(f"| DEX volume 24h | {fmt_usd(vol)} | [GeckoTerminal token]({sources.get('onchain_public', gt_url)}) |")
        lines.append(f"| On-chain total supply | {fmt_num(attrs.get('normalized_total_supply'))} | [GeckoTerminal token]({sources.get('onchain_public', gt_url)}) |")
    if rpc_supply and rpc_supply.get("ui_amount"):
        lines.append(f"| Supply verified on Solana RPC | {fmt_num(rpc_supply.get('ui_amount'))} ({rpc_supply.get('decimals')} decimals) | Solana RPC getTokenSupply |")
    elif rpc_supply:
        lines.append("| Supply on Solana RPC | getTokenSupply returns 0 for the native SOL mint — not applicable; use the on-chain total supply above | Solana RPC getTokenSupply |")
    if detail:
        cats = ", ".join(detail.get("categories") or []) or "n/a"
        lines.append(f"| Categories | {cats} | [CoinGecko coin page]({sources.get('detail', coin_url)}) |")
        desc = (detail.get("description") or {}).get("en", "").strip()
        if desc:
            first = desc.split(".")[0].strip()
            lines.append("")
            lines.append(f"**What it is (CoinGecko description):** {first}.")
    lines.append("")

    # ---- price history ----
    lines.append("## Price history — last 7 days")
    lines.append("")
    if chart:
        lines.append(f"- Start: {fmt_price(chart['start'])} → end: "
                     f"{fmt_price(chart['end'])} "
                     f"({fmt_pct(chart['change_pct'])} over 7 days, "
                     f"{chart['points']} price points).")
        lines.append(f"- High: {fmt_price(chart['high'])} — "
                     f"low: {fmt_price(chart['low'])}.")
        lines.append(f"- Source: [CoinGecko market_chart]({sources.get('chart', coin_url)})")
    else:
        lines.append("- Unavailable — CoinGecko market_chart did not return data.")
    lines.append("")

    # ---- liquidity & pools ----
    lines.append("## Liquidity & top Solana DEX pools")
    lines.append("")
    pools = []
    if onchain_pub:
        pools = (onchain_pub.get("included") or [])
    if pools:
        lines.append("| Pool | DEX | Reserve (USD) | Volume 24h (USD) | Price change 24h | Buys / sells 24h |")
        lines.append("|---|---|---|---|---|---|")
        for pool in pools[:5]:
            a = pool.get("attributes") or {}
            dex = ((pool.get("relationships") or {}).get("dex") or {}).get("data", {}).get("id", "n/a")
            vol = (a.get("volume_usd") or {}).get("h24")
            chg = (a.get("price_change_percentage") or {}).get("h24")
            tx = (a.get("transactions") or {}).get("h24") or {}
            lines.append(f"| {a.get('name', 'n/a')} | {dex} | "
                         f"{fmt_usd(a.get('reserve_in_usd'))} | {fmt_usd(vol)} | "
                         f"{fmt_pct(chg)} | {tx.get('buys', 'n/a')} / {tx.get('sells', 'n/a')} |")
        lines.append("")
        lines.append(f"Source: [GeckoTerminal top pools]({sources.get('onchain_public', gt_url)})")
        if symbol in ("SOL", "WSOL"):
            lines.append("")
            lines.append("Note: SOL is the quote currency in most Solana pools, "
                         "so the summed reserve above is very large — read it "
                         "as “deep across pools”, not as one pool's depth.")
    else:
        lines.append("- No top-pool data returned for this token.")
    lines.append("")

    # ---- holders & security ----
    lines.append("## Holder concentration & security flags")
    lines.append("")
    if holders_pct is not None:
        lines.append(f"- Top-10 holders own **{holders_pct:.1f}%** of supply. "
                     f"Source: CoinGecko /top_holders (Analyst key).")
    else:
        lines.append("- **Top-10 holder share: unavailable in public mode.** "
                     "CoinGecko's `/top_holders` endpoint needs the Analyst "
                     "key — without it the agent will not guess a number.")
    if info:
        attrs = ((info.get("data") or {}).get("attributes") or {})
        def _show(label, value):
            lines.append(f"- {label}: **{value}**")
        gt = attrs.get("gt_score")
        try:
            gt = f"{float(gt):.1f}"
        except (TypeError, ValueError):
            gt = gt if gt is not None else "n/a"
        _show("GT Score (CoinGecko trust score, 0–100)", gt)
        def _authority(field):
            v = attrs.get(field)
            return "none (revoked / not set)" if v in (None, False, "no", "none", "") else str(v)
        _show("Mint authority", _authority("mint_authority"))
        _show("Freeze authority", _authority("freeze_authority"))
        _show("Honeypot flag", attrs.get("is_honeypot", "n/a"))
        holders = attrs.get("holders")
        if isinstance(holders, dict):
            dist = holders.get("distribution_percentage") or {}
            _show("Holder count",
                  f"{fmt_num(holders.get('count'))} holders "
                  f"(top-10: {dist.get('top_10', 'n/a')}%, "
                  f"11–20: {dist.get('11_20', 'n/a')}%, "
                  f"rest: {dist.get('rest', 'n/a')}%)")
        else:
            _show("Holder count", holders if holders is not None else "n/a")
        _show("Developer holding",
              (f"{attrs.get('developer_holding_percentage')}%" if attrs.get(
                  "developer_holding_percentage") is not None else "n/a"))
        lines.append("  Source: CoinGecko /info (Analyst key).")
    else:
        lines.append("- **Mint / freeze authority & honeypot flags: unavailable "
                     "in public mode.** CoinGecko's `/info` endpoint returns "
                     "HTTP 401 without an API key (verified 11 Dec 2026). "
                     "With the Analyst key the agent tries it automatically.")
    lines.append("")

    # ---- comparables ----
    lines.append("## Same-category comparables")
    lines.append("")
    if peers:
        lines.append(f"Category used: **{peer_category}** "
                     f"(source: [CoinGecko markets]({sources.get('peers', coin_url)}))")
        lines.append("")
        lines.append("| Token | Price | Market cap | 24h change |")
        lines.append("|---|---|---|---|")
        for p in peers:
            lines.append(f"| {p.get('name')} ({p.get('symbol', '').upper()}) | "
                         f"{fmt_price(p.get('current_price'))} | "
                         f"{fmt_usd(p.get('market_cap'))} | "
                         f"{fmt_pct(p.get('price_change_percentage_24h'))} |")
    else:
        lines.append("- No comparables returned for this token's category.")
    lines.append("")

    # ---- Solana verification ----
    lines.append("## How Solana was used")
    lines.append("")
    lines.append("- Token identity is the **Solana mint address** "
                 f"(`{mint or 'n/a'}`) — every on-chain lookup below is on "
                 "network `solana`.")
    if rpc_supply and rpc_supply.get("ui_amount"):
        lines.append(f"- **Solana RPC (public, read-only)** `getTokenSupply` "
                     f"confirmed the mint exists on Solana mainnet: supply "
                     f"{fmt_num(rpc_supply.get('ui_amount'))}, "
                     f"{rpc_supply.get('decimals')} decimals.")
    elif rpc_supply:
        lines.append("- **Solana RPC (public, read-only)** `getTokenSupply` "
                     "answered for this mint, but returns 0 for the native "
                     "SOL mint — the supply cross-check does not apply here.")
    else:
        lines.append("- Solana RPC `getTokenSupply` did not answer — the mint "
                     "could not be verified on-chain in this run.")
    lines.append("- DEX liquidity and pools come from Solana DEXes "
                 "(Raydium / Orca / Meteora etc. as returned per pool).")
    lines.append("")

    # ---- verdict ----
    lines.append("## Verdict — checklist (not a buy/sell call)")
    lines.append("")
    lines.append(f"**{verdict}.**")
    lines.append("")
    for label, result, evidence in checks:
        lines.append(f"- [{result}] **{label}** — {evidence}")
    lines.append("")
    lines.append("Rules used (the agent's own, shown so you can disagree): "
                 "liquidity ≥ $1M = OK, $100K–$1M = WATCH, < $100K = RISK; "
                 "24h volume / market cap ≥ 5% = OK, 1–5% = WATCH, < 1% = RISK; "
                 "top-10 holders ≤ 30% = OK, 30–50% = WATCH, > 50% = RISK.")
    lines.append("")

    # ---- unavailable + sources ----
    if unavailable:
        lines.append("## What the agent could NOT get (and did not invent)")
        lines.append("")
        for item in unavailable:
            lines.append(f"- {item}")
        lines.append("")
    lines.append("## Sources (every API call this run)")
    lines.append("")
    for url, status in sources.get("calls", []):
        lines.append(f"- `{url}` → {status}")
    lines.append("")
    lines.append("---")
    lines.append("Market & Onchain Data Powered by CoinGecko API — "
                 "https://www.coingecko.com/en/api")
    lines.append("On-chain pool/token data via GeckoTerminal "
                 "(CoinGecko's on-chain API service) — "
                 "https://www.geckoterminal.com — and public Solana RPC.")
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="Token due-diligence agent for Solana tokens "
                    "(Long Tail hackathon, AI Agents track).")
    parser.add_argument("--token", required=True,
                        help="Ticker (SOL, JUP, BONK) or Solana mint address")
    parser.add_argument("--output", default="memo.md",
                        help="Where to write the memo (default: memo.md)")
    parser.add_argument("--days", type=int, default=7,
                        help="Price-history window in days (default: 7)")
    args = parser.parse_args()

    load_dotenv()
    client = ApiClient()
    print(f"Long Tail due-diligence agent — token: {args.token}")
    print(f"CoinGecko key: {'set (Analyst/pro mode)' if client.api_key else 'not set (public mode)'}")

    token = resolve_token(client, args.token)
    print(f"Resolved: {token['name']} ({token['symbol']}) "
          f"coin_id={token['coin_id']} mint={token['mint']}")
    if not token["mint"]:
        print("ERROR: no Solana mint address found for this token. "
              "This agent only covers Solana tokens.")
        sys.exit(2)

    sources = {}
    unavailable = []

    market, m_err, m_url = (None, None, None)
    detail, d_err, d_url = (None, None, None)
    chart, c_err, c_url = (None, None, None)
    if token["coin_id"]:
        print("  Fetching CoinGecko market data...")
        market, m_err, m_url = fetch_market(client, token["coin_id"])
        sources["market"] = m_url
        if m_err:
            unavailable.append(f"CoinGecko /coins/markets failed: {m_err}")
        print("  Fetching CoinGecko coin detail...")
        detail, d_err, d_url = fetch_coin_detail(client, token["coin_id"])
        sources["detail"] = d_url
        if d_err:
            unavailable.append(f"CoinGecko /coins detail failed: {d_err}")
        print(f"  Fetching {args.days}-day price history...")
        chart, c_err, c_url = fetch_chart(client, token["coin_id"], args.days)
        sources["chart"] = c_url
        if c_err:
            unavailable.append(f"CoinGecko market_chart failed: {c_err}")
    else:
        unavailable.append("No CoinGecko coin id — market/price-history "
                           "sections use on-chain data only.")

    print("  Fetching CoinGecko on-chain data (needs Analyst key)...")
    onchain_cg, info, holders_data, cg_notes = fetch_onchain_coingecko(
        client, token["mint"])
    unavailable.extend(cg_notes)

    print("  Fetching public on-chain data (GeckoTerminal, no key)...")
    onchain_pub, oc_err, oc_url = fetch_onchain_public(token["mint"])
    sources["onchain_public"] = oc_url
    client.calls.append((oc_url, "200" if onchain_pub else "failed"))
    if oc_err:
        unavailable.append(f"GeckoTerminal on-chain call failed: {oc_err}")
        onchain_pub = None

    print("  Verifying mint on Solana RPC (getTokenSupply)...")
    rpc_supply, rpc_err, rpc_url = fetch_solana_supply(token["mint"])
    client.calls.append((rpc_url + " [POST getTokenSupply]",
                         "200" if rpc_supply else "failed"))
    if rpc_err:
        unavailable.append(f"Solana RPC getTokenSupply failed: {rpc_err}")

    holders_pct = find_holders_pct(holders_data, info)

    print("  Fetching same-category comparables...")
    categories = (detail or {}).get("categories") or []
    peers, peer_category, peers_url = fetch_comparables(
        client, token["coin_id"], categories)
    if peers_url:
        sources["peers"] = peers_url

    checks, verdict = build_checks(market, onchain_pub or onchain_cg,
                                   rpc_supply, holders_pct)

    sources["calls"] = client.calls
    memo = build_memo(token, market, detail, chart, onchain_pub, onchain_cg,
                      info, holders_pct, rpc_supply, peers, peer_category,
                      checks, verdict, sources, unavailable)

    with open(args.output, "w", encoding="utf-8") as f:
        f.write(memo)

    print("")
    print(f"Token:  {token['name']} ({token['symbol']})")
    if market:
        print(f"Price:  {fmt_price(market.get('current_price'))} "
              f"({fmt_pct(market.get('price_change_percentage_24h'))} 24h)")
    print(f"Verdict: {verdict}")
    for label, result, evidence in checks:
        print(f"  [{result}] {label} — {evidence}")
    if unavailable:
        print(f"Unavailable in this run ({len(unavailable)}):")
        for item in unavailable:
            print(f"  - {item}")
    print(f"Memo written to: {args.output}")
    print("Not financial advice. Data: CoinGecko API / GeckoTerminal / Solana RPC.")


if __name__ == "__main__":
    main()
