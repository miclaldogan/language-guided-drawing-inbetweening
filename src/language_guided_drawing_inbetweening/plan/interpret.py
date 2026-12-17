"""Rule-based reading of an English instruction into a motion plan.

A transparent interpreter: it reduces verbs to their base form, looks for the motions of the
controlled vocabulary clause by clause, puts them in the order in which they are meant
("before", "after", "but first" included) and says which parts it did not read. It only ever
proposes actions from the vocabulary; the validator and the user decide. How often it is right
is measured by ``scripts/evaluation/evaluate_language.py``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import lru_cache

from .schema import MAX_EVENTS, MotionPlan, PlanEvent, PlanSource
from .vocabulary import ACTIONS

# Verbs that can carry a motion. Regular forms are generated; irregular ones are listed.
_VERBS = """advance amble back bend bound bow bring celebrate cheer clamber climb creep crouch dip
drop droop duck edge extend fall flinch fling fold gaze glance get go hang hinge hold hop hunker
jump leap lean let lift look lower lunge march mount move offer open peek peer point pounce proceed
push put raise reach recoil retreat rise saunter scoot shoot shuffle sink skip slide sneak spring
squat stagger stare step stick stretch stride stroll stumble surrender swing take throw thrust tilt
tip tiptoe trudge vault walk wander withdraw""".split()
_IRREGULAR = {
    "bend": "bent", "bring": "brought", "creep": "crept", "fall": "fell fallen", "fling": "flung",
    "get": "got gotten", "go": "went gone goes", "hang": "hung", "hold": "held", "leap": "leapt",
    "rise": "rose risen", "shoot": "shot", "sink": "sank sunk", "spring": "sprang sprung",
    "stick": "stuck", "stride": "strode", "swing": "swung", "take": "took taken",
    "throw": "threw thrown", "withdraw": "withdrew withdrawn",
}  # fmt: skip
_DOUBLED = {"dip", "drop", "get", "hop", "let", "put", "skip", "squat", "step", "tip"}


def _forms(verb: str) -> list[str]:
    stem = verb + verb[-1] if verb in _DOUBLED else verb.removesuffix("e")
    third = verb + ("es" if re.search(r"(?:s|x|z|ch|sh|o)$", verb) else "s")
    return [verb, verb + "s", third, stem + "ed", stem + "ing", *_IRREGULAR.get(verb, "").split()]


_LEMMA = {form: verb for verb in _VERBS for form in _forms(verb)}
_LEMMA |= {"heads": "heads", "hopes": "hopes"}  # not verbs of this list
_KNOWN = sorted(
    {w for w in _LEMMA if len(w) > 5}
    | {"forward", "forwards", "before", "backward", "backwards", "towards", "upwards"}
)
# Ordinary words one letter away from a known one.
_NOT_TYPOS = set(
    "stopped stopping locking leading boxing paints prints lovers cheery sticky golden folder"
    " bounce sliced holder leaning lifted hanged pushes pointy pointed".split()
) - set(_LEMMA)
_COUNT = r"(?:an?|one|two|three|four|few|some|several|another|single|big|small|little|half|slow|quick|long|short|more|tiny|careful|giant|huge|heavy|cautious)"  # noqa: E501
_PLATFORM = r"(?:box|block|platform|podium|stage|crate|stool|rock|ledge|curb|kerb|stairs?|staircase|bench|pedestal|stone|chair|plinth|pace)"  # noqa: E501
_UP = r"(?:up|upwards?|high|overhead|air|sky|skies|heavens?|above|over|ceiling|victory|surrender|triumph)"  # noqa: E501
_OUT = r"(?:forwards?|front|out|outwards?|ahead|towards?|straight|before)"
_ARMS = r"\b(?:arms|hands)\b"
_ONE_ARM = r"\b(?:right|left|one|index|an|single|his|her|their|its|the|your|my|a) (?:\w+ )?(?:arm|hand|finger)\b"  # noqa: E501
_SEE = r"\b(?:look|gaze|glance|stare|peer|peek)\b"
_HEAD = r"\b(?:head|chin|eyes?|face|gaze)\b"

# Tried in this order on one short stretch of text (one verb and what belongs to it).
_RULES: tuple[tuple[str, re.Pattern[str]], ...] = tuple(
    (action, re.compile(pattern))
    for action, pattern in (
        ("head_down", rf"\b(?:look|gaze|glance|stare|peer|peek)\b.*\b(?:down|downwards?|floor|ground|feet|shoes|toes)\b"  # noqa: E501
                      rf"|\b(?:lower|drop|hang|bow|sink|dip|bend|droop|duck|fall|let)\b.*{_HEAD}"
                      rf"|\b(?:tilt|tip|put|bring|push)\b.*{_HEAD}.*\b(?:down|low|chest)\b"
                      rf"|\b(?:head|chin)\b.*\b(?:drop|fall|hang|sink|lower|droop|dip|down|low)\b"),
        ("look_up", rf"{_SEE}.*\b(?:up|upwards?|sky|skies|ceiling|above|overhead|stars?|moon|clouds?)\b"  # noqa: E501
                    rf"|\b(?:raise|lift)\b(?!.*\b(?:arms?|hands?)\b).*{_HEAD}"
                    rf"|\b(?:tilt|tip|bring|put|turn)\b.*{_HEAD}.*\b(?:up|upwards?|back|sky)\b"
                    rf"|{_HEAD}.*\b(?:up|upwards?|rise)\b"),
        ("point_ahead", rf"\bpoint\b|\bfinger\b"
                        rf"|\b(?:stretch|extend|reach|hold|thrust|stick|put|push|raise|lift)\b.*{_ONE_ARM}.*\b{_OUT}\b"  # noqa: E501
                        rf"|\b(?:stretch|extend|thrust|stick)\b.*{_ONE_ARM}"),
        ("arms_up", rf"\b(?:raise|lift|throw|put|fling|hold|stretch|reach|bring|extend|shoot|swing|thrust|push|stick)\b.*{_ARMS}.*\b{_UP}\b"  # noqa: E501
                    rf"|\b(?:raise|lift|throw|fling)\b(?!.*\b(?:{_OUT})\b).*\b(?:arms?|hands?)\b"
                    rf"|\b(?:raise|lift|throw|fling)\b.*\b{_UP}\b.*{_ARMS}|\bput up\b.*{_ARMS}"
                    rf"|{_ARMS}.*\b(?:{_UP}|rise)\b|\breach (?:up|for the (?:sky|stars|ceiling))\b"
                    rf"|\b(?:cheer|celebrate|surrender)\b"),
        ("arms_forward", rf"\b(?:stretch|extend|offer|open|reach)\b.*\b(?:arms|hands)\b"
                         rf"|\b(?:hold|put|raise|lift|push|thrust|stick|bring|throw|swing)\b.*{_ARMS}.*\b{_OUT}\b"  # noqa: E501
                         rf"|\b(?:hold|put|push|stick|thrust)\b.*\b{_OUT}\b.*{_ARMS}"
                         rf"|\breach (?:\w+ )?(?:out|forwards?|ahead|towards?|for)\b"
                         rf"|{_ARMS}.*\b{_OUT}\b"),
        ("step_up", rf"\b(?:step|climb|get|jump|hop|leap|walk|go|clamber|move)\b.*\b(?:on|onto|upon|atop|top of)\b.*\b{_PLATFORM}\b"  # noqa: E501
                    rf"|\b(?:climb|mount|clamber)\b|\bstep (?:\w+ly )?up\b"),
        ("step_back", r"\b(?:step|move|walk|go|stumble|stagger|shuffle|scoot|slide|edge|take|fall|lean|get|creep)\b.*\b(?:back|backwards?)\b"  # noqa: E501
                      r"|\b(?:step|move|edge|shuffle) (?:\w+ )?away\b"
                      r"|\b(?:retreat|recoil|flinch|withdraw)\b"),
        ("crouch", r"\b(?:crouch|squat|duck|hunker)\b|\b(?:sink|drop|get|go|lower)\b.*\blow\b"
                   r"|\bsink\b.*\bdown\b|\blower (?:him|her|them|it|your|my)sel(?:f|ves)\b"
                   r"|\bbend\b.*\bknees\b"),
        ("hop_forward", r"\b(?:hop|jump|leap|spring|bound|skip|vault|pounce|lunge)\b"
                        r"(?!.*\bback(?:wards?)?\b)"),
        ("bow", r"\bbow\b|\b(?:bend|lean|fold|hinge|tilt|tip)\b.*\b(?:forwards?|over|down|waist|hips?)\b"),  # noqa: E501
        ("walk_forward", r"\b(?:walk|march|stroll|stride|advance|tiptoe|trudge|wander|amble|saunter|proceed)\b"  # noqa: E501
                         r"|\b(?:go|move|step|shuffle|creep|sneak|edge|take|stagger|stumble|heads?)\b.*\b(?:forwards?|ahead|in|towards?|to|closer|across|onwards?)\b"),  # noqa: E501
    )
)  # fmt: skip
_FILLER = set(
    """a about ahead all also am an and are as at away back be been both but by did do does down end
    finally first for forward forwards from had has have he head her him his i in into is it its
    just last lastly make my me next now of off on once one onto or our out over pace please second
    she slowly so some start starts step steps that the their them then there they third this to
    toward towards two up very was we were when which while will with you your arms arm hands hand
    character person figure again afterwards quickly after before begins""".split()
) | set(_LEMMA)

_BACK_OFF = re.compile(
    rf"(?<!\w)(?<!step )(?<!look )(?<!go )(?<!move )(?<!walk )back (?=away|up\b|off|{_COUNT} pace)"
)
_NEGATION = re.compile(r"\b(?:not|never|cannot|neither|nor|refuses?|no longer)\b")
_STOP = r"(?=[,.;!?]|\b(?:and|then|before|after)\b|$)"
_ASIDES = (
    re.compile(rf"\b(?:without|instead of)\b.*?{_STOP}"),
    # A pose that is held is not a new motion: "still pointing", "while you keep looking up".
    re.compile(
        r"(?:\b(?:while|as)\b (?:\w+ )?)?\b(?:still|keep|keeps|keeping|kept|stay|stays|staying"
        rf"|remain|remains|remaining|continue|continues|continuing)\b.*?{_STOP}"
    ),
    re.compile(r"\bfrom (?:the|a|that|this|his|her|their|your) (?:crouch|bow|squat)\b"),
)
_BREAK = re.compile(r"[,;:]|\b(?:and|then|but|while|before|after|once|until|as|when|finally)\b")
_LATER = re.compile(r"\b(?:before|prior to)\b(?! that\b)")
_EARLIER = re.compile(
    r"\b(?:after|once|as soon as|when|following|preceded by)\b(?! (?:that|this|which)\b)"
)
_FIRST = re.compile(r"\b(?:but|though|although) (?:\w+ )?(?:first|before that)\b|\bbefore that\b")
_FIRST_AT_END = re.compile(r"\bbut\b.*\bfirst\s*$")


@dataclass(frozen=True)
class Interpretation:
    plan: MotionPlan | None
    reason: str = ""
    unread: list[str] = field(default_factory=list)


@lru_cache(maxsize=4096)
def _word(word: str) -> str:
    """Base form of a verb; a word one slip away from a known one is read as that one."""
    if word in _LEMMA:
        return _LEMMA[word]
    if len(word) > 5 and word not in _NOT_TYPOS and word not in _KNOWN:
        near = [k for k in _KNOWN if k[0] == word[0] and _one_slip(word, k)]
        if near:
            return _LEMMA.get(near[0], near[0])
    return word


def _one_slip(a: str, b: str) -> bool:
    """One letter added, missing, wrong, or two neighbours swapped."""
    if abs(len(a) - len(b)) > 1:
        return False
    i = 0
    while i < min(len(a), len(b)) and a[i] == b[i]:
        i += 1
    if len(a) == len(b):
        return a[i + 1 :] == b[i + 1 :] or (
            a[i : i + 2] == b[i : i + 2][::-1] and a[i + 2 :] == b[i + 2 :]
        )  # noqa: E501
    longer, shorter = (a, b) if len(a) > len(b) else (b, a)
    return longer[i + 1 :] == shorter[i:]


def _simplify(text: str) -> str:
    text = text.lower().replace("’", "'")
    text = re.sub(r"\bcan't\b", "cannot", text)
    text = re.sub(r"n't\b", " not", text)
    text = re.sub(r"'(?:s|re|ll|m|ve|d)\b", "", text)
    text = re.sub(r"[^\w\s,.;:!?-]", " ", text)
    text = re.sub(r"(?<=\w)-(?=\w)|\s-+\s", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"\b[a-z]+\b", lambda m: _word(m[0]), text)
    # "two steps forward" and "onto the step": here a step is a thing, not a motion.
    text = re.sub(rf"\b({_COUNT}|the) step\b", r"\1 pace", text)
    text = re.sub(r"\b(the|an?) (duck|spring|march|bound|skip)\b(?= \w)", r"\1 \2_", text)
    # "backs away", "back up one step": the verb, not the direction in "step back".
    return _BACK_OFF.sub("retreat ", text)


def _action(text: str) -> tuple[str, int] | None:
    for action, pattern in _RULES:
        match = pattern.search(text)
        if match:
            return action, match.end()
    return None


_VERB_AT = re.compile(rf"\b(?:{'|'.join(_VERBS)})\b")


def _read_clause(clause: str) -> tuple[list[tuple[int, str]], str]:
    """Motions in one clause with their positions, and the words left over."""
    starts = [m.start() for m in _VERB_AT.finditer(clause)]
    bounds = [0, *starts[1:], len(clause)] if starts else [0, len(clause)]
    pieces = [(a, clause[a:b]) for a, b in zip(bounds, bounds[1:], strict=False)]
    found: list[tuple[int, str]] = []
    left: list[str] = []
    skip = False
    for n, (at, piece) in enumerate(pieces):
        if skip:
            skip = False
            continue
        # "walks in with his arms down": what comes after "with" describes, it does not move.
        main = piece.split(" with ")[0]
        hit = _action(main) or _action(piece)
        joined = piece + pieces[n + 1][1] if n + 1 < len(pieces) else ""
        if joined and (both := _action(joined)) and both != hit:
            alone = _action(pieces[n + 1][1])
            # "let your head | drop", "take a | bow": two verbs, one motion.
            if hit is None and (alone is None or alone[0] != both[0] or n == 0):
                hit, piece, skip = both, joined, True
        if hit:
            found.append((at, hit[0]))
            left += piece[hit[1] :].split()
        else:
            left += piece.split()
    return found, " ".join(w for w in left if w not in _FILLER and not w.isdigit())


def _in_time(sentence: str, found: list[tuple[int, str]]) -> list[str]:
    """The motions of one sentence in the order in which they happen."""
    order = [action for _, action in found]
    at = dict((action, position) for position, action in reversed(found))

    def move(actions: list[str], before: list[str]) -> None:
        rest = [a for a in order if a not in actions]
        place = min((rest.index(b) for b in before if b in rest), default=len(rest))
        order[:] = rest[:place] + actions + rest[place:]

    for pattern, later in ((_LATER, True), (_EARLIER, False)):
        for match in pattern.finditer(sentence):
            p = match.start()
            head = sentence[:p].rstrip()
            leading = not head or re.search(r"(?:,|\b(?:and|then|but|only|right|just))$", head)
            after = [a for a in order if at[a] >= p]
            if leading:
                comma = sentence.find(",", p)
                scope = [a for a in after if at[a] < comma] if comma > 0 else after[:1]
                main = [a for a in after if a not in scope]
                if later and scope and main:
                    order[:] = [a for a in order if a not in scope] + scope
            elif not later:
                stop = re.search(r",? (?:and )?(?:then|finally)\b", sentence[p:])
                end = p + stop.start() if stop else len(sentence)
                scope = [a for a in after if at[a] < end]
                main = [a for a in order if at[a] < p]
                if scope and main:
                    move(scope, main[-1:])
    for pattern in (_FIRST, _FIRST_AT_END):
        if match := pattern.search(sentence):
            earlier = [a for a in order if at[a] >= match.start()]
            if earlier and len(earlier) < len(order):
                order[:] = earlier + [a for a in order if a not in earlier]
                break
    return order


def interpret(text: str) -> Interpretation:
    simple = _simplify(text)
    for aside in _ASIDES:
        simple = aside.sub(" ", simple)
    order: list[str] = []
    unread: list[str] = []
    for sentence in re.split(r"[.!?]+", simple):
        found: list[tuple[int, str]] = []
        start = 0
        for end in [m.start() for m in _BREAK.finditer(sentence)] + [len(sentence)]:
            clause = _BREAK.sub(lambda m: " " * len(m[0]), sentence[start:end])
            motions, left = _read_clause(clause)
            found += [(start + at, action) for at, action in motions]
            if left and left not in unread:
                unread.append(left)
            start = end
        # A motion named twice is one motion ("squat, then leap out of the squat").
        seen = set(order)
        fresh = []
        for position, action in found:
            if action not in seen:
                seen.add(action)
                fresh.append((position, action))
        reversed_sentence = re.match(r"\s*(?:but )?before that\b", sentence)
        timed = _in_time(sentence, fresh)
        order = timed + order if reversed_sentence else order + timed
    if _NEGATION.search(simple):
        return Interpretation(
            None, "Say what should happen; instructions with a negation are not read.", unread
        )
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
