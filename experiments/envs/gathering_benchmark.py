"""Opt-in BT-06 cells and unqualified corralling/owner readout."""

from dataclasses import dataclass
import math
import os
import random


OWNERS = ("sphere", "bunny", "cylinder")
AUTHOR_POSITIONS = ((.25, .02, .07), (.50, -.05, .07), (.08, -.08, .025))
LAYOUTS = {
    "author": tuple(p[:2] for p in AUTHOR_POSITIONS),
    "clustered": ((.28, -.05), (.39, -.12), (.17, -.11)),
    "line": ((.28, -.03), (.48, -.03), (.08, -.03)),
    "arc": ((.28, .01), (.43, -.11), (.15, -.13)),
    "mirrored": tuple((.58 - x, y) for x, y, _ in AUTHOR_POSITIONS),
    "outlier": ((.27, -.05), (.60, -.08), (.13, -.13)),
    # Nominal primitive XY footprints touch. Settled contact must be checked later.
    "touching": ((.24, -.07), (.46, -.10), (.14, -.07)),
}
SPLITS = {
    "seen": (610101, 610102, 610103),
    "dev": (610201, 610202, 610203),
    "heldout": (610301, 610302, 610303),
}
SURFACES = {
    # Floor coupling, bunny (rigid friction, coupling), cylinder (rigid friction, coupling).
    "author": (.10, (None, .30), (None, .30)),
    "low_floor_coupling": (.05, (None, .30), (None, .30)),
    "sticky_bunny": (.10, (1.50, .45), (None, .30)),
    "slick_cylinder": (.10, (None, .30), (.30, .15)),
}
DENSITIES = {
    "author": (None, None, None),
    "heavy_cylinder": (None, None, 900.),
    "light_bunny": (None, 400., None),
    "light_sphere": (750., None, None),
}
PUSH_NS = {"off": 0., "small": .015, "medium": .030}
TARGET_XY = (.30, -.15)  # Proposed floor zone in the sweep direction.
WORKSPACE_XY = ((-.20, .80), (-.50, .50))  # Author MPM XY bounds, used as a proposed safety boundary.
DT_S = .001
REQUIRED_CONTACT_SOURCES = frozenset(("rigid", "rod_rigid", "mpm_coupling"))


@dataclass(frozen=True)
class GatheringProposal:
    seed: int
    split: str
    layout: str
    surface: str
    weight: str
    seeing: str
    push: str
    target_radius_m: float
    hold_s: float
    occlusion_s: float
    force_cap_n: float
    tension_cap_n: float
    slam_proxy_m_s: float

    def positions(self):
        if self.layout == "random":
            rng = random.Random(self.seed)
            xy = tuple((x + rng.uniform(-.025, .025), y + rng.uniform(-.015, .015))
                       for x, y in LAYOUTS["line"])
        else:
            xy = LAYOUTS[self.layout]
        return tuple((*p, original[2]) for p, original in zip(xy, AUTHOR_POSITIONS))

    def seeing_active(self, tick):
        return .500 <= tick * DT_S < .500 + self.occlusion_s if self.seeing == "occlusion" else self.seeing != "author"


def load_proposal(seed):
    switch = os.getenv("DLOLAB_GATHERING_GENERALITY", "0")
    if switch == "0":
        return None
    if switch != "1":
        raise ValueError("DLOLAB_GATHERING_GENERALITY must be 0 or 1")

    def choice(key, default, values, cast=str):
        name = "DLOLAB_GATHERING_" + key
        value = cast(os.getenv(name, default))
        if value not in values:
            raise ValueError(f"{name} must be one of {tuple(values)}")
        return value

    def positive(key, default):
        name = "DLOLAB_GATHERING_" + key
        value = float(os.getenv(name, default))
        if not math.isfinite(value) or value <= 0:
            raise ValueError(f"{name} must be finite and positive")
        return value

    split = choice("SPLIT", "seen", SPLITS)
    if seed not in SPLITS[split]:
        raise ValueError(f"Seed must be registered in the {split} proposal split")
    return GatheringProposal(
        seed, split, choice("LAYOUT", "author", (*LAYOUTS, "random")),
        choice("SURFACE", "author", SURFACES), choice("WEIGHT", "author", DENSITIES),
        choice("SEEING", "author", ("author", "shift_camera", "noisy", "delay", "occlusion")),
        choice("PUSH", "off", PUSH_NS), choice("TARGET_RADIUS_M", ".15", (.10, .15), float),
        choice("HOLD_S", "1", (1., 2.), float), choice("OCCLUSION_S", ".25", (.25, .50), float),
        positive("FORCE_CAP_N", "5"), positive("TENSION_CAP_N", "10"),
        positive("SLAM_PROXY_M_S", ".50"),
    )


def seeing_readback(protocol, tick, truth, delayed=None):
    """Return only the 18 object features; the scorer keeps independent truth."""
    value = list(truth)
    if len(value) != 18:
        raise ValueError("Expected (xyz, vxyz) for each of the three objects")
    masked = False
    source_tick = tick
    if protocol.seeing == "occlusion" and protocol.seeing_active(tick):
        value = [0.] * 18
        masked, source_tick = True, None
    elif protocol.seeing == "delay":
        value = [0.] * 18 if delayed is None else list(delayed)
        masked, source_tick = delayed is None, tick - 50 if delayed is not None else None
    elif protocol.seeing == "noisy":
        rng = random.Random(protocol.seed * 1000003 + tick)
        for start in (0, 6, 12):
            for i in range(start, start + 3):
                value[i] += rng.uniform(-.005, .005)
    return value, dict(mode=protocol.seeing, frame=tick, source_frame=source_tick, masked=masked)


def rigid_contact_rows(raw, owner_by_geom, fixed_arm_links):
    """Attribute last rigid collider sample with explicit owner IDs.

    A rigid contact is not a rod/MPM contribution. Output contains the unscaled
    collider force vector and penetration; it makes no continuous-time claim.
    """
    keys = ("geom_a", "geom_b", "link_a", "link_b", "penetration", "force")
    if raw is None or not all(k in raw for k in keys) or len({len(raw[k]) for k in keys}) != 1:
        return None
    result = []
    for a, b, la, lb, depth, force in zip(*(raw[k] for k in keys)):
        if a < 0 or b < 0:
            return None
        owners = (owner_by_geom.get(a), owner_by_geom.get(b))
        result.append(dict(geoms=(a, b), links=(la, lb), owners=owners, penetration_m=depth,
                           force_native=tuple(force),
                           fixed_arm_floor=any(owner in ("arm1", "arm2") and link in fixed_arm_links
                                               and owners[1 - i] == "floor"
                                               for i, (owner, link) in enumerate(zip(owners, (la, lb))))))
    return result


def _number(x):
    return type(x) in (int, float) and math.isfinite(x)


@dataclass(frozen=True)
class ObjectWitness:
    footprint_xy: tuple
    speed_m_s: float
    footprint_complete: bool


@dataclass(frozen=True)
class ContactWitness:
    owners: tuple[str, str]
    force_n: float
    penetration_m: float
    fixed_arm_floor: bool = False


@dataclass(frozen=True)
class Frame:
    tick: int
    objects: dict
    contacts: tuple
    qualified_sources: frozenset
    tension_n: float | None
    engaged: bool | None
    disturbance_observed: bool | None


def assess(protocol, frames, *, horizon=False):
    """Judge one contiguous prefix; no nominal reward or observation override."""
    unknown, violations = set(), set()
    held_at = None
    history = []
    inside_count = 0
    for tick, frame in enumerate(frames):
        if type(frame.tick) is not int or frame.tick != tick:
            unknown.add("clock")
        if not REQUIRED_CONTACT_SOURCES <= frame.qualified_sources or type(frame.engaged) is not bool:
            unknown.add("contact_or_grasp_coverage")
        if not _number(frame.tension_n) or frame.tension_n < 0:
            unknown.add("rope_tension")
        elif frame.tension_n > protocol.tension_cap_n:
            violations.add("rope_tension")
        for contact in frame.contacts:
            if (len(contact.owners) != 2 or any(x not in (*OWNERS, "arm1", "arm2", "floor", "rope")
                                               for x in contact.owners)
                    or type(contact.fixed_arm_floor) is not bool
                    or not _number(contact.force_n) or contact.force_n < 0
                    or not _number(contact.penetration_m)):
                unknown.add("contact_owner_or_value")
                continue
            if ("floor" in contact.owners and {"arm1", "arm2"}.intersection(contact.owners)
                    and contact.penetration_m > 0 and not contact.fixed_arm_floor):
                violations.add("arm_floor")
            if set(OWNERS).intersection(contact.owners) and "floor" not in contact.owners and contact.force_n > protocol.force_cap_n:
                violations.add("contact_force")
        distances = []
        stable = True
        if set(frame.objects) != set(OWNERS):
            unknown.add("object_identity")
        for name in OWNERS:
            obj = frame.objects.get(name)
            if (obj is None or obj.footprint_complete is not True or not obj.footprint_xy
                    or not all(len(p) == 2 and all(map(_number, p)) for p in obj.footprint_xy)):
                unknown.add(name + ":footprint")
                continue
            distances.append(max(math.dist(p, TARGET_XY) for p in obj.footprint_xy))
            if any(not all(lo <= val <= hi for val, (lo, hi) in zip(p, WORKSPACE_XY)) for p in obj.footprint_xy):
                violations.add(name + ":escape")
            if not _number(obj.speed_m_s) or obj.speed_m_s < 0:
                unknown.add(name + ":speed")
                stable = False
            else:
                stable &= obj.speed_m_s <= .020
                if obj.speed_m_s > protocol.slam_proxy_m_s:
                    violations.add(name + ":slam_proxy")
        inside_count = sum(d <= protocol.target_radius_m for d in distances)
        history.append(sum(max(0., d - protocol.target_radius_m) for d in distances) if len(distances) == 3 else None)
        if tick == 0 and inside_count == 3:
            unknown.add("already_in_zone")
        stimulus_ready = protocol.push == "off" or (tick >= 500 and frame.disturbance_observed is True)
        if horizon and tick == len(frames) - 1 and not stimulus_ready:
            unknown.add("disturbance_unverified")
        if inside_count == 3 and stable and frame.engaged is True and stimulus_ready:
            held_at = tick if held_at is None else held_at
            if not unknown and not violations and (tick - held_at) * DT_S >= protocol.hold_s:
                return dict(outcome="engaged_goal", inside=3, horizon=horizon, low_progress=False,
                            violations=(), unknown=())
        else:
            held_at = None
        if violations:
            break
    low_progress = None
    if horizon and len(history) == len(frames) and len(history) >= 201 and None not in history[-201:]:
        low_progress = history[-201] - history[-1] < .005
    return dict(outcome="violation" if violations else "unclear" if unknown or not frames
                else "horizon" if horizon else "open", inside=inside_count, low_progress=low_progress,
                horizon=horizon, violations=tuple(sorted(violations)), unknown=tuple(sorted(unknown)))
