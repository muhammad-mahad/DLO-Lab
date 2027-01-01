"""BT-04 construction and engaged lift/hold proposal. No rollout integration."""

from dataclasses import dataclass
import math
import os


@dataclass(frozen=True)
class LiftingProposal:
    heights_m: tuple[float, float]
    spacing_m: float
    load_ratio: float
    heavy_nut: str
    rise_m: float
    hold_s: float
    sway_mode: str
    load_cap_n: float | None

    def nuts(self):
        half = self.spacing_m / 2
        return tuple(
            ((x, 0, z), 120 * self.load_ratio if side == self.heavy_nut else 120)
            for side, x, z in zip(("left", "right"), (0.60 - half, 0.60 + half), self.heights_m)
        )

    @property
    def sway_cap(self):
        return 0.010 if self.sway_mode == "xy" else 5.0


def load_proposal():
    switch = os.getenv("DLOLAB_LIFTING_ASYMMETRIC", "0")
    if switch == "0":
        return None
    if switch != "1":
        raise ValueError("DLOLAB_LIFTING_ASYMMETRIC must be 0 or 1")

    def choice(field, default, values, cast=str):
        name = "DLOLAB_LIFTING_" + field
        value = cast(os.getenv(name, default))
        if value not in values:
            raise ValueError(f"{name} must be one of {tuple(values)}")
        return values[value] if isinstance(values, dict) else value

    cap = os.getenv("DLOLAB_LIFTING_LOAD_CAP_N")
    cap = None if cap is None else float(cap)
    if cap is not None and (not math.isfinite(cap) or cap <= 0):
        raise ValueError("DLOLAB_LIFTING_LOAD_CAP_N must be finite and positive")
    return LiftingProposal(
        choice("HEIGHTS", "45_75", {"45_75": (.045, .075), "40_80": (.04, .08)}),
        choice("SPACING_M", ".12", (.12, .16), float),
        choice("LOAD_RATIO", "1.5", (1.5, 2.0), float),
        choice("HEAVY_NUT", "right", ("left", "right")),
        choice("RISE_M", ".10", (.10, .12), float),
        choice("HOLD_S", "1", (1.0, 2.0), float),
        choice("SWAY_MODE", "xy", ("xy", "angle")),
        cap,
    )


@dataclass(frozen=True)
class NutObservation:
    """Owner-resolved observations for the same nut and sample frame.

    floor_gap_m and arm_gap_m are signed surface gaps; load_n is the measured
    per-nut rope load magnitude, not mass times gravity or a proximity proxy.
    excursion is XY displacement (m) or rotation geodesic (degrees) from the
    first eligible hold sample, measured consistently for both nuts.
    """
    z_m: float
    seated: bool | None
    rope_supported: bool | None
    floor_gap_m: float
    arm_gap_m: float
    forbidden_contact: bool | None
    load_n: float
    excursion: float
    slip: bool | None
    drop: bool | None


@dataclass(frozen=True)
class LiftFrame:
    frame: int
    time_s: float
    engaged: bool | None
    interval_observed: bool
    nuts: tuple[NutObservation, NutObservation]


def _number(x):
    return type(x) in (int, float) and math.isfinite(x)


def assess(proposal, frames, *, reset_z_m, dt_s, horizon=False):
    """Assess a complete ordered prefix from frame zero to first terminal.

    Each interval needs complete phase, support and safety coverage. This
    scorer cannot certify that its caller actually measured those channels.
    """
    unknown = set()
    violations = set()
    held_from = None
    hold_s = 0.0
    drop = False
    label = "no_samples"
    if not _number(dt_s) or dt_s <= 0 or len(reset_z_m) != 2 or not all(map(_number, reset_z_m)):
        return dict(outcome="unclear", unknown=("timing_or_reset",), violations=(), drop=False, horizon=horizon)
    start_time = frames[0].time_s if frames else None
    previous = None
    for index, sample in enumerate(frames):
        if (type(sample.frame) is not int or sample.frame != index or not _number(start_time)
                or not _number(sample.time_s)
                or not math.isclose(sample.time_s - start_time, index * dt_s, abs_tol=1e-8, rel_tol=0)
                or sample.interval_observed is not True):
            unknown.add("frame_or_interval")
        if type(sample.engaged) is not bool or len(sample.nuts) != 2:
            unknown.add("engagement_or_nut_pair")
        eligible = []
        for side, nut, initial_z in zip(("left", "right"), sample.nuts, reset_z_m):
            measured = (nut.z_m, nut.floor_gap_m, nut.arm_gap_m, nut.load_n, nut.excursion)
            flags = (nut.seated, nut.rope_supported, nut.forbidden_contact, nut.slip, nut.drop)
            if (not all(map(_number, measured)) or not all(type(v) is bool for v in flags)
                    or (_number(nut.load_n) and nut.load_n < 0)
                    or (_number(nut.excursion) and nut.excursion < 0)):
                unknown.add(side + ":witness")
            if nut.forbidden_contact is True:
                violations.add(side + ":contact")
            if _number(nut.arm_gap_m) and nut.arm_gap_m <= 0:
                violations.add(side + ":arm_clearance")
            if proposal.load_cap_n is None:
                unknown.add("load_cap_unset")
            elif _number(nut.load_n) and nut.load_n > proposal.load_cap_n:
                violations.add(side + ":load")
            if nut.slip is True:
                violations.add(side + ":slip")
            drop |= nut.drop is True
            eligible.append(
                nut.seated is True and nut.rope_supported is True
                and _number(nut.floor_gap_m) and nut.floor_gap_m > 0
                and _number(nut.z_m) and nut.z_m - initial_z >= proposal.rise_m - 1e-9
            )
        label = "one_nut_only" if sum(eligible) == 1 else "below_height_or_unsupported"
        if len(eligible) != 2 or not all(eligible) or sample.engaged is not True or unknown:
            held_from = None
            hold_s = 0.0
        else:
            if held_from is None:
                held_from = sample.time_s
                if any(abs(nut.excursion) > 1e-9 for nut in sample.nuts):
                    unknown.add("hold_reference")
            for side, nut in zip(("left", "right"), sample.nuts):
                if nut.excursion > proposal.sway_cap:
                    violations.add(side + ":sway")
            hold_s = sample.time_s - held_from
            label = "hold_incomplete"
        previous = sample
        if violations or drop or (not unknown and hold_s >= proposal.hold_s - 1e-9):
            break
    outcome = ("violation" if violations else "drop" if drop else "unclear" if unknown or previous is None
               else "engaged_goal" if hold_s >= proposal.hold_s - 1e-9
               else "horizon" if horizon else "open")
    return dict(outcome=outcome, unknown=tuple(sorted(unknown)), violations=tuple(sorted(violations)),
                hold_s=hold_s, drop=drop, horizon=horizon, liveness=label)
