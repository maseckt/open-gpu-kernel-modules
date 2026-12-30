"""Offline analysis of a complete, unfiltered nvidia_va capture."""
import json
import sys
from collections import defaultdict
from dataclasses import dataclass


@dataclass(slots=True)
class Event:
    begin: int
    end: int
    ns: int
    op: str
    pid: int
    tid: int
    client: int
    device: int
    dma: int
    mem: int
    offset: int
    size: int
    va: int
    out: int
    flags: int
    flags2: int
    kind: int
    status: int
    rm: int

    @property
    def backing(self):
        return self.device, self.mem, self.offset, self.size


def parse(lines):
    rows = []
    for line in lines:
        if "LOST " in line:
            raise ValueError("lost tracing events")
        if "nvidia_va:" not in line:
            continue
        fields = {}
        for token in line.split("nvidia_va:", 1)[1].split():
            k, v = token.split("=")
            if k in fields:
                raise ValueError("duplicate field")
            fields[k] = v if k == "op" else int(v, 16)
        e = Event(**fields)
        if e.op not in ("M","U","F") or e.begin >= e.end:
            raise ValueError("invalid event")
        rows.append(e)
    if not rows:
        raise ValueError("no nvidia_va events")
    ticks = sorted(t for e in rows for t in (e.begin,e.end))
    if any(t != i for i,t in enumerate(ticks, ticks[0])):
        raise ValueError("incomplete or duplicated sequence")
    return sorted(rows, key=lambda e:e.begin)


class Client:
    def __init__(self):
        self.live = {}
        self.retired = {}
        self.pending = {}
        self.unknown = set()
        self.generations = defaultdict(int)
        self.until = {}
        self.device_until = {}
        self.client_until = 0
        self.last_end = 0
        self.by_handle = defaultdict(set)
        self.retired_keys = defaultdict(set)

    def forget(self,d):
        old = self.live.pop(d,None)
        if old:
            for h in (old.mem,old.device):
                self.by_handle[h].discard(d)
        self.pending.pop(d,None)
        return old

    def retire(self, dma):
        old = self.forget(dma)
        if old is not None:
            key = old.backing,old.out
            self.retired[key] = old
            for h in (old.mem,old.device):
                self.retired_keys[h].add(key)

    def process(self, e):
        d = e.dma
        # A concurrent operation on the same mapper or a free touching
        # the same object makes completion order insufficient evidence.
        handles = {d,e.mem} - {0} if e.op != "F" else {d}
        if d in self.live:
            handles.add(self.live[d].mem)
        overlap = self.client_until > e.begin or any(self.until.get(h,0) > e.begin for h in handles)
        if e.op == "F":
            overlap |= self.device_until.get(d,0) > e.begin
            if d == e.client:
                overlap |= self.last_end > e.begin
                self.client_until = max(self.client_until,e.end)
        else:
            overlap |= self.until.get(e.device,0) > e.begin
            self.device_until[e.device] = max(e.end,self.device_until.get(e.device,0))
        self.last_end = max(self.last_end,e.end)
        for h in handles:
            self.until[h] = max(e.end,self.until.get(h,0))
        if overlap or e.rm:
            self.unknown.update(self.live)
            self.live.clear()
            self.by_handle.clear()
            self.retired_keys.clear()
            self.retired.clear()
            self.pending.clear()
            self.unknown.add(d)
            return
        if e.op == "F":
            if e.status:
                return
            if d == e.client:
                self.__init__()
                self.client_until = e.end
                return
            self.retire(d)
            self.unknown.discard(d)
            self.generations[d] += 1
            for h in self.by_handle.pop(d, set()):
                self.forget(h)
            for key in self.retired_keys.pop(d, set()):
                del self.retired[key]
                for h in key[0][:2]:
                    self.retired_keys[h].discard(key)
            return
        if d in self.unknown:
            return
        old = self.live.get(d)
        miss = self.pending.pop(d,None)
        if e.op == "U":
            if old is None:
                return
            if (e.status == 0x57 and e.device == old.device and e.mem in (0,old.mem)
                    and e.size in (0,old.size) and not old.out <= e.va < old.out+old.size):
                self.pending[d] = e
            elif e.status == 0 and e.va == old.out and e.size in (0,old.size):
                self.retire(d)
            elif e.status in (0,0x57):
                self.unknown.add(d)
                self.forget(d)
            return
        result = None
        if (old and miss and miss.tid == e.tid and old.backing == e.backing
                and e.va in (0,old.out)):
            temp = self.retired.get((old.backing,miss.va))
            result = dict(pid=e.pid, tid=e.tid, client=e.client, dma=d,
                          generation=self.generations[d], mem=e.mem,
                          mem_generation=self.generations[e.mem], offset=e.offset,
                          size=e.size, live_va=old.out, missed_va=miss.va,
                          old_flags=old.flags, new_flags=e.flags,
                          old_flags2=old.flags2, new_flags2=e.flags2,
                          old_kind=old.kind, new_kind=e.kind,
                          transition=old.flags==0 and e.flags==0x40000208,
                          temporary=bool(temp and temp.dma!=d and temp.end<old.begin),
                          map_seq=old.begin, miss_seq=miss.begin, retry_seq=e.begin,
                          result={0:"accepted",0x1f:"refused_1f"}.get(e.status,"other"),
                          status=e.status, ns=e.ns, miss_to_end_ns=e.ns-miss.ns)
        if e.status == 0:
            if old or not e.size:
                self.unknown.add(d)
                self.forget(d)
            else:
                self.live[d] = e
                for h in (e.device,e.mem):
                    self.by_handle[h].add(d)
        return result


def analyze(lines):
    clients = defaultdict(Client)
    results = []
    for e in parse(lines):
        result = clients[e.pid,e.client].process(e)
        if result:
            results.append(result)
    return results


if __name__ == "__main__":
    for row in analyze(sys.stdin):
        print(json.dumps(row))
