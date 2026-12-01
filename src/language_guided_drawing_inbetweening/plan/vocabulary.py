"""Controlled motion vocabulary shared by the dataset, the plan validator and the model.

The performer is filmed side-on, like a character in a side-scrolling animation: they stand in
profile and "forward" is the direction they face, which is toward the right edge of the frame.
Every action is a one-way transition from the neutral standing pose to a held end state in
exactly one body region. The vocabulary is deliberately limited to the actions recorded in the
scenario catalog: the model has never seen any other action, so the validator rejects anything
outside it.

``beats`` is how many metronome beats the action takes when it is recorded; walking needs two.
``signal`` describes the proposed measurement for automatic event timing (MediaPipe pose
landmarks). It is a hypothesis to be validated on the S0 recordings.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum


class Region(StrEnum):
    """Body regions; a plan may contain at most one event per region."""

    TRAVEL = "travel"  # where the performer stands
    LEVEL = "level"  # how high the hips are
    TORSO = "torso"
    HEAD = "head"
    ARMS = "arms"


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
    beats: int = 1
    conflicts_with: frozenset[str] = field(default_factory=frozenset)


_ACTIONS: tuple[Action, ...] = (
    Action(
        id="walk_forward",
        region=Region.TRAVEL,
        label_en="walk forward",
        label_tr="ileri yürür",
        end_state_en="Standing on mark M2, two steps ahead of the start, feet together.",
        end_state_tr="İki adım ilerideki M2 işaretinde, ayaklar yan yana.",
        signal="Pose: horizontal position of the ankle midpoint.",
        beats=2,
    ),
    Action(
        id="hop_forward",
        region=Region.TRAVEL,
        label_en="hop forward",
        label_tr="ileri sıçrar",
        end_state_en="Landed on mark M1 with both feet, one jump ahead of the start.",
        end_state_tr="Bir sıçrama ilerideki M1 işaretine iki ayakla inmiş.",
        signal="Pose: horizontal position of the ankle midpoint.",
    ),
    Action(
        id="step_back",
        region=Region.TRAVEL,
        label_en="step back",
        label_tr="geri adım atar",
        end_state_en="Standing on mark MB, one step behind the start, feet together.",
        end_state_tr="Bir adım gerideki MB işaretinde, ayaklar yan yana.",
        signal="Pose: horizontal position of the ankle midpoint, reversed.",
    ),
    Action(
        id="step_up",
        region=Region.TRAVEL,
        label_en="step up",
        label_tr="basamağa çıkar",
        end_state_en="Standing on the box at mark M1 with both feet.",
        end_state_tr="M1'deki basamağın üstünde, iki ayak basamakta.",
        signal="Pose: height of the ankle midpoint.",
    ),
    Action(
        id="crouch",
        region=Region.LEVEL,
        label_en="crouch",
        label_tr="çömelir",
        end_state_en="Deep squat with the back upright, hips close to the heels.",
        end_state_tr="Sırt dik, kalçalar topuklara yakın derin çömelme.",
        signal="Pose: hip height above the ankles, in torso lengths, reversed.",
        conflicts_with=frozenset({"bow"}),
    ),
    Action(
        id="bow",
        region=Region.TORSO,
        label_en="bow",
        label_tr="eğilir",
        end_state_en="Bent forward at the hips by about 60 degrees, legs straight, arms hanging.",
        end_state_tr="Bacaklar düz, kalçadan yaklaşık 60 derece öne eğik, kollar serbest.",
        signal="Pose: forward inclination of the hip-to-shoulder line.",
        conflicts_with=frozenset({"crouch"}),
    ),
    Action(
        id="look_up",
        region=Region.HEAD,
        label_en="look up",
        label_tr="yukarı bakar",
        end_state_en="Chin raised, face toward target T high on the wall ahead.",
        end_state_tr="Çene kalkık, yüz karşı duvarda yüksekteki T hedefine dönük.",
        signal="Pose: upward angle of the ear-to-nose line.",
    ),
    Action(
        id="head_down",
        region=Region.HEAD,
        label_en="head drops",
        label_tr="başı düşer",
        end_state_en="Chin lowered onto the chest.",
        end_state_tr="Çene göğse inmiş.",
        signal="Pose: downward angle of the ear-to-nose line.",
    ),
    Action(
        id="arms_up",
        region=Region.ARMS,
        label_en="arms go up",
        label_tr="kollar havaya kalkar",
        end_state_en="Both arms raised straight above the head.",
        end_state_tr="İki kol başın üstünde, düz yukarı kalkık.",
        signal="Pose: elevation angle of the shoulder-to-wrist line, both arms.",
    ),
    Action(
        id="arms_forward",
        region=Region.ARMS,
        label_en="arms reach forward",
        label_tr="kollar öne uzanır",
        end_state_en="Both arms extended forward at shoulder height, palms up.",
        end_state_tr="İki kol omuz hizasında öne uzanmış, avuçlar yukarı.",
        signal="Pose: elevation angle of the shoulder-to-wrist line, both arms.",
    ),
    Action(
        id="point_ahead",
        region=Region.ARMS,
        label_en="point ahead",
        label_tr="ileriyi gösterir",
        end_state_en="Right arm extended toward target T, index finger pointing, left arm down.",
        end_state_tr="Sağ kol T hedefine uzanmış, işaret parmağı gösteriyor; sol kol aşağıda.",
        signal="Pose: elevation angle of the shoulder-to-wrist line, right arm.",
    ),
)

ACTIONS: dict[str, Action] = {action.id: action for action in _ACTIONS}
