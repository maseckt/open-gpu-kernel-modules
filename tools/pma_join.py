"""Join one module lifetime from stdin. Emit only diagnostic counters."""
import argparse
import json
import re
import sys
from pma_sample import decode

marker = re.compile(r"PMA (search|retry|eviction|sample|range):")

def check(ok, reason):
    if not ok:
        raise ValueError(reason)

def collect(lines, keep_valid):
    groups = {}
    for lineno,line in enumerate(lines,1):
        match = marker.search(line)
        if not match:
            continue
        kind = match[1]
        pairs = re.findall(r"(\w+)=([^\s]+)", line[match.end():])
        f = dict(pairs)
        try:
            check(len(f)==len(pairs) and not marker.search(line,match.end()), "mixed records")
            bucket, report = int(f["bucket"]), int(f["report"])
            check(bucket in (0,1) and 1<=report<=32, "invalid report")
        except (KeyError, ValueError):
            if not keep_valid:
                raise ValueError(f"invalid record at line {lineno}") from None
            print(f"Skipped line {lineno}",file=sys.stderr)
            continue
        group = groups.setdefault((bucket,report), {})
        check(kind not in group, f"ambiguous {kind} for {bucket}:{report}")
        group[kind] = f
    return groups

def join(lines, keep_valid=False):
    for (bucket,report), group in sorted(collect(lines,keep_valid).items()):
        try:
            yield summarize(bucket,report,group)
        except (KeyError, ValueError):
            if not keep_valid:
                raise ValueError(f"invalid report {bucket}:{report}") from None
            print(f"Skipped report {bucket}:{report}",file=sys.stderr)

def counters(fields, keys):
    values = {key: int(fields[key]) for key in keys.split()}
    check(all(0 <= v < 1 << 64 for v in values.values()), "invalid counter")
    return values


def range_metrics(fields, sample, retry):
    metrics = counters(fields, "groups2m ready longest withEvict longestEvict ifScrubDone longestScrub reads")
    n = metrics["groups2m"]
    check(1 <= n <= 4096 and 0 < metrics["reads"] <= 7 * 2049, "invalid range")
    for count, run in (("ready", "longest"), ("withEvict", "longestEvict"), ("ifScrubDone", "longestScrub")):
        c, length = metrics[count], metrics[run]
        check(length <= c <= n and c <= length * (n - c + 1), "invalid run")
        check(c >= metrics["ready"] and length >= metrics["longest"], "inconsistent projection")
    if sample and retry:
        lo, hi = retry["lo"], retry["hi"]
        first = lo + ((-sample["phase"] - lo) & 31)
        check(hi - lo < 131072 and (hi - first + 1) // 32 == n, "range geometry")
        words = (first + 32 * n - 1) // 64 - first // 64 + 1
        check(words <= metrics["reads"] <= 7 * words, "invalid bitmap reads")
        for local, total in (("groups2m", "ready"), ("with_evict2m", "withEvict"), ("if_scrub_done2m", "ifScrubDone")):
            check(sample[local] <= metrics[total], "sample contradicts range")
    return metrics


def summarize(bucket, report, group):
    row = dict(bucket=bucket, report=report)
    check(len({int(f["tid"]) for k, f in group.items()}) <= 1, "mixed PMA threads")
    regions = {int(f["reg"]) for k, f in group.items() if k in ("sample", "range")}
    if "retry" in group:
        regions.add(int(group["retry"]["firstReg"]))
    check(len(regions) <= 1, "mixed regions")
    if regions:
        row["first_region"] = regions.pop()
    if "search" in group:
        search = group["search"]
        row["pma_status"] = int(search["status"], 16)
        row["request"] = counters(search, "count page align scans waits evicts passes freeFrames protected")
        row["scrub_status"] = int(search["scrub"], 16) if row["request"]["waits"] else None
        row["eviction_status"] = int(search["eviction"], 16) if row["request"]["evicts"] else None
    if "eviction" in group:
        row["eviction"] = counters(group["eviction"], "predictExit searches misses span alignMiss localSkip")
    if "retry" in group:
        r = group["retry"]
        row["candidates"] = int(r["candidates"])
        row["retry"] = counters(r, "lo hi pad evictScans scrubItems empty loops late copied")
        row["retry"].update(blocked=int(r["blocked"], 16), evictBlocked=int(r["evictBlocked"], 16))
    if "sample" in group:
        row["sample"] = decode(group["sample"])
        if "retry" in group:
            lo, hi = row["retry"]["lo"], row["retry"]["hi"]
            frame = row["sample"]["blocker"]
            start = frame & ~63
            check(0 <= lo <= frame <= hi, "blocker outside search")
            check(row["sample"]["start"] == max(start, lo) and
                  row["sample"]["end_exclusive"] == min(start + 64, hi + 1), "sample bounds")
    if "range" in group:
        row["first_pass"] = range_metrics(group["range"], row.get("sample"), row.get("retry"))
    row["missing"] = sorted({"search", "retry", "eviction", "sample", "range"} - group.keys())
    return row

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--keep-valid",action="store_true",help="Skip malformed records, but reject ambiguous report IDs")
    try:
        rows = list(join(sys.stdin,parser.parse_args().keep_valid))
    except (ValueError, KeyError) as error:
        raise SystemExit(f"Invalid trace: {error}")
    for row in rows:
        print(json.dumps(row,sort_keys=True))
