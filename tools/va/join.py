"""Find unique, exact-range candidates in a single capture and its kernel journal."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import re
import sys
from capture import snapshot, validate
from history import Client


types = ("VA overlap", "VA map rejected", "DMA lineage", "DMA map rejected")
pattern = re.compile(r"NVRM: .*?(" + "|".join(types) + r"): (.*)")


def records(lines, orphaned=None):
    pending = []
    def discard():
        if orphaned is not None:
            for fields in pending:
                address = fields.get("va") or fields.get("range") or fields.get("request")
                if not address:
                    raise ValueError("incomplete journal address")
                orphaned.add(int(address.split("-")[0],16))
        pending.clear()
    for line in lines:
        match = pattern.search(line)
        if not match:
            continue
        kind, data = match.groups()
        fields = {}
        for token in data.split():
            name, sep, value = token.partition("=")
            if not sep or name in fields:
                raise ValueError("invalid or duplicate journal field")
            fields[name] = value
        if kind != types[len(pending)]:
            discard()
            if kind != types[0]:
                pending.append(fields)
                discard()
                continue
        pending.append(fields)
        if len(pending) == 4:
            yield pending
            pending = []
    discard()


def event_key(e):
    return e.client,e.device,e.dma,e.mem,e.offset,e.size


def correlate(events, lines):
    # Count all transport-successful 1f MAPs, including those omitted by history.
    counts = Counter(event_key(e) for e in events if e.op=="M" and not e.rm and e.status==31)
    clients = defaultdict(Client)
    candidates = {}
    for e in events:
        result = clients[e.pid,e.client].process(e)
        if result and result["result"] == "refused_1f" and counts[event_key(e)] == 1:
            candidates[event_key(e)] = result
    hits = defaultdict(list)
    orphaned = set()
    for overlap,attrs,lineage,dma in records(lines,orphaned):
        try:
            key = tuple(int(dma[k],16) for k in ("client","device","mapper","memory"))
            key += int(lineage["src"],16),int(lineage["len"],16)
            row = candidates.get(key)
            if row is None:
                continue
            lo = row["live_va"]
            extent = f"{lo:x}-{lo+row['size']-1:x}"
            if not (overlap["request"] == overlap["live"] == attrs["range"] == dma["dma"] == extent
                    and overlap["vas"] == attrs["vas"] == dma["vas"]
                    and attrs["status"] == dma["status"] == "1f" and dma["sameMapperHit"] == "1"
                    and lineage["mapper"] == dma["mapper"] and lineage["client"] == dma["client"]
                    and int(lineage["va"],16) == int(dma["va"],16) == lo
                    and int(lineage["old"]) and int(lineage["oldSrc"],16) == row["offset"]
                    and int(lineage["oldLen"],16) == row["size"]):
                continue
            agrees = all(int(lineage["xorFlags"+suffix],16) ==
                         row["old_flags"+suffix] ^ row["new_flags"+suffix] for suffix in ("","2"))
            hits[key].append(dict(row,vas=int(dma["vas"]),attrs=attrs,lineage=lineage,
                                  dma_report=dma,xor_agrees=agrees))
        except KeyError:
            # Earlier revisions do not report all correlation fields.
            continue
    return [group[0] for group in hits.values()
            if len(group)==1 and group[0]["live_va"] not in orphaned]


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("before","after","journal"):
        cli.add_argument(name,type=Path)
    args = cli.parse_args()
    events = validate(sys.stdin,snapshot(args.before),snapshot(args.after))
    with args.journal.open() as stream:
        for row in correlate(events,stream):
            print(json.dumps(row))
