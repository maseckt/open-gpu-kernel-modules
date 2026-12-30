import unittest
from history import Event
from test_history import event
from join import correlate


class Join(unittest.TestCase):
    def setUp(self):
        self.events = [Event(begin=1+2*i,end=2+2*i,ns=1000*i,**row) for i,row in enumerate([
            event(),event("U",va=0x30000,status=0x57),event(flags=0x40000208,status=31)])]
        self.lines = [
            "NVRM: x: VA overlap: vas=13 request=20000-2ffff live=20000-2ffff",
            "NVRM: x: VA map rejected: vas=13 range=20000-2ffff page=65536 status=1f ro=0",
            "NVRM: x: DMA lineage: client=1 mapper=3 va=20000 src=0 len=10000 old=4 oldSrc=0 oldLen=10000 xorFlags=40000208 xorFlags2=0",
            "NVRM: x: DMA map rejected: client=1 mapper=3 vas=13 status=1f device=2 memory=4 va=20000 sameMapperHit=1 dma=20000-2ffff halFlags=60000208 halFlags2=0"]

    def test_exact(self):
        row, = correlate(self.events,self.lines)
        self.assertEqual(row["retry_seq"],5)
        self.assertEqual(row["vas"],13)
        self.assertTrue(row["xor_agrees"])
        self.assertEqual(row["attrs"]["ro"],"0")

    def test_nonunique(self):
        self.assertFalse(correlate(self.events,self.lines*2))
        self.events.append(Event(begin=7,end=8,ns=5000,**event(status=31)))
        self.assertFalse(correlate(self.events,self.lines))

    def test_missing(self):
        for i in range(4):
            self.assertFalse(correlate(self.events,self.lines[:i]+self.lines[i+1:]))

    def test_incomplete_duplicate(self):
        self.assertFalse(correlate(self.events,self.lines+self.lines[3:]))
        self.assertFalse(correlate(self.events,self.lines[:1]+self.lines))

    def test_contradiction(self):
        for i,field in [(0,"live=2"),(1,"vas=1"),(2,"mapper=3"),(2,"oldLen=1"),
                        (3,"memory=4"),(3,"device=2"),(3,"dma=2"),(3,"status=1f")]:
            lines=self.lines.copy()
            lines[i]=lines[i].replace(field,field[:-1]+"9")
            self.assertFalse(correlate(self.events,lines))

    def test_flags_are_evidence(self):
        self.lines[2]=self.lines[2].replace("xorFlags2=0","xorFlags2=1")
        row, = correlate(self.events,self.lines)
        self.assertFalse(row["xor_agrees"])
