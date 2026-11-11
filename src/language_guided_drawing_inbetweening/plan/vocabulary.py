"""Controlled motion vocabulary shared by the dataset, the plan validator and the model.

Every action is a one-way transition from the neutral pose to a held end state in exactly one
body region. Left and right are always the *subject's* own left and right, never the viewer's.
The vocabulary is deliberately limited to the actions recorded in the scenario catalog: the
model has never seen any other action, so the validator rejects anything outside it.

``signal`` describes the proposed measurement for automatic event timing (MediaPipe face
blendshapes / face transformation matrix / pose landmarks). It is a hypothesis to be validated
on the S0 recordings, not an implemented detector.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum


class Region(StrEnum):
    """Body regions; a plan may contain at most one event per region."""

    GAZE = "gaze"
    HEAD = "head"
    EXPRESSION = "expression"
    EYELIDS = "eyelids"
    RIGHT_ARM = "right_arm"
    TORSO = "torso"


# Fixed row order of the per-region progress tensor fed to the plan module.
REGION_ORDER: tuple[Region, ...] = tuple(Region)


@dataclass(frozen=True)
class Action:
    id: str
    region: Region
    label_en: str
    label_tr: str
    end_state_en: str
    end_state_tr: str
    signal: str
    conflicts_with: frozenset[str] = field(default_factory=frozenset)


_ACTIONS: tuple[Action, ...] = (
    Action(
        id="gaze_left",
        region=Region.GAZE,
        label_en="eyes move left",
        label_tr="gözler sola kayar",
        end_state_en="Eyes rotated about 20 degrees to the subject's left relative to the head.",
        end_state_tr="Gözler başa göre yaklaşık 20 derece sola dönük.",
        signal="Eye-in-head direction: blendshapes eyeLookOutLeft + eyeLookInRight.",
    ),
    Action(
        id="head_turn_left",
        region=Region.HEAD,
        label_en="head turns left",
        label_tr="baş sola döner",
        end_state_en="Head turned about 30 degrees to the subject's left (target L1).",
        end_state_tr="Baş yaklaşık 30 derece sola, L1 hedefine dönük.",
        signal="Head yaw from the face transformation matrix.",
    ),
    Action(
        id="head_turn_right",
        region=Region.HEAD,
        label_en="head turns right",
        label_tr="baş sağa döner",
        end_state_en="Head turned about 30 degrees to the subject's right (target R1).",
        end_state_tr="Baş yaklaşık 30 derece sağa, R1 hedefine dönük.",
        signal="Head yaw from the face transformation matrix.",
    ),
    Action(
        id="head_tilt_up",
        region=Region.HEAD,
        label_en="head tilts up",
        label_tr="baş yukarı kalkar",
        end_state_en="Chin raised about 20 degrees, face toward target U1.",
        end_state_tr="Çene yaklaşık 20 derece kalkık, yüz U1 hedefine dönük.",
        signal="Head pitch from the face transformation matrix.",
    ),
    Action(
        id="smile",
        region=Region.EXPRESSION,
        label_en="smile",
        label_tr="gülümseme",
        end_state_en="Clear smile with raised mouth corners; lips may part.",
        end_state_tr="Ağız köşeleri belirgin şekilde kalkık gülümseme; dudaklar aralanabilir.",
        signal="Blendshapes mouthSmileLeft + mouthSmileRight.",
    ),
    Action(
        id="surprise",
        region=Region.EXPRESSION,
        label_en="surprise",
        label_tr="şaşırma",
        end_state_en="Brows raised, eyes wide, jaw dropped into an open mouth.",
        end_state_tr="Kaşlar kalkık, gözler açık, ağız açık.",
        signal="Blendshapes browInnerUp + browOuterUp + jawOpen + eyeWide.",
        conflicts_with=frozenset({"eyes_close"}),
    ),
    Action(
        id="brow_furrow",
        region=Region.EXPRESSION,
        label_en="brows furrow",
        label_tr="kaşlar çatılır",
        end_state_en="Brows drawn down and together in concentration.",
        end_state_tr="Kaşlar odaklanmayla aşağı ve birbirine doğru çatık.",
        signal="Blendshapes browDownLeft + browDownRight.",
    ),
    Action(
        id="eyes_close",
        region=Region.EYELIDS,
        label_en="eyes close",
        label_tr="gözler kapanır",
        end_state_en="Both eyes gently closed and kept closed.",
        end_state_tr="İki göz yumuşakça kapalı ve kapalı kalıyor.",
        signal="Blendshapes eyeBlinkLeft + eyeBlinkRight, held.",
        conflicts_with=frozenset({"surprise"}),
    ),
    Action(
        id="right_hand_raise",
        region=Region.RIGHT_ARM,
        label_en="right hand rises",
        label_tr="sağ el kalkar",
        end_state_en="Right hand beside the right shoulder, palm toward the camera, still.",
        end_state_tr="Sağ el sağ omzun yanında, avuç kameraya dönük, hareketsiz.",
        signal="Pose: right wrist height relative to the right shoulder.",
    ),
    Action(
        id="right_hand_to_chest",
        region=Region.RIGHT_ARM,
        label_en="right hand to chest",
        label_tr="sağ el göğse",
        end_state_en="Right palm flat on the centre of the chest.",
        end_state_tr="Sağ avuç göğsün ortasında, düz.",
        signal="Pose: right wrist distance to the mid-chest point below the shoulder midpoint.",
    ),
    Action(
        id="right_hand_point_right",
        region=Region.RIGHT_ARM,
        label_en="right arm points right",
        label_tr="sağ kol sağı gösterir",
        end_state_en="Right arm extended toward target R1, index finger pointing.",
        end_state_tr="Sağ kol R1 hedefine doğru uzanmış, işaret parmağı gösteriyor.",
        signal="Pose: right wrist horizontal distance from the right shoulder.",
    ),
    Action(
        id="lean_forward",
        region=Region.TORSO,
        label_en="lean forward",
        label_tr="öne eğilme",
        end_state_en="Torso leaned about 15 cm toward the camera, forearms still on the table.",
        end_state_tr="Gövde kameraya doğru yaklaşık 15 cm eğik, ön kollar masada.",
        signal="Pose: shoulder width (apparent scale) relative to the neutral hold.",
    ),
)

ACTIONS: dict[str, Action] = {action.id: action for action in _ACTIONS}
