import unittest
from history import analyze


def event(op="M", **changes):
    row = dict(op=op, pid=10, tid=11, client=1, device=2, dma=3, mem=4,
               offset=0, size=65536 if op == "M" else 0, va=0x20000,
               out=0x20000, flags=0, flags2=0, kind=0, status=0, rm=0)
    row.update(changes)
    return row


def run(rows):
    lines = []
    for i, row in enumerate(rows):
        record = dict(begin=2*i+1, end=2*i+2, ns=1000*i)
        record.update(row)
        lines.append("task: nvidia_va: " + " ".join(
            f"{k}={v:x}" if isinstance(v, int) else f"{k}={v}" for k,v in record.items()))
    return analyze(reversed(lines))


class History(unittest.TestCase):
    def setUp(self):
        self.rows = [event(dma=7, out=0x30000), event("F", dma=7), event(),
                     event("U", va=0x30000, status=0x57),
                     event(flags=0x40000208, flags2=3, status=0x1f)]

    def test_move(self):
        r, = run(self.rows)
        self.assertEqual((r["temporary"], r["transition"], r["result"]), (True, True, "refused_1f"))
        self.assertEqual(r["new_flags2"], 3)
        self.assertEqual(r["miss_to_end_ns"],1000)

    def test_parallel_unrelated_object(self):
        extra = event(dma=82, mem=72, begin=6,end=7)
        self.rows[2].update(begin=5,end=8)
        r, = run(self.rows[:3]+[extra]+self.rows[3:])
        self.assertTrue(r["temporary"])

    def test_free_client_in_flight(self):
        extra = event("F", dma=1, begin=5,end=8)
        self.rows[2].update(begin=6,end=7)
        self.assertFalse(run(self.rows[:2]+[extra]+self.rows[2:]))

    def test_different_unmap_memory(self):
        self.rows[3]["mem"] = 99
        self.assertFalse(run(self.rows))

    def test_loss_marker(self):
        with self.assertRaises(ValueError):
            analyze(["CPU:3 [LOST 2 EVENTS]"])

    def test_controls(self):
        for field in ("device", "tid", "dma", "mem", "offset", "size", "pid", "client"):
            with self.subTest(field=field):
                last = self.rows[-1].copy()
                last[field] += 1
                self.assertFalse(run(self.rows[:-1]+[last]))

    def test_free_and_reuse(self):
        for handle in (1, 2, 4):
            with self.subTest(handle=handle):
                r, = run(self.rows[:2]+[event("F", dma=handle)]+self.rows[2:])
                self.assertFalse(r["temporary"])

    def test_ambiguous(self):
        for extra in (event(out=0x50000), event("U", size=4096),
                      event("U", va=0x21000, size=65536), event("F"), event(rm=1)):
            self.assertFalse(run(self.rows[:3]+[extra]+self.rows[3:]))

    def test_gap_and_overlap(self):
        self.rows[1].update(begin=4, end=5)
        with self.assertRaises(ValueError):
            run(self.rows)
        self.rows[1].update(begin=3, end=6)
        self.rows[2].update(begin=4, end=5)
        self.assertFalse(run(self.rows))

    def test_accepted_control(self):
        self.rows[-1].update(status=0, flags=0)
        r, = run(self.rows)
        self.assertEqual((r["result"],r["transition"]), ("accepted",False))

    def test_next_attempt(self):
        self.assertFalse(run(self.rows[:-1]+[event(mem=99,status=1)]+self.rows[-1:]))

    def test_unknown_free_does_not_remove_live(self):
        r, = run(self.rows[:3]+[event("F",status=1)]+self.rows[3:])
        self.assertTrue(r["temporary"])
