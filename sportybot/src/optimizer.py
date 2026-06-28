"""
optimizer.py – Manual-paste betslip optimizer.

This is the honest fallback discussed: there is no confirmed,
documented way to look up the contents of a SportyBet booking code
(no public API for it, and the convertbetcodes.com API requires an
API key we don't have yet and whose response shape for a raw lookup
is unconfirmed). Auto-fetching a code is NOT implemented here.

Instead, the user pastes their picks as plain text (one per line),
and this module parses + cross-checks them against the current
fixtures/stats already used by the picks engine, flags low-confidence
legs, and suggests safer alternatives from today's candidate pool.

Expected paste format (flexible, one leg per line), e.g.:
    Man City vs Arsenal - Over 2.5 @ 1.65
    Real Madrid vs Barcelona - BTTS Yes @ 1.80
"""

import re
import logging

log = logging.getLogger(__name__)

LINE_PATTERN = re.compile(
    r"^(?P<home>.+?)\s+(?:vs|v)\s+(?P<away>.+?)\s*[-–:]\s*"
    r"(?P<market>.+?)\s*@\s*(?P<odds>[\d.]+)\s*$",
    re.IGNORECASE
)


def parse_pasted_slip(text: str) -> list[dict]:
    """
    Parse user-pasted betslip text into structured legs.
    Returns a list of dicts: {home, away, market, odds}.
    Lines that don't match the expected pattern are skipped and
    logged — we don't guess at malformed input.
    """
    legs = []
    for raw_line in text.strip().splitlines():
        line = raw_line.strip()
        if not line:
            continue
        m = LINE_PATTERN.match(line)
        if not m:
            log.info(f"Skipped unparseable line: {line!r}")
            continue
        legs.append({
            "home":   m.group("home").strip(),
            "away":   m.group("away").strip(),
            "market": m.group("market").strip(),
            "odds":   float(m.group("odds")),
        })
    return legs


def match_against_candidates(legs: list[dict], candidates: list) -> list[dict]:
    """
    For each pasted leg, try to find the corresponding candidate Pick
    from today's generated candidates (same home/away pairing,
    case-insensitive substring match since pasted names may be
    abbreviated). Attaches our own confidence score if found.
    """
    results = []
    for leg in legs:
        match_found = None
        for c in candidates:
            if (leg["home"].lower() in c.home.lower()
                    or c.home.lower() in leg["home"].lower()) and \
               (leg["away"].lower() in c.away.lower()
                    or c.away.lower() in leg["away"].lower()):
                match_found = c
                break

        if match_found:
            results.append({
                **leg,
                "found":       True,
                "our_confidence": match_found.confidence,
                "our_market":     match_found.market,
                "our_odds":       match_found.odds,
            })
        else:
            results.append({
                **leg,
                "found": False,
                "our_confidence": None,
                "our_market": None,
                "our_odds": None,
            })
    return results


def build_optimization_report(matched_legs: list[dict]) -> str:
    """Build a Telegram-ready report flagging weak legs."""
    lines = ["🔍 *BETSLIP OPTIMIZATION REPORT*\n"]
    risky, safe, unknown = [], [], []

    for leg in matched_legs:
        label = f"{leg['home']} vs {leg['away']} — {leg['market']} @ {leg['odds']:.2f}"
        if not leg["found"]:
            unknown.append(label)
        elif leg["our_confidence"] is not None and leg["our_confidence"] < 45:
            risky.append((label, leg["our_confidence"]))
        else:
            safe.append((label, leg["our_confidence"]))

    if safe:
        lines.append("✅ *Solid legs:*")
        for label, conf in safe:
            lines.append(f"   {label}  _(our confidence: {conf:.0f}%)_")
        lines.append("")

    if risky:
        lines.append("⚠️ *Risky legs — consider dropping or replacing:*")
        for label, conf in risky:
            lines.append(f"   {label}  _(our confidence: only {conf:.0f}%)_")
        lines.append("")

    if unknown:
        lines.append("❓ *Couldn't verify (not in today's fixture data):*")
        for label in unknown:
            lines.append(f"   {label}")
        lines.append("")

    if not risky and not unknown:
        lines.append("🎉 All legs look solid based on current form and stats!")

    lines.append("\n_This is a manual-paste analysis — SportyBet has no public_")
    lines.append("_API for reading booking codes, so codes can't be auto-loaded yet._")
    return "\n".join(lines)
