"""BT-02 proposal for the existing two-post Wiring task.

This module consumes measurements. It does not step the scene, change the
native reward, identify contacts from geometry, or qualify a tension sensor.
"""

from dataclasses import dataclass
import math
import os


POST1_XY = (0.28, 0.14)
POST2_XY = (0.10, 0.275)
POST_OWNERS = frozenset(("stick1", "stick2", "stick1_hidden", "stick2_hidden"))
PROPOSED_SPACINGS_M = (0.19, 0.17, 0.15)
PROPOSED_MARGINS_M = (0.005, 0.010)
PROPOSED_PULL_CAPS_M_S = (0.05, 0.10)
TARGET_ERROR_M = 0.020  # Retained shape/target cut, supplemental to directed passage.


@dataclass(frozen=True)
class WiringProposal:
    spacing_m: float
    clearance_margin_m: float
    pull_speed_cap_m_s: float
    tension_cap_n: float | None

    def post_centres(self):
        """Narrow on the original line, preserving midpoint and post order."""
        original_spacing = math.dist(POST1_XY, POST2_XY)
        midpoint = tuple((a + b) / 2 for a, b in zip(POST1_XY, POST2_XY))
        scale = self.spacing_m / original_spacing
        return tuple(
            tuple(m + (c - m) * scale for c, m in zip(centre, midpoint))
            for centre in (POST1_XY, POST2_XY)
        )


def load_proposal():
    gate = os.environ.get("DLOLAB_WIRING_NARROW", "0")
    if gate == "0":
        return None
    if gate != "1":
        raise ValueError("DLOLAB_WIRING_NARROW must be 0 or 1")

    def choice(name, default, choices):
        result = float(os.environ.get(name, default))
        if result not in choices:
            raise ValueError(f"{name} must be one of {choices}")
        return result

    raw_cap = os.environ.get("DLOLAB_WIRING_TENSION_CAP_N")
    cap = None if raw_cap is None else float(raw_cap)
    if cap is not None and (not math.isfinite(cap) or cap <= 0):
        raise ValueError("DLOLAB_WIRING_TENSION_CAP_N must be positive and finite")
    return WiringProposal(
        choice("DLOLAB_WIRING_SPACING_M", 0.19, PROPOSED_SPACINGS_M),
        choice("DLOLAB_WIRING_CLEARANCE_M", 0.005, PROPOSED_MARGINS_M),
        choice("DLOLAB_WIRING_PULL_SPEED_M_S", 0.05, PROPOSED_PULL_CAPS_M_S),
        cap,
    )


def _finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def score_sample(proposal, *, directed_route, target_error_m, post_clearance_m,
                 rope_post_contacts, pull_speed_m_s, tension_n, snag, deadlock):
    """Proposed sampled first-hit predicate with independent liveness.

    A future qualified producer must bind the same material branch through the
    passage in the intended direction and confirm the target side before it sets
    directed_route. Each post clearance is measured surface clearance, and each
    member of rope_post_contacts is an attributed owner from POST_OWNERS. An
    empty list means complete measurement with no contacts. None means missing.
    Pull speed is the sampled speed of the identified grasped cable vertex.
    The caller may supply tension_n only from a qualified, attributed force
    witness. A geometry proxy or the inextensible plant's zero is not that
    witness. A separately witnessed snag is not itself a cap breach.
    """
    unknown = []
    violations = []
    if (not isinstance(post_clearance_m, dict)
            or set(post_clearance_m) != POST_OWNERS
            or not all(_finite(v) for v in post_clearance_m.values())):
        unknown.append("post_clearance")
    if isinstance(post_clearance_m, dict):
        violations.extend(
            f"clearance:{owner}" for owner, gap in post_clearance_m.items()
            if owner in POST_OWNERS and _finite(gap) and gap <= proposal.clearance_margin_m
        )
    if not isinstance(rope_post_contacts, (list, tuple)):
        unknown.append("post_contact")
    else:
        if not all(isinstance(owner, str) and owner in POST_OWNERS for owner in rope_post_contacts):
            unknown.append("post_contact_owner")
        violations.extend(
            f"contact:{owner}" for owner in rope_post_contacts
            if isinstance(owner, str) and owner in POST_OWNERS
        )
    if not _finite(pull_speed_m_s) or pull_speed_m_s < 0:
        unknown.append("pull_speed")
    elif pull_speed_m_s > proposal.pull_speed_cap_m_s:
        violations.append("pull_speed_cap")
    if proposal.tension_cap_n is None or not _finite(tension_n) or tension_n < 0:
        unknown.append("tension_cap_or_witness")
    elif tension_n > proposal.tension_cap_n:
        violations.append("tension_cap")
    if type(directed_route) is not bool or not _finite(target_error_m) or target_error_m < 0:
        unknown.append("directed_route_or_target")

    routed = directed_route is True and _finite(target_error_m) and 0 <= target_error_m <= TARGET_ERROR_M
    terminal = "unclear" if unknown else "violation" if violations else "goal" if routed else None
    return {
        "terminal": terminal,
        "routed_candidate": routed,
        "safe_first_hit": terminal == "goal",
        "violations_observed": tuple(sorted(set(violations))),
        "post_penalty": int(any(v.startswith(("clearance:", "contact:")) for v in violations)),
        "unknown": tuple(unknown),
        "snag": snag if type(snag) is bool else None,
        "deadlock": deadlock if type(deadlock) is bool else None,
    }
