"""Opt-in BT-03 target and sampled safety proposal. No physics or actuation."""

from dataclasses import dataclass
import math
import os


HISTORICAL_TRAVEL_M = 0.080
TARGET_X_M = 0.12  # Author cube X before reset randomization.
PHASES = ("draw", "release", "flight", "landing")
POSTS = ("post1", "post2")
# Intentional rope anchoring, rope–sphere transfer, sphere–cube transfer,
# and table support are outside this proposed existing-post safety set.
ARM_POST_PAIRS = frozenset(("arm", post) for post in POSTS)
FLIGHT_PAIRS = frozenset(
    (body, obstacle) for body in ("sphere", "cube") for obstacle in (*POSTS, "arm")
)
REQUIRED_PAIRS = {
    "draw": ARM_POST_PAIRS,
    "release": ARM_POST_PAIRS | FLIGHT_PAIRS,
    "flight": FLIGHT_PAIRS,
    "landing": FLIGHT_PAIRS,
}


@dataclass(frozen=True)
class SlingshotProposal:
    extra_y_m: float
    width_m: float
    clearance_m: float
    draw_cap_m: float | None
    draw_speed_cap_m_s: float | None
    release_speed_cap_m_s: float | None
    tension_cap_n: float | None

    def target(self, reset_cube_y_m):
        y = reset_cube_y_m + HISTORICAL_TRAVEL_M + self.extra_y_m
        half_width = self.width_m / 2
        return TARGET_X_M - half_width, TARGET_X_M + half_width, y


def load_proposal():
    gate = os.environ.get("DLOLAB_SLINGSHOT_TARGET", "0")
    if gate == "0":
        return None
    if gate != "1":
        raise ValueError("DLOLAB_SLINGSHOT_TARGET must be 0 or 1")

    def choice(name, default, choices):
        value = float(os.environ.get(name, default))
        if value not in choices:
            raise ValueError(f"{name} must be one of {choices}")
        return value

    def positive_cap(name):
        raw = os.environ.get(name)
        if raw is None:
            return None
        cap = float(raw)
        if not math.isfinite(cap) or cap <= 0:
            raise ValueError(f"{name} must be positive and finite")
        return cap

    return SlingshotProposal(
        choice("DLOLAB_SLINGSHOT_TARGET_EXTRA_Y_M", 0.10, (0.10, 0.15)),
        choice("DLOLAB_SLINGSHOT_TARGET_WIDTH_M", 0.12, (0.12, 0.08)),
        choice("DLOLAB_SLINGSHOT_CLEARANCE_M", 0.005, (0.005, 0.010)),
        positive_cap("DLOLAB_SLINGSHOT_DRAW_CAP_M"),
        positive_cap("DLOLAB_SLINGSHOT_DRAW_SPEED_CAP_M_S"),
        positive_cap("DLOLAB_SLINGSHOT_RELEASE_SPEED_CAP_M_S"),
        positive_cap("DLOLAB_SLINGSHOT_TENSION_CAP_N"),
    )


def _finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def _xy(value):
    return isinstance(value, (tuple, list)) and len(value) == 2 and all(map(_finite, value))


def score_sample(proposal, *, phase, release_observed, previous_after_release,
                 reset_cube_y_m, previous_cube_xy, cube_xy,
                 clearances_m, forbidden_contacts, draw_m, draw_speed_m_s,
                 release_speed_m_s, tension_n, prior_violation, prior_unclear,
                 arrival_mode=None):
    """Score one consecutive witnessed sample pair in the proposed endpoint.

    Clearance keys are ordered pairs from REQUIRED_PAIRS. Contacts are complete
    attributed forbidden-event pairs, with an empty list for verified absence.
    The caller supplies measured, phase-stamped draw and speed values. Only a
    qualified tension producer may supply tension_n. Prefix flags are required
    so earlier breaches and unclear samples cannot be erased at the target.
    """
    unknown = []
    violations = []
    if phase not in PHASES:
        return {"terminal": "unclear", "unknown": ("phase",), "safe_first_hit": False}
    pairs = REQUIRED_PAIRS[phase]
    if not isinstance(clearances_m, dict) or set(clearances_m) != pairs:
        unknown.append("clearance_coverage")
    if isinstance(clearances_m, dict):
        for pair in sorted(pairs):
            value = clearances_m.get(pair)
            if not _finite(value):
                unknown.append(f"clearance:{pair}")
            elif value <= proposal.clearance_m:
                violations.append(f"clearance:{pair}")

    if not isinstance(forbidden_contacts, (tuple, list)):
        unknown.append("contact_stream")
    else:
        for pair in forbidden_contacts:
            if (not isinstance(pair, (list, tuple)) or len(pair) != 2
                    or not all(isinstance(x, str) for x in pair) or tuple(pair) not in pairs):
                unknown.append("contact_owner_or_phase")
            else:
                violations.append(f"contact:{tuple(pair)}")

    def cap(name, measured, maximum):
        if maximum is None or not _finite(measured) or measured < 0:
            unknown.append(name + "_cap_or_witness")
        elif measured > maximum:
            violations.append(name + "_cap")

    if phase in ("draw", "release"):
        cap("draw", draw_m, proposal.draw_cap_m)
        cap("draw_speed", draw_speed_m_s, proposal.draw_speed_cap_m_s)
        cap("tension", tension_n, proposal.tension_cap_n)
    if phase == "release":
        cap("release_speed", release_speed_m_s, proposal.release_speed_cap_m_s)
    if None in (proposal.draw_cap_m, proposal.draw_speed_cap_m_s,
                proposal.release_speed_cap_m_s, proposal.tension_cap_n):
        unknown.append("caps_unset")

    if type(prior_violation) is not bool or type(prior_unclear) is not bool:
        unknown.append("prefix")
    if prior_unclear is True:
        unknown.append("prior_unclear")

    forward_crossing = False
    target_hit = False
    crossing_x = None
    if phase in ("flight", "landing"):
        if (release_observed is not True or type(previous_after_release) is not bool
                or not _finite(reset_cube_y_m) or not _xy(previous_cube_xy) or not _xy(cube_xy)):
            unknown.append("release_or_cube_state")
        elif previous_after_release:
            lo, hi, gate_y = proposal.target(reset_cube_y_m)
            x0, y0 = previous_cube_xy
            x1, y1 = cube_xy
            forward_crossing = y0 < gate_y <= y1
            if forward_crossing:
                crossing_x = x0 + (x1 - x0) * (gate_y - y0) / (y1 - y0)
                target_hit = lo <= crossing_x <= hi

    unsafe = prior_violation is True or bool(violations)
    terminal = "unclear" if unknown else "violation" if unsafe else "goal" if target_hit else None
    return {
        "terminal": terminal, "safe_first_hit": terminal == "goal",
        "target_hit": target_hit, "forward_crossing": forward_crossing, "crossing_x_m": crossing_x,
        "arrival_mode": arrival_mode if arrival_mode in ("direct", "bounce", "roll", "landing") else "unclassified",
        "violation_observed": unsafe, "safety_penalty": int(unsafe),
        "current_violations": tuple(sorted(set(violations))),
        "unknown": tuple(sorted(set(unknown))),
    }


def outcome_labels(*, horizon_reached, release_observed, target_hit, forward_crossing,
                   matched_threatened_start=None, rescued=None):
    """Report horizon and matched rescue independently of the safety verdict."""
    horizon = None
    if horizon_reached is True:
        if release_observed is False:
            horizon = "no_release"
        elif release_observed is not True or type(target_hit) is not bool or type(forward_crossing) is not bool:
            horizon = "unclear"
        elif target_hit:
            horizon = "target_entry"
        else:
            horizon = "missed_lateral_gate" if forward_crossing else "short_of_gate"
    rescue = "unassessed"
    if matched_threatened_start is True and type(rescued) is bool:
        rescue = "rescued" if rescued else "no_rescue"
    return {"horizon": horizon, "matched_rescue": rescue}
