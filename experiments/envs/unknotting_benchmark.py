"""BT-07 geometric start proposals and conservative knot-gone witness.

Segment integrity, projection diagrams and the Fox obstruction follow the
retained seq098 control audit. The native reward and live scorer are untouched.
"""

from bisect import bisect_right
from dataclasses import dataclass
import math
import os
from pathlib import Path
import random


ROPE_RADIUS_M = .010
AUTHOR_GRASP = (2, 37)
AUTHOR_OFFSET = (0., 0., .012)
STARTS = {"author": (0., 0., 0.), "left": (-.035, 0., 0.),
          "right": (.035, 0., 0.), "turned": (0., 0., 20.)}
TYPES = ("overhand", "figure8", "double_loop", "loose_loop")
TIGHTNESS_M = {"loose": .053, "medium": .047, "tight": .041}
TAIL_M = {"short": .075, "long": .115}
SPLITS = dict(seen=(710101, 710102, 710103), dev=(710201, 710202, 710203),
              heldout=(710301, 710302, 710303))


@dataclass(frozen=True)
class UnknottingProposal:
    seed: int
    split: str
    knot: str
    tightness: str
    tails: str
    start: str
    grasp: str
    tail_separation_m: float
    hold_s: float
    tightening_fraction: float
    clearance_m: float
    tension_cap_n: float | None

    def rope_asset(self):
        if self.knot == "author":
            return "dlo-lab/ropes/ropec.npy"
        return str(Path(__file__).with_name("unknotting_shapes") /
                   f"{self.knot}_{self.tightness}_{self.tails}.npy")

    def placement(self):
        if self.start == "random":
            rng = random.Random(self.seed)
            x, y, yaw = rng.uniform(-.03,.03), rng.uniform(-.02,.02), rng.uniform(-15.,15.)
        else:
            x, y, yaw = STARTS[self.start]
        return (x,y,AUTHOR_OFFSET[2]), (0.,0.,yaw)

    def controls(self):
        return {"author": AUTHOR_GRASP, "other_tail": (3, 46), "outer_pair": (1, 48)}[self.grasp]


def load_proposal(seed):
    flag = os.getenv("DLOLAB_UNKNOTTING_VARIANTS", "0")
    if flag == "0":
        return None
    if flag != "1":
        raise ValueError("DLOLAB_UNKNOTTING_VARIANTS must be 0 or 1")

    def pick(key, default, values, cast=str):
        name = "DLOLAB_UNKNOTTING_" + key
        value = cast(os.getenv(name, default))
        if value not in values:
            raise ValueError(f"{name} must be one of {tuple(values)}")
        return value

    split = pick("SPLIT", "seen", SPLITS)
    if seed not in SPLITS[split]:
        raise ValueError("Seed must belong to the declared BT-07 split")
    knot = pick("KNOT_TYPE", "overhand", ("author", *TYPES))
    tightness = pick("TIGHTNESS", "medium", TIGHTNESS_M)
    tails = pick("TAILS", "long", TAIL_M)
    if knot == "author" and (tightness != "medium" or tails != "long"):
        raise ValueError("The exact author asset does not support core or tail rescaling")
    cap = os.getenv("DLOLAB_UNKNOTTING_TENSION_CAP_N")
    cap = None if cap is None else float(cap)
    if cap is not None and (not math.isfinite(cap) or cap <= 0.):
        raise ValueError("DLOLAB_UNKNOTTING_TENSION_CAP_N must be finite and positive")
    return UnknottingProposal(
        seed, split, knot, tightness, tails, pick("START", "author", (*STARTS, "random")),
        pick("GRASP", "author", ("author","other_tail","outer_pair")),
        pick("TAIL_SEPARATION_M", ".10", (.10,.15), float),
        pick("HOLD_S", "1", (1.,2.), float),
        pick("TIGHTEN_FRACTION", ".10", (.10,.20), float), .002, cap,
    )


def minus(a,b):
    return tuple(x-y for x,y in zip(a,b))


def add(a,b,t=1.):
    return tuple(x+t*y for x,y in zip(a,b))


def dot(a,b):
    return sum(x*y for x,y in zip(a,b))


def cross(a,b):
    return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])


def unit(a):
    return tuple(x/math.sqrt(dot(a,a)) for x in a)


def directions(count=16):
    return tuple((r*math.cos(t),r*math.sin(t),z)
                 for z,t in [(1-2*(j+.5)/count,j*math.pi*(3-math.sqrt(5))+.147)
                             for j in range(count)] for r in [math.sqrt(1-z*z)])


def length(curve):
    return sum(math.dist(a,b) for a,b in zip(curve,curve[1:]))


def core_tightening(curve, reference, first=12, last=37):
    """Inverse RMS-radius change on a fixed, inclusive material index window."""
    if len(curve)!=len(reference) or not (0 <= first < last < len(curve)):
        raise ValueError("Unbound core material window")
    def radius(points):
        core = points[first:last+1]
        centre = [sum(axis)/len(core) for axis in zip(*core)]
        return math.sqrt(sum(math.dist(p,centre)**2 for p in core)/len(core))
    baseline,current = radius(reference),radius(curve)
    if not (math.isfinite(baseline) and math.isfinite(current) and min(baseline,current)>1e-6):
        return None
    return baseline/current-1.


def pairs(curve, closed=False):
    edges = list(zip(curve,curve[1:]+curve[:1])) if closed else list(zip(curve,curve[1:]))
    for i,(a,b) in enumerate(edges):
        for j in range(i+2,len(edges)):
            if not (closed and i==0 and j==len(edges)-1):
                yield i,j,a,b,*edges[j]


def _point_gap(p,a,b):
    d = minus(b,a)
    q = dot(d,d)
    t = max(0.,min(1.,dot(minus(p,a),d)/q)) if q else 0.
    return math.dist(p,add(a,d,t))


def edge_gap(a,b,c,d):
    u,v,w = minus(b,a),minus(d,c),minus(a,c)
    s,t,q = dot(u,u),dot(v,v),dot(u,v)
    det = s*t-q*q
    nearest = min(_point_gap(a,c,d),_point_gap(b,c,d),_point_gap(c,a,b),_point_gap(d,a,b))
    if det > 1e-24:
        i = (q*dot(v,w)-t*dot(u,w))/det
        j = (s*dot(v,w)-q*dot(u,w))/det
        if 0 <= i <= 1 and 0 <= j <= 1:
            nearest = min(nearest,math.dist(add(a,u,i),add(c,v,j)))
    return nearest


def diagram(curve, direction, closed=False):
    z = unit(direction)
    x = unit(cross(z,(0.,0.,1.) if abs(z[2]) < .95 else (0.,1.,0.)))
    y = cross(z,x)
    p = [(dot(q,x),dot(q,y),dot(q,z)) for q in curve]
    if any(math.dist(a[:2],b[:2]) < 1e-8 for a,b in zip(p,p[1:])):
        return None
    # Adjacent retracing is singular even when the nonadjacent test has no hit.
    for a,b,c in zip(p,p[1:],p[2:]):
        u,v = minus(a,b),minus(c,b)
        if abs(u[0]*v[1]-u[1]*v[0]) < 1e-12 and u[0]*v[0]+u[1]*v[1] > 0:
            return None
    hits = []
    for i,j,a,b,c,d in pairs(p,closed):
        if any(max(a[k],b[k])+1e-10 < min(c[k],d[k]) or
               max(c[k],d[k])+1e-10 < min(a[k],b[k]) for k in (0,1)):
            continue
        r,s,w = minus(b,a),minus(d,c),minus(c,a)
        det = r[0]*s[1]-r[1]*s[0]
        if abs(det) < 1e-12:
            if abs(w[0]*r[1]-w[1]*r[0]) < 1e-10:
                return None
            continue
        t = (w[0]*s[1]-w[1]*s[0])/det
        u = (w[0]*r[1]-w[1]*r[0])/det
        if not (-1e-8 <= t <= 1+1e-8 and -1e-8 <= u <= 1+1e-8):
            continue
        if min(t,u,1-t,1-u) < 1e-8:
            return None
        depth = (a[2]+t*r[2])-(c[2]+u*s[2])
        if abs(depth) < 1e-6:
            return None
        hits.append((j+u,i+t) if depth>0 else (i+t,j+u))
    positions = sorted(x for h in hits for x in h)
    return None if any(y-x < 1e-8 for x,y in zip(positions,positions[1:])) else hits


def _rank(rows,p):
    rows = [[q%p for q in row] for row in rows]
    pivot = 0
    for col in range(len(rows)):
        i = next((i for i in range(pivot,len(rows)) if rows[i][col]),None)
        if i is None:
            continue
        rows[i],rows[pivot] = rows[pivot],rows[i]
        scale = pow(rows[pivot][col],-1,p)
        for j in range(pivot+1,len(rows)):
            factor = rows[j][col]*scale
            if factor:
                rows[j] = [(a-factor*b)%p for a,b in zip(rows[j],rows[pivot])]
        pivot += 1
    return pivot


def fox(hits):
    hits = sorted(hits)
    n = len(hits)
    if not n:
        return ()
    under = [a for a,_ in hits]
    matrix = []
    for i,(_,over) in enumerate(hits):
        row = [0]*n
        row[i] += 1
        row[(i-1)%n] += 1
        row[(bisect_right(under,over)-1)%n] -= 2
        matrix.append(row)
    return tuple(p for p in (3,5) if n-_rank(matrix,p) > 1)


def _closure_votes(curve, fixed):
    far = 12 * max(math.dist(v,curve[0]) for v in curve)
    valid = obstructed = 0
    for direction in fixed:
        closed = curve+[add(curve[-1],direction,far),add(curve[0],direction,far)]
        # Only added closure edges need a renewed 3D integrity test.
        if any(edge_gap(a,b,c,d) < 1e-6 for i,j,a,b,c,d in pairs(closed,True)
               if j >= len(curve)-1):
            continue
        hits = diagram(closed, (.373,.651,.661), True)
        if hits is not None:
            valid += 1
            obstructed += bool(fox(hits))
    return valid, obstructed


def geometry(curve, *, expected_vertices, rest_m):
    """Static whole-curve certificate; no release or physical knot label."""
    if (len(curve)!=expected_vertices or len(curve)<4 or not math.isfinite(rest_m) or rest_m<=0
            or any(len(v)!=3 or not all(math.isfinite(x) for x in v) for v in curve)):
        return dict(state="unclear", reason="ordered_geometry")
    curve = list(curve)
    arc = [0.]
    for a,b in zip(curve,curve[1:]):
        edge = math.dist(a,b)
        if edge < 1e-6:
            return dict(state="unclear", reason="short_edge")
        arc.append(arc[-1]+edge)
    gaps = [(i,j,edge_gap(a,b,c,d)) for i,j,a,b,c,d in pairs(curve)]
    gap = min(d for _,_,d in gaps)
    nonlocal_gap = min((d for i,j,d in gaps if arc[j]-arc[i+1] >= .04),default=math.inf)
    readback = dict(length_m=arc[-1], tail_span_m=math.dist(curve[0],curve[-1]),
                    centreline_gap_m=gap, nonlocal_surface_gap_m=nonlocal_gap-2*ROPE_RADIUS_M)
    if gap < 1e-6:
        return dict(readback,state="invalid", reason="nonadjacent_intersection")
    if abs(arc[-1]-rest_m) > .02*rest_m or not math.isfinite(nonlocal_gap):
        return dict(readback,state="unclear", reason="length_or_nonlocal_support")
    if nonlocal_gap < 2*ROPE_RADIUS_M-1e-6:
        return dict(readback,state="blocked", reason="nonlocal_tube_overlap")
    fixed = directions()
    views = [diag for d in fixed if (diag:=diagram(curve,d)) is not None]
    simple = sum(not hits for hits in views)
    valid, obstructed = _closure_votes(curve,fixed)
    readback.update(simple_views=simple, valid_views=len(views), valid_closures=valid, obstructed_closures=obstructed)
    if obstructed:
        return dict(readback,state="blocked", reason="closure_obstruction")
    if simple < 2 or valid < 12:
        return dict(readback,state="unclear", reason="no_robust_projection_witness")
    return dict(readback,state="open_certificate", reason="disjoint_projections_and_no_detected_obstruction")


def assess(protocol, readback, *, dt_s, prior_hold_s, engaged, interval_complete, tension_n,
           forbidden_contact, clearance_m, tightness_increase, prior_violation, horizon,
           began_knotted, previous_eligible, prior_unclear):
    """Advance one timer using a precomputed geometric witness and actual safety channels."""
    def measured(v):
        return type(v) in (int,float) and math.isfinite(v)
    unknown, violations = [], []
    if type(forbidden_contact) is not bool or type(prior_violation) is not bool:
        unknown.append("attributed_contact_history")
    if forbidden_contact is True:
        violations.append("contact")
    if not measured(clearance_m):
        unknown.append("signed_clearance")
    elif clearance_m <= protocol.clearance_m:
        violations.append("clearance")
    if not measured(tension_n) or tension_n<0 or protocol.tension_cap_n is None:
        unknown.append("tension_or_cap")
    elif tension_n > protocol.tension_cap_n:
        violations.append("tension")
    if not measured(tightness_increase):
        unknown.append("same_core_tightness")
    elif tightness_increase > protocol.tightening_fraction:
        violations.append("tightening")
    if readback["state"]=="invalid":
        violations.append("self_intersection")
    if readback["state"]=="unclear":
        unknown.append("topology")
    if type(engaged) is not bool or type(began_knotted) is not bool or interval_complete is not True:
        unknown.append("grasp_start_or_bridge")
    if type(previous_eligible) is not bool or prior_unclear is not False:
        unknown.append("prefix_or_prior_unclear")
    if not measured(dt_s) or dt_s<=0 or not measured(prior_hold_s) or prior_hold_s<0:
        unknown.append("clock")
    violated = bool(violations) or prior_violation is True
    geometry_pass = readback["state"]=="open_certificate" and readback["tail_span_m"]>=protocol.tail_separation_m
    eligible = geometry_pass and not unknown and not violated and engaged is True
    # First eligible pose starts the timer. An actual covered interval advances it.
    hold = prior_hold_s + dt_s if eligible and previous_eligible else 0.
    outcome = ("violation" if violated else "unclear" if unknown else
               "engaged_knot_gone" if eligible and hold>=protocol.hold_s-1e-9 and began_knotted is True else
               "no_knot_control" if eligible and hold>=protocol.hold_s-1e-9 else "horizon" if horizon else "open")
    return dict(outcome=outcome, geometry_pass=geometry_pass, eligible=eligible,
                hold_s=hold, violations=tuple(violations),
                unknown=tuple(unknown), horizon=horizon)
