"""Replay a shifted PMA region and decode the emitted reports without a GPU."""
import json
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parents[2]
sys.argv = ["eviction.py", str(root)]
fixture = runpy.run_path(str(Path(__file__).with_name("eviction.py")))
code = fixture["prefix"] + r"""
static void check_ranges(void)
{
    unsigned seed=620;
    for (unsigned phase=0; phase<32; phase++) for (unsigned lo=0; lo<64; lo++) {
        PMA_REGMAP m={.totalFrames=320};
        unsigned hi=319-lo, state[320]={0};
        PMA_REGION_TRACE r={0};
        for (unsigned i=0; i<320; i++) {
            seed=1664525U*seed+1013904223U;
            if ((seed>>24)<12) {
                unsigned plane=seed%7;
                state[i]=1U<<plane;
                m.map[plane][i/64] |= 1ULL<<(i%64);
            }
        }
        _pmaTraceRange(&m,phase,lo,hi,&r);
        unsigned first=lo+((0U-phase-lo)&31);
        assert(r.groups==(hi+1-first)/32);
        for (unsigned mode=0; mode<3; mode++) {
            unsigned ignore=mode==1 ? (1U<<MAP_IDX_ALLOC_UNPIN)|(1U<<MAP_IDX_PERSISTENT)
                                     : mode==2 ? 1U<<MAP_IDX_SCRUBBING : 0;
            unsigned count=0, run=0, longest=0;
            for (unsigned start=first; start+31<=hi; start+=32) {
                unsigned mask=0;
                for (unsigned j=0; j<32; j++) mask|=state[start+j];
                run=(mask & ~ignore) ? 0 : run+1;
                count+=!!run;
                if (run>longest) longest=run;
            }
            assert(r.count[mode]==count && r.longest[mode]==longest);
        }
    }
}

int main(void)
{
    check_ranges();
    PMA_REGMAP m = {.totalFrames=192};
    NvU64 base = 24ULL << 16;
    for (unsigned i=0; i<192; i++) {
        unsigned plane = i<8 || i>=168 ? MAP_IDX_ALLOC_PIN : MAP_IDX_SCRUBBING;
        if (i<8 || i>=136)
            m.map[plane][i/64] |= 1ULL << (i%64);
    }
    for (unsigned rev=0; rev<2; rev++) {
        NvU64 addr=0, count=0;
        PMA_TRACE_SEARCH t={0};
        assert(pmaRegmapScanContiguousTrace(&m,base,0,0,5,&addr,2097152,2097152,
            0,0,&count,0,rev,&t.detail)==NV_ERR_NO_MEMORY);
        assert(t.detail.firstBlockPlusOne && t.detail.firstPadding==8);
        t.usedLocalization=1;
        _pmaTraceSample(&t,&m,base,0);
        assert(t.sampleMask && !t.range.groups);
        t.usedLocalization=0;
        pmaTraceReports[0]=rev*8;
        _pmaTraceSample(&t,&m,base,0);
        assert(t.range.groups==5 && t.range.count[0]==4 && t.range.longest[0]==4);
        assert(t.range.count[1]==4 && t.range.count[2]==5 && t.range.longest[2]==5);
        msg[0]=0;
        _pmaTraceFailure(&t,NV_ERR_NO_MEMORY,0x242,5,2097152,2097152,2);
        puts(msg);
        t.range=(PMA_REGION_TRACE){0};
        _pmaTraceSample(&t,&m,base,0);
        assert(!t.range.groups);
    }
    for (unsigned pool=0; pool<2; pool++) {
        for (unsigned i=0; i<40; i++) {
            PMA_TRACE_SEARCH t={0};
            t.detail.firstEnd=191;
            t.detail.firstBlockPlusOne=1;
            pmaTraceReports[pool]=i;
            _pmaTraceSample(&t,&m,base,pool);
            assert(!!t.range.groups==(i<32 && i%8==0 && (pool || i>=16)));
        }
        pmaTraceReports[pool]=31;
        assert(_pmaTraceNext(pool)==32 && _pmaTraceNext(pool)==33 && pmaTraceReports[pool]==32);
    }
    m.map[MAP_IDX_SCRUBBING][2]=0;
    for (unsigned rev=0; rev<2; rev++) {
        NvU64 addr=0, count=0;
        assert(pmaRegmapScanContiguous(&m,base,0,0,5,&addr,2097152,2097152,
            0,0,&count,1,rev)==NV_OK);
        assert(addr==base+8*65536 && count==5);
    }
}
"""

def decode(lines, *args):
    log = "\n".join("kernel: NVRM: " + line for line in lines)
    return subprocess.run([sys.executable, "-B", root / "tools/pma_join.py", *args],
                          input=log, text=True, capture_output=True)


with tempfile.TemporaryDirectory() as tmp:
    for cc in ("gcc", "clang"):
        exe = Path(tmp) / cc
        subprocess.run([cc, "-O1", "-no-pie", "-fsanitize=address,undefined",
                        "-fno-sanitize-recover=all", "-DNV_RM_PRESSURE_TRACE=1",
                        "-DNV_PMA_REGION_TRACE=1", "-Werror=format", "-x", "c", "-", "-o", exe],
                       input=code, text=True, check=True)
        lines = subprocess.check_output([exe], text=True).splitlines()[::-1]
        result = decode(lines)
        assert result.returncode == 0, result.stderr
        rows = list(map(json.loads, result.stdout.splitlines()))
        assert [r["report"] for r in rows] == [1, 9]
        for row in rows:
            assert not row["missing"] and row["sample"]["phase"] == 24
            assert row["first_pass"]["longestScrub"] == 5
        damaged = [line.replace("longestScrub=5", "longestScrub=6")
                   if "report=9 " in line else line for line in lines]
        assert decode(damaged).returncode != 0
        kept = decode(damaged, "--keep-valid")
        assert kept.returncode == 0 and json.loads(kept.stdout) == rows[0]
        assert decode(lines + lines, "--keep-valid").returncode != 0
        print(cc, "PMA reports: both directions, scrub projection, limits and decoder passed")
