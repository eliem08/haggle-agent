"""Live assistant: negotiate a real deal by pasting the seller's messages and sending back the suggested reply.

    haggle-agent start --list 1200 --target 900 --walkaway 1000 --item "used e-bike" --reason "I can pick up today"
    haggle-agent seller "Lowest I can do is $1,100, it's barely used"     # -> next offer and a reply to send
    haggle-agent seller "ok, 1050 and it's yours"
    haggle-agent status

The seller's price is read from their message: amounts next to words like "do", "take", "for" or "lowest" win,
otherwise the last amount in the message. The reply always says which amount it read, and `--price` overrides
it. Agreement ("deal", "works for me") closes at our last offer; "final" or "firm" ends the haggling: accepted if
within the walk-away price, otherwise a polite no.

Replies only use the reasons you give with `--reason`. The simulator's sample leverage lines ("a competitor quoted
me lower") are never sent to a real person, because they may not be true.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import asdict, dataclass, field

from .core import STRATEGIES, Brief, Buyer

AMOUNT = re.compile(r"(?<![\w.])([$€£]\s?)?(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d{1,2}))?\s*(k\b)?", re.I)
CUE = re.compile(
    r"\b(do|take|accept|for|at|price|asking|offer|best|lowest|final|firm|meet|counter|how about)\b"
    r"(?:\W+(?:is|it|for|at|me|you|would|be|go|then))*\W*$",
    re.I,
)
PAST = re.compile(r"\b(paid|new|retail|was|originally|msrp|bought|worth|valued?)\b", re.I)
AGREE = re.compile(
    r"\b(deal|agreed|accept(ed)?|it'?s yours|works for me|sounds good|you got it|ok(ay)?,? (let'?s|sure|fine)|sold)\b",
    re.I,
)
REFUSE = re.compile(r"\b(no deal|not interested|can'?t go (any )?lower|won'?t go (any )?lower)\b", re.I)
FINAL = re.compile(r"\b(final|firm|last offer|take it or leave it|non[- ]?negotiable)\b", re.I)


@dataclass
class Session:
    list_price: float
    target: float
    walkaway: float
    rounds: int = 6
    strategy: str = "linear"
    item: str = ""
    reasons: list = field(default_factory=list)
    offers: list = field(default_factory=list)
    asks: list = field(default_factory=list)
    history: list = field(default_factory=list)
    outcome: str = "open"
    price: float | None = None

    def brief(self) -> Brief:
        return Brief(self.list_price, self.target, self.walkaway, self.rounds, list(self.reasons))


def read_price(text: str, low: float, high: float) -> float | None:
    """The seller's asking price in their message, or None. Amounts outside [low, high] are ignored."""
    found = []
    for m in AMOUNT.finditer(text):
        v = float(m.group(2).replace(",", "") + (f".{m.group(3)}" if m.group(3) else ""))
        if m.group(4):
            v *= 1000
        if not low <= v <= high:
            continue
        before, after = text[max(0, m.start() - 30) : m.start()], text[m.end() : m.end() + 12]
        if PAST.search(before[-15:]) or PAST.search(after):
            continue  # "paid 1,800 new" is history, not the asking price
        found.append((bool(CUE.search(before)), v))
    if not found:
        return None
    cued = [f for f in found if f[0]]
    return (cued[-1] if cued else found[-1])[1]


def nice(v: float, floor: float, cap: float) -> float:
    """Round an offer down to an amount a person would say ($5 steps under $500, $10 under $5,000, then $50),
    never below our previous offer and never above the walk-away price."""
    step = 1 if v < 50 else 5 if v < 500 else 10 if v < 5000 else 50
    return float(min(cap, max(floor, (v // step) * step)))


def _money(v: float) -> str:
    return f"${v:,.0f}" if v == int(v) else f"${v:,.2f}"


def _reason(s: Session, rnd: int) -> str:
    return s.reasons[rnd % len(s.reasons)] if s.reasons else "it's at the top of my budget"


def start(s: Session) -> str:
    s.brief()  # validates the prices
    if s.strategy not in STRATEGIES:
        raise ValueError(f"strategy must be one of {sorted(STRATEGIES)}")
    buyer = Buyer(s.brief(), s.strategy)
    price = nice(buyer.offer(0, []), 0, s.walkaway)
    s.offers = [price]
    what = f" in the {s.item}" if s.item else ""
    reply = f"Hi! I'm interested{what}. I'd like to offer {_money(price)}: {_reason(s, 0)}."
    s.history.append(["us", price, reply])
    return reply


def seller_says(s: Session, text: str, price: float | None = None) -> tuple[str, str]:
    """(what we read, the reply to send). Updates the session."""
    if s.outcome != "open":
        raise ValueError(f"this negotiation is already closed ({s.outcome}); start a new one")
    rnd = len(s.offers)
    last = s.offers[-1]
    ask = price if price is not None else read_price(text, s.target * 0.3, s.list_price * 2)
    s.history.append(["seller", ask, text])
    agrees = AGREE.search(text) and not REFUSE.search(text) and (ask is None or ask <= last)
    if agrees:
        s.outcome, s.price = "deal", last
        return f"read: the seller agreed to {_money(last)}", f"Great, {_money(last)} it is. When can I pick it up?"
    if ask is None:
        raise ValueError("no asking price found in the message; run it again with --price AMOUNT")
    read = f"read: seller asks {_money(ask)}" + ("" if price is not None else " (use --price if that's wrong)")
    s.asks.append(ask)
    buyer = Buyer(s.brief(), s.strategy)
    buyer.offers = list(s.offers)
    final = bool(FINAL.search(text)) or rnd >= s.rounds
    if ask <= s.target or (final and ask <= s.walkaway) or (ask <= s.walkaway and buyer.accepts(ask, rnd - 1, s.asks)):
        s.outcome, s.price = "deal", ask
        reply = f"{_money(ask)} works for me. Deal. When can I pick it up?"
    elif final or rnd >= s.rounds:
        s.outcome = "walked away"
        reply = (
            f"Thanks for your time. {_money(ask)} is more than I can spend, so I'll pass. If anything changes, "
            f"my offer of {_money(last)} stands."
        )
    else:
        nxt = nice(buyer.offer(rnd, s.asks), s.offers[-1], s.walkaway)
        s.offers.append(nxt)
        if rnd >= s.rounds - 1 or nxt >= s.walkaway:
            reply = f"The most I can do is {_money(nxt)}: {_reason(s, rnd)}. If that works, I'm ready today."
        else:
            reply = f"I understand. I can come up to {_money(nxt)}; {_reason(s, rnd)}."
    s.history.append(["us", s.price if s.outcome == "deal" else s.offers[-1], reply])
    return read, reply


def likely_floor(asks: list[float]) -> float | None:
    """Where the seller's price is heading, from how fast their concessions shrink.

    Sellers usually give less each round. If the drops shrink by a steady ratio r, the remaining drops add up to
    last_drop * r / (1 - r), so the price levels out near last_ask minus that. Needs three asks (two drops); returns
    None when the seller has not moved or the drops are not shrinking (no floor in sight yet)."""
    asks = [a for a in asks if a is not None]
    if len(asks) < 3:
        return None
    drops = [asks[i] - asks[i + 1] for i in range(len(asks) - 1)]
    if drops[-1] <= 0:
        return round(asks[-1], 2)  # they stopped moving: this is the floor for now
    if drops[-2] <= 0 or drops[-1] >= drops[-2]:
        return None
    r = drops[-1] / drops[-2]
    return round(asks[-1] - drops[-1] * r / (1 - r), 2)


def load(path: str) -> Session:
    with open(path, encoding="utf-8") as fh:
        doc = json.load(fh)
    if not isinstance(doc, dict) or "walkaway" not in doc:
        raise ValueError(f"{path}: not a haggle-agent session")
    return Session(**doc)


def save(s: Session, path: str) -> None:
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(asdict(s), fh, indent=2)
    os.replace(tmp, path)
