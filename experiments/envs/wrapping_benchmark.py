"""BT-05 staggered cylinders and a parallel sampled geometry readout."""

from dataclasses import dataclass
import math
import os


POSTS_XY = ((.45, -.115), (.45, .115), (.25, 0.))
POST_RADIUS_M = .015
ROPE_RADIUS_M = .010
VERTEX_INTERVAL_M = math.tau * .14 / 50
NEAR_RADIUS_M = POST_RADIUS_M + ROPE_RADIUS_M + VERTEX_INTERVAL_M
MIN_NEAR_TURNS = VERTEX_INTERVAL_M / (math.tau * NEAR_RADIUS_M)
LEVELS_M = {"staggered": {"tall": .060, "short": .025, "medium": .040},
            "stronger": {"tall": .070, "short": .020, "medium": .040}}
DEFAULT_POSTS = tuple((.040, (*xy, .020)) for xy in POSTS_XY)


@dataclass(frozen=True)
class WrappingProposal:
    level: str
    roles: tuple[str, str, str]

    @property
    def short_index(self):
        return self.roles.index("short")

    def posts(self):
        heights = LEVELS_M[self.level]
        return tuple((heights[role], (*xy, heights[role] / 2)) for xy, role in zip(POSTS_XY, self.roles))


def load_proposal():
    gate = os.getenv("DLOLAB_WRAPPING_ESCAPE_GUARD", "0")
    if gate == "0":
        return None
    if gate != "1":
        raise ValueError("DLOLAB_WRAPPING_ESCAPE_GUARD must be 0 or 1")
    level = os.getenv("DLOLAB_WRAPPING_GUARD_LEVEL", "staggered")
    roles = tuple(os.getenv("DLOLAB_WRAPPING_GUARD_ORDER", "tall,short,medium").split(","))
    if level not in LEVELS_M or len(roles) != 3 or set(roles) != set(LEVELS_M["staggered"]):
        raise ValueError("Use a D14 guard level and one tall, short and medium post")
    return WrappingProposal(level, roles)


def _number(x):
    return type(x) in (int, float) and math.isfinite(x)


def _angle(a, b):
    return math.atan2(a[0] * b[1] - a[1] * b[0], a[0] * b[0] + a[1] * b[1])


def _disk(a, dx, dy, radius):
    """Parameter interval of a projected segment inside a horizontal disk."""
    aa = dx * dx + dy * dy
    bb = a[0] * dx + a[1] * dy
    cc = a[0] * a[0] + a[1] * a[1] - radius * radius
    if aa <= 1e-18:
        return (0., 1.) if cc <= 0 else (1., 0.)
    delta = bb * bb - aa * cc
    if delta < 0:
        return 1., 0.
    root = math.sqrt(delta)
    return max(0., (-bb - root) / aa), min(1., (-bb + root) / aa)


def post_geometry(rope, post):
    """Author cyclic winding and seq084 near-axial arc using this post's height.

    Top clearance here is vertical rope-bottom versus cap geometry, not an
    attributed contact or a full signed cable/post surface separation.
    """
    height, (x, y, z) = post
    relative = [(px - x, py - y, pz - z) for px, py, pz in rope]
    angle = near_angle = 0.
    above_near = above_footprint = None
    singular = False
    for a, b in zip(relative, relative[1:] + relative[:1]):
        dx, dy, dz = (u - v for u, v in zip(b, a))
        angle += _angle(a, b)
        axis_lo, axis_hi = _disk(a, dx, dy, 1e-8)
        singular |= axis_lo <= axis_hi
        near_lo, near_hi = _disk(a, dx, dy, NEAR_RADIUS_M)
        foot_lo, foot_hi = _disk(a, dx, dy, POST_RADIUS_M)
        if near_lo <= near_hi:
            gap = max(a[2] + near_lo * dz, a[2] + near_hi * dz) - height / 2 - ROPE_RADIUS_M
            above_near = gap if above_near is None else max(above_near, gap)
        if foot_lo <= foot_hi:
            gap = max(a[2] + foot_lo * dz, a[2] + foot_hi * dz) - height / 2 - ROPE_RADIUS_M
            above_footprint = gap if above_footprint is None else max(above_footprint, gap)
        half = height / 2
        if abs(dz) <= 1e-12:
            ax_lo, ax_hi = (0., 1.) if abs(a[2]) <= half else (1., 0.)
        else:
            ax_lo, ax_hi = sorted(((-half - a[2]) / dz, (half - a[2]) / dz))
        lo, hi = max(near_lo, ax_lo), min(near_hi, ax_hi)
        if lo < hi:
            near_angle += _angle((a[0] + lo * dx, a[1] + lo * dy), (a[0] + hi * dx, a[1] + hi * dy))
    turn = None if singular else angle / math.tau
    near = None if singular else near_angle / math.tau
    full = turn is not None and abs(abs(turn) - 1) < 1e-6
    native_penalty = max(min(math.dist(v, (0., 0., 0.)) for v in relative) - POST_RADIUS_M, 0.)
    return dict(turn=turn, near_axial_turn=near, full_turn=full,
                near_turn_goal=full and abs(near) >= MIN_NEAR_TURNS and turn * near > 0,
                native_centre_distance_penalty_m=native_penalty,
                rope_bottom_over_cap_near_m=above_near, rope_bottom_over_cap_footprint_m=above_footprint)


def assess(proposal, rope, *, post_contacts, post_clearance_m, intact_projection,
           prefix_guard_violation, guard_intervals_complete, horizon=False, stalled=None):
    """Score a sampled winding/guard proposition without changing native reward.

    Contact and signed surface clearance are independent per-post channels.
    Wrap contact is expected. Neither proximity nor top height supplies those
    channels. A confirmed above-cap breach is distinct from a witnessed escape.
    """
    if (not isinstance(rope, (list, tuple)) or len(rope) != 50
            or not all(isinstance(v, (list, tuple)) and len(v) == 3
                       and all(map(_number, v)) for v in rope)):
        return dict(outcome="unclear", unknown=("ordered_50_vertex_loop",), horizon=horizon,
                    guard_violation=prefix_guard_violation is True, stalled=stalled)
    rows = [post_geometry(rope, post) for post in proposal.posts()]
    unknown = []
    for i, row in enumerate(rows):
        contact = post_contacts[i] if isinstance(post_contacts, (list, tuple)) and len(post_contacts) == 3 else None
        gap = post_clearance_m[i] if isinstance(post_clearance_m, (list, tuple)) and len(post_clearance_m) == 3 else None
        row["contact"] = contact if type(contact) is bool else None
        row["signed_clearance_m"] = gap if _number(gap) else None
        if row["turn"] is None:
            unknown.append(f"post{i+1}:winding_axis")
        if row["contact"] is None:
            unknown.append(f"post{i+1}:contact")
        if row["signed_clearance_m"] is None:
            unknown.append(f"post{i+1}:clearance")
    short = rows[proposal.short_index]
    near_gap = short["rope_bottom_over_cap_near_m"]
    disk_gap = short["rope_bottom_over_cap_footprint_m"]
    breach_now = near_gap is not None and near_gap > 1e-9
    violation = breach_now or prefix_guard_violation is True
    if type(prefix_guard_violation) is not bool or guard_intervals_complete is not True:
        unknown.append("guard_history")
    if type(intact_projection) is not bool:
        unknown.append("projection_integrity")
    projected = all(row["full_turn"] for row in rows)
    geometry = all(row["near_turn_goal"] for row in rows) and intact_projection is True
    liveness = ("winding_candidate" if geometry else "projected_only" if projected
                else "partial" if any(row["full_turn"] for row in rows) else "no_full_post")
    outcome = ("guard_violation" if violation else "unclear" if unknown
               else "sampled_winding_goal" if geometry else "horizon" if horizon else "open")
    return dict(outcome=outcome, posts=rows, short_post=proposal.short_index + 1,
                guard_violation=violation, short_cap_overflight=disk_gap is not None and disk_gap > 1e-9,
                liveness=liveness, horizon=horizon, stalled=stalled, unknown=tuple(unknown))
