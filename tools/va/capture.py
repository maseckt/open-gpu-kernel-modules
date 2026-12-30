"""Check saved per-CPU tracefs stats against a stopped, single-event trace."""
from collections import Counter
from pathlib import Path
import argparse
import re
import sys
from history import parse


def entries(text):
    required = {"entries", "overrun", "commit overrun", "dropped events", "read events"}
    counters = {}
    for line in text.splitlines():
        name, _, value = line.partition(":")
        name = name.strip()
        if name not in required:
            continue
        if name in counters or not value.strip().isdecimal():
            raise ValueError(f"invalid counter: {name}")
        counters[name] = int(value)
    if counters.keys() != required:
        raise ValueError("incomplete tracefs stats")
    count = counters.pop("entries")
    if any(counters.values()):
        raise ValueError("trace overwritten, dropped or consumed")
    return count


def validate(lines, before, after):
    if not before or before.keys() != after.keys():
        raise ValueError("inconsistent CPU snapshots")
    if any(entries(text) for text in before.values()):
        raise ValueError("capture must start with an empty buffer")
    expected = {cpu: entries(text) for cpu,text in after.items()}
    seen = Counter()

    def counted():
        for line in lines:
            if "nvidia_va:" in line:
                cpus = re.findall(r"\[([0-9]+)\]", line.split("nvidia_va:",1)[0])
                if not cpus:
                    raise ValueError("missing trace CPU")
                seen[f"cpu{int(cpus[-1])}"] += 1
            yield line

    rows = parse(counted())
    if seen.keys() - expected.keys() or any(seen[c] != n for c,n in expected.items()):
        raise ValueError("event counts disagree with per-CPU buffers")
    return rows


def snapshot(path):
    return {f.parent.name:f.read_text() for f in path.glob("cpu[0-9]*/stats")}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("before",type=Path)
    cli.add_argument("after",type=Path)
    args = cli.parse_args()
    rows = validate(sys.stdin,snapshot(args.before),snapshot(args.after))
    print(f"events={len(rows)} first={rows[0].begin:x} last={max(r.end for r in rows):x}")
