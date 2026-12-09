<!-- sell-kit:start -->
# Haggle Agent

[![CI](https://github.com/eliem08/haggle-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/eliem08/haggle-agent/actions/workflows/ci.yml)

> **An agent that negotiates the price for you.**

**Who it's for:** Shoppers, procurement teams and agentic-commerce apps.

**The problem:** Most prices are negotiable, but few people haggle, and the ones who do leave money on the table.

**What you get:** Four textbook concession strategies (Boulware, conceder, linear, tit-for-tat), target and walk-away rules, draft messages and a simulator to test tactics against different sellers.

## Quickstart

Customers receive a release archive with the wheel and the examples. Python 3.10+ and no other dependencies.

```bash
pip install haggle_agent-0.1.0-py3-none-any.whl
haggle-agent simulate --list 1200 --target 850 --walkaway 1000 --seller-reserve 900
haggle-agent tournament --list 1200 --target 850 --walkaway 1000
haggle-agent start --list 1200 --target 900 --walkaway 1000 --item "used e-bike" --reason "I can pick it up today" --session haggle-session.json
```

## Web app and API

Every command is also a JSON API endpoint and a browser form, served by the built-in web app.

```bash
haggle-agent-web --port 8000          # then open http://127.0.0.1:8000
haggle-agent-web keys create --label "first customer"   # prints an API key (stored hashed)
docker build -t haggle-agent . && docker run -p 8000:8000 -e API_KEYS=sk_... -v haggle-agent-data:/data haggle-agent
```

Every API call needs `Authorization: Bearer <key>` once any key exists; a server on a public address refuses to start without one. Calls are rate-limited per key (60/min, `--rate`) and metered: `haggle-agent-web usage` prints calls per key for billing.

Endpoints: `POST /api/simulate`, `POST /api/tournament`, `POST /api/start`, `POST /api/seller`, `POST /api/status`, plus `GET /healthz` and `GET /api/spec` (machine-readable field list).
Files are sent as `{"name": ..., "content": ...}`, folders as `{"files": [...]}` or a base64 zip.

## Deploy and sell

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/eliem08/haggle-agent)

`render.yaml` (one click, above) and `fly.toml` (`fly launch --copy-config`) both run the Dockerfile with a persistent `/data` volume and a `/healthz` check.
To sell self-serve, set four variables and point a Stripe webhook at `https://<your-host>/billing/webhook` (events `checkout.session.completed` and `customer.subscription.deleted`):

| Variable | Example |
|---|---|
| `STRIPE_SECRET_KEY` | `sk_live_...` |
| `STRIPE_WEBHOOK_SECRET` | `whsec_...` |
| `STRIPE_PRICES` | `team=price_123,business=price_456` |
| `PUBLIC_URL` | `https://haggle-agent.example.com` |
| `PLAN_QUOTAS` (optional) | `team=10000,business=250000` successful calls per key per month |

Buyers pick a plan on `/pricing`, pay on Stripe Checkout and see their API key once on the success page. Cancelling the subscription revokes the key. A selling server always requires a key.

## Pricing

Monthly plans start with a 14-day free trial. Prices in USD, billed monthly unless noted.

| Plan | Price | Includes |
|---|---|---|
| **Shopper** | $9 per month | Unlimited simulations; Four negotiation strategies; Strategy tournament |
| **Procurement** | $299 per month | Team seats; Target and walk-away rules; Hosted API |
| **API** | Custom (% of savings, contact sales) | Embed the strategy engine in your app; Pay only on savings |

To start a trial or buy a plan, [request access](https://github.com/eliem08/haggle-agent/issues/new?title=Haggle%20Agent%20trial&labels=sales).

Plan note: every plan runs the same software, and every API key unlocks all of it. Monthly call volumes are
enforced when `PLAN_QUOTAS` is set (see Deploy and sell); seat and agent limits are licence terms the code does
not enforce. Support, SLA and done-for-you items are services.

## Licence

Proprietary. Copyright (c) 2026 eliem08. All rights reserved. Use requires a paid plan or an active trial; see [LICENSE](LICENSE).
<!-- sell-kit:end -->

## What it does

- **Buyer brief**: list price, target, walk-away (hidden max), deadline in rounds,
  leverage facts (competitor quotes, timing, volume, loyalty)
- **Concession strategies** (time-dependent, from the negotiation literature):
  - `boulware` — concede slowly, hold firm until the deadline
  - `linear`, `conceder` — concede early
  - `tit_for_tat` — mirror the seller's last concession
- **Anchoring**: opening offer from target and list price, never above walk-away
- **Acceptance rule**: accept when the seller's ask ≤ what we'd offer next round
  (AC-next), or ≤ target
- **Message generation**: offers wrapped in a justification drawn from leverage facts
- **Seller simulator** with a hidden reserve price and its own strategy, for backtesting:
  `simulate()` reports deal / no-deal, final price, savings vs. list, rounds
- **Tournament**: run every buyer strategy against every seller type and rank them

## Quickstart

```bash
pip install -e .
haggle-agent simulate --list 1200 --target 850 --walkaway 1000 --seller-reserve 900 --strategy boulware
haggle-agent tournament --list 1200 --target 850 --walkaway 1000
```

## Live assistant: negotiate a real deal

```bash
haggle-agent start --list 1200 --target 900 --walkaway 1000 --item "used e-bike" --reason "I can pick it up today"
haggle-agent seller "Lowest I can do is $1,100, it's barely used. Paid 1,800 new"
#   read: seller asks $1,100 (use --price if that's wrong)
#   send this: I understand. I can come up to $800; I can pick it up today.
haggle-agent seller "1000 final, take it or leave it"     # within your walk-away: Deal
haggle-agent status
```

- **You stay in the conversation:** paste each seller message, send the suggested reply yourself. Nothing is
  sent for you.
- **Reading the price:** amounts next to words like "do", "take" or "lowest" count; amounts next to "paid",
  "new" or "retail" are ignored. The reply always says which amount it read, and `--price` corrects it.
- **Closing:** "deal" or "works for me" closes at your last offer. "final" or "firm" accepts if it is within your
  walk-away price, otherwise sends a polite no that leaves your offer standing. Anything at or under your
  target is taken at once.
- **Honest by default:** replies quote only the reasons you give with `--reason`. The simulator's sample lines,
  such as "a competitor quoted me lower", are never used in live mode.
- Offers move in even steps (`linear`) rounded to amounts a person would say, never backwards and never above
  your walk-away price.
- **Where the seller will stop:** after three asks it estimates the seller's floor from how fast their drops
  shrink (drops of $50 then $25 point to about $25 more). It says whether that is within your walk-away price,
  so you know whether holding out is worth it. No estimate is shown while the drops are not shrinking.
- **Not yet used in a real negotiation.**

## Roadmap

- Channels: email (pairs with agent-telco for SMS), marketplace chat, live seller bots
- Learned seller models across many negotiations (the live floor estimate uses this one only)
- Guardrails: never misrepresent facts; every leverage claim must be verifiable

## Development

Zero runtime dependencies; Python 3.10+.

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
python -m unittest discover -s tests -t .           # unit + CLI smoke tests
ruff check . && ruff format --check .               # lint + format
```

```
haggle_agent/core.py       domain logic (pure, importable, fully tested)
haggle_agent/__main__.py   CLI (`haggle-agent ...` / `python -m haggle_agent ...`)
tests/                unit tests + generated CLI smoke tests
```

CI runs lint and tests on Ubuntu and Windows across Python 3.10, 3.12 and 3.13.
Design, data model, trade-offs and production path: **[ARCHITECTURE.md](ARCHITECTURE.md)**.

Part of the [agent-economy](https://github.com/eliem08/agent-economy) portfolio (idea #37).
