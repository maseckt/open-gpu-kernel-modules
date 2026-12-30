import unittest
from test_history import event
from capture import validate


def stats(n=0):
    return f"entries: {n}\noverrun: 0\ncommit overrun: 0\ndropped events: 0\nread events: 0\n"


class Capture(unittest.TestCase):
    def setUp(self):
        self.before = {"cpu0": stats(), "cpu1": stats()}
        self.after = {"cpu0": stats(1), "cpu1": stats(2)}
        self.rows = []
        for i in range(3):
            fields = dict(begin=7+i*2, end=8+i*2, ns=100+i, **event())
            self.rows.append("t [001] nvidia_va: " + " ".join(
                f"{k}={v:x}" if isinstance(v,int) else f"{k}={v}" for k,v in fields.items()))
        self.rows[0] = self.rows[0].replace("[001]", "[000]")

    def test_complete(self):
        self.assertEqual(len(validate(self.rows[::-1], self.before, self.after)),3)

    def test_boundaries(self):
        for rows in [self.rows[1:], self.rows[:-1], self.rows[::2]]:
            with self.subTest(rows=len(rows)), self.assertRaises(ValueError):
                validate(rows,self.before,self.after)

    def test_counters(self):
        for key in ["overrun","commit overrun","dropped events","read events"]:
            for snapshot in (self.before,self.after):
                with self.subTest(key=key), self.assertRaises(ValueError):
                    bad=dict(snapshot)
                    bad["cpu1"]=bad["cpu1"].replace(key+": 0",key+": 1")
                    validate(self.rows,bad if snapshot is self.before else self.before,
                             bad if snapshot is self.after else self.after)

    def test_ambiguous_snapshot(self):
        for after in [{}, {"cpu0":stats(3)}, {"cpu0":stats(2),"cpu1":stats(1)},
                      dict(self.after,cpu0="entries: 1"),dict(self.after,cpu0=stats(1)+"overrun: 0\n")]:
            with self.subTest(after=after), self.assertRaises(ValueError):
                validate(self.rows,self.before,after)
        with self.assertRaises(ValueError):
            validate(self.rows,dict(self.before,cpu1=stats(3)),self.after)
