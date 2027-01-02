"""Decode PMA sample records from stdin. Offsets are relative to the region."""
import sys
from itertools import groupby

UNPIN, SCRUB, PERSISTENT = 1, 8, 16


def decode(fields):
    frame, phase = int(fields["frame"]), int(fields["phase"])
    mask = int(fields["mask"],16)
    keys = "unpin pin evicting scrub persistent reuse blacklist".split()
    planes = [int(fields[k],16) for k in keys]
    if not (0 < mask < 1<<64 and frame >= 0 and 0 <= phase < 32):
        raise ValueError("invalid sample range")
    lo, hi = (mask & -mask).bit_length()-1, mask.bit_length()
    if mask != (1<<hi)-(1<<lo) or any(v & ~mask for v in planes):
        raise ValueError("invalid plane or mask")
    states = [sum(((v>>i)&1)<<k for k,v in enumerate(planes)) for i in range(64)]
    if not states[frame%64] & ~(UNPIN|PERSISTENT):
        raise ValueError("missing eviction blocker")
    first = lo + (-(phase + lo) % 32)
    def groups(ignore):
        return sum(all(not (v & ~ignore) for v in states[i:i+32])
                   for i in range(first, hi - 31, 32))

    free = [sum(1 for _ in run) for occupied, run in groupby(states[lo:hi], bool) if not occupied]
    start = frame//64*64
    result = dict(region=int(fields["reg"]), start=start+lo, end_exclusive=start+hi,
                  blocker=frame, phase=phase, free_frames=sum(free),
                  longest_frames=max(free, default=0), groups2m=groups(0),
                  with_evict2m=groups(UNPIN | PERSISTENT), if_scrub_done2m=groups(SCRUB), rows=[])
    symbols = ".uP"
    for row in range((phase+lo)//32,(phase+hi+31)//32):
        cells = []
        for i in range(row*32-phase,(row+1)*32-phase):
            if not lo<=i<hi:
                cells.append(" ")
                continue
            v=states[i]
            cells.append(symbols[v] if v<3 else {4:"E",8:"S",16:"p",32:"N",64:"B"}.get(v,"+"))
        result["rows"].append("".join(cells))
    return result

if __name__ == "__main__":
    import json
    for i,line in enumerate(sys.stdin,1):
        if "PMA sample:" in line:
            try:
                fields = dict(item.split("=",1) for item in line.split("PMA sample:",1)[1].split())
                print(json.dumps(dict(bucket=int(fields["bucket"]), report=int(fields["report"]), **decode(fields))))
            except (KeyError,ValueError):
                raise SystemExit(f"Invalid PMA sample at line {i}")
