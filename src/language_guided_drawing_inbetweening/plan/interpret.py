"""Rule-based reading of an English instruction into a motion plan.

A transparent first interpreter: it finds known phrases, keeps the order in which they are
meant ("before"/"after" included) and says which parts it did not read. It only ever proposes
actions from the controlled vocabulary; the validator and the user decide.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .schema import MAX_EVENTS, MotionPlan, PlanEvent, PlanSource
from .vocabulary import ACTIONS

_PHRASES: tuple[tuple[str, str], ...] = (
    ("step_up", r"(?:steps?|climbs?|gets?) (?:up|on(?:to)?)(?: (?:the|a) (?:box|step|block))?"),
    ("step_back", r"(?:(?:steps?|moves?|walks?|goes) (?:back(?:wards?)?)|takes? a step back)"),
    ("hop_forward", r"(?:hops?|jumps?|leaps?)(?: (?:forward|ahead))?"),
    ("walk_forward", r"(?:walks?|goes|moves?|steps?) (?:forward|ahead|in)|walks?"),
    ("crouch", r"(?:crouch(?:es)?|squats?|ducks?)(?: down)?"),
    ("bow", r"bows?(?: down)?|bends? (?:forward|over|down)|leans? forward"),
    ("look_up", r"(?:looks?|glances?) up|(?:raises?|lifts?) (?:the|his|her|their) (?:head|chin)"),
    (
        "head_down",
        r"looks? down|(?:lowers?|drops?|hangs?) (?:the|his|her|their) (?:head|chin)"
        r"|(?:the |his |her |their )?head (?:drops|falls|goes down)",
    ),
    (
        "arms_forward",
        r"(?:reach(?:es)?|stretch(?:es)?)(?: (?:the|his|her|their|both) (?:arms|hands))?"
        r"(?: (?:forward|out|ahead))?"
        r"|opens? (?:the|his|her|their) arms|(?:the |both )?arms reach forward",
    ),
    (
        "arms_up",
        r"(?:raises?|lifts?|throws?|puts?) (?:(?:the|his|her|their|both) )?(?:arms?|hands?)"
        r"(?: up)?|(?:the |both )?arms go up|cheers?|celebrates?",
    ),
    ("point_ahead", r"points?(?: (?:ahead|forward|at \w+))?"),
)
_PATTERNS = tuple((action, re.compile(rf"\b(?:{p})\b")) for action, p in _PHRASES)
_FILLER = re.compile(
    r"\b(?:and|then|first|next|finally|last|after|before|that|the|a|an|he|she|they|it|him|her"
    r"|his|their|character|person|figure|slowly|quickly|while|at|end|to|in|with|just|please"
    r"|afterwards|lastly|second|third|now|again|up|down|forward|ahead)\b"
)


_ING = re.compile(
    r"\b(walk|bow|look|jump|point|crouch|reach|lift|lower|bend|lean|glanc|rais|mov|stretch|climb"
    r"|step|hop|drop|squat|duck|open|throw|cheer)(?:p|t)?ing\b"
)
_E_FINAL = {"glanc": "glance", "rais": "raise", "mov": "move"}


@dataclass(frozen=True)
class Interpretation:
    plan: MotionPlan | None
    reason: str = ""
    unread: list[str] = field(default_factory=list)


def interpret(text: str) -> Interpretation:
    lowered = re.sub(r"\s+", " ", text.lower())
    lowered = _ING.sub(lambda m: _E_FINAL.get(m[1], m[1]), lowered)
    taken = [False] * len(lowered)
    found: list[tuple[int, int, str]] = []
    for action, pattern in _PATTERNS:
        for match in pattern.finditer(lowered):
            if not any(taken[match.start() : match.end()]):
                taken[match.start() : match.end()] = [True] * (match.end() - match.start())
                found.append((match.start(), match.end(), action))
    found.sort()
    rest = "".join(" | " if used else c for c, used in zip(lowered, taken, strict=True))
    unread = []
    for part in re.split(r"[|.,;!?]", rest):
        left = " ".join(_FILLER.sub(" ", part).split())
        if left and left not in unread:
            unread.append(left)
    if re.search(r"\b(?:not|never|without|don't|doesn't)\b", lowered):
        return Interpretation(
            None, "Say what should happen; instructions with a negation are not read.", unread
        )

    # Within a sentence, "A before B" keeps its order and "A after B" swaps; a leading
    # "Before A, B" or "After A, B" does the opposite of its plain reading order.
    order: list[str] = []
    for start, end in _sentences(lowered):
        actions = [f for f in found if start <= f[0] < end]
        names = [f[2] for f in actions]
        if len(actions) >= 2:
            for k in range(len(actions) - 1):
                between = lowered[actions[k][1] : actions[k + 1][0]]
                if re.search(r"\bafter(?! that|wards)", between):
                    names[k], names[k + 1] = names[k + 1], names[k]
            if re.match(r"\s*before\b", lowered[start : actions[0][0]]):
                names[0], names[1] = names[1], names[0]
        order += names
    if not order:
        return Interpretation(None, "No known motion was found in this instruction.", unread)
    if len(order) > MAX_EVENTS:
        return Interpretation(
            None, f"A plan holds at most {MAX_EVENTS} motions; this has {len(order)}.", unread
        )
    events = tuple(
        PlanEvent(order=n, action=action, region=ACTIONS[action].region)
        for n, action in enumerate(order, start=1)
    )
    return Interpretation(MotionPlan(source=PlanSource.USER, events=events), "", unread)


def _sentences(text: str) -> list[tuple[int, int]]:
    spans, start = [], 0
    for match in re.finditer(r"[.;!?]", text):
        spans.append((start, match.end()))
        start = match.end()
    spans.append((start, len(text)))
    return spans
