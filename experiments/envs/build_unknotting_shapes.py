"""Generate the named BT-07 construction proposals without Genesis or NumPy."""

import itertools
import math
from pathlib import Path
import struct

from unknotting_benchmark import TAIL_M, TIGHTNESS_M, TYPES, add, length, minus, unit


def skeleton(kind, radius, t):
    if kind == "loose_loop":
        return radius*math.cos(t), radius*math.sin(t), 0.
    if kind == "figure8":
        # Standard figure-eight parameterization, truncated before opening the tails.
        r = radius * (1 + .48*math.cos(2*t))
        return r*math.cos(3*t), r*math.sin(3*t), .82*radius*math.sin(4*t)
    frequency = 3 if kind == "overhand" else 5
    r = radius * (1 + .58*math.cos(frequency*t))
    return r*math.cos(2*t), r*math.sin(2*t), .82*radius*math.sin(frequency*t)


def resample(curve, count=50):
    spacing = length(curve)/(count-1)
    out = [curve[0]]
    distance = 0.
    for a,b in zip(curve,curve[1:]):
        edge = math.dist(a,b)
        while len(out)<count-1 and len(out)*spacing<=distance+edge:
            t = (len(out)*spacing-distance)/edge
            out.append(add(a,minus(b,a),t))
        distance += edge
    return out+[curve[-1]]


def shape(kind, tightness, tails):
    radius = TIGHTNESS_M[tightness] * (1.4 if kind == "loose_loop" else 1.)
    tail = TAIL_M[tails]
    # A gap and outward tails preserve clearance. Tangent extensions made the
    # tails re-enter the core on the constructed geometry.
    start, cut, slope = {
        "overhand": (.70,.50,1.),
        "figure8": (.40,1.00,.40),
        "double_loop": (.17,.50,.40),
        "loose_loop": (.40,1.00,.40),
    }[kind]
    span = math.tau-cut
    core = [skeleton(kind,radius,start+span*i/1200) for i in range(1201)]
    def endpoint(p):
        x,y,_ = p
        r = math.hypot(x,y)
        return add(p,unit((x/r,y/r,slope)),tail)
    p0,p1 = endpoint(core[0]),endpoint(core[-1])
    points = resample([p0]+core+[p1])
    floor = min(z for _,_,z in points)
    return [(.67+y,-.18-x,z-floor) for x,y,z in points]


def dump(points):
    header = "{'descr': '<f8', 'fortran_order': False, 'shape': (50, 3), }"
    fill = (-(10+len(header)+1)) % 64
    header = (header + " "*fill + "\n").encode("ascii")
    return b"\x93NUMPY\x01\x00"+struct.pack("<H",len(header))+header+b"".join(
        struct.pack("<ddd",*p) for p in points)


def main():
    folder = Path(__file__).with_name("unknotting_shapes")
    folder.mkdir(exist_ok=True)
    for kind,tightness,tails in itertools.product(TYPES,TIGHTNESS_M,TAIL_M):
        (folder/f"{kind}_{tightness}_{tails}.npy").write_bytes(dump(shape(kind,tightness,tails)))


if __name__=="__main__":
    main()
