"""Exercise the actual contiguous scans and report fields without a GPU."""
from pathlib import Path
import re
import subprocess
import sys
import tempfile

root = Path(sys.argv[1]) / "src/nvidia"
sub = Path("kernel/gpu/mem_mgr/phys_mem_allocator")
src = root / "src" / sub
inc = root / "inc" / sub
s = (src / "regmap.c").read_text()
h = (inc / "regmap.h").read_text()
defs = (inc / "map_defines.h").read_text()
alloc = (src / "phys_mem_allocator.c").read_text()

def section(text, start, end):
    a = text.index(start)
    return text[a:text.index(end, a)]

def function(start):
    return section(s, start, "\n}") + "\n}\n"

prefix = r"""
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
typedef unsigned long long NvU64,OS_THREAD_HANDLE;
typedef long long NvS64;
typedef unsigned NvU32,NvBool,NV_STATUS;
#define NV_TRUE 1
#define NV_FALSE 0
#define NV_U64_MAX UINT64_MAX
#define NV_OK 0
#define NV_ERR_INVALID_ARGUMENT 1
#define NV_ERR_NO_MEMORY 2
#define NV_ERR_IN_USE 3
#define NV_MIN(a,b) ((a)<(b)?(a):(b))
#define NV_MAX(a,b) ((a)>(b)?(a):(b))
#define NV_ALIGN_UP(a,b) (((a)+(b)-1)&~((b)-1))
#define NVOS32_ATTR2_ENABLE_LOCALIZED_MEMORY_UGPU_COUNT 2
#define LOCALIZATION_STATE_IS_LOCALIZED 1
#define portUtilCountLeadingZeros64(x) ((x)?__builtin_clzll(x):64)
#define portUtilCountTrailingZeros64(x) ((x)?__builtin_ctzll(x):64)
""" + "\n".join(re.findall(
    r"^#define (?:PMA_(?:LOCALIZED_MEMORY_\w+|MAX_LOCALIZED_REGION_COUNT|PAGE_SHIFT|(?:STATE_|ATTRIB_)?BITS_PER_PAGE)|MAP_IDX_\w+) .*",
    defs, re.M)) + r"""
typedef struct {unsigned status,allocatedFrameCount;} PMA_LOCALIZATION_INFO;
typedef struct {
    NvU64 totalFrames,localizedFrameBase,localizedFrameCount;
    PMA_LOCALIZATION_INFO localizationState[2];
    NvU64 map[PMA_BITS_PER_PAGE][32];
} PMA_REGMAP;
static unsigned reads;
static NvU64 word(PMA_REGMAP *m, unsigned i, unsigned j){
    assert(i<7 && j<32);
    reads++;
    return m->map[i][j];
}
"""
prefix += section(s, "#define FRAME_TO_U64_SHIFT", "#define SETBITS")
prefix += function("static NvU64 alignUpToMod") + function("static NvU64 alignDownToMod")
prefix += "#define PMA_BLOCK_ARG(arg) , arg\n"
updated = "PMA_SCAN_TRACE" in h
if updated:
    prefix += section(h, "typedef struct PMA_SCAN_TRACE", "NV_STATUS pmaRegmapScanContiguousTrace")
else:
    prefix += "typedef struct { NvU32 blocked[2]; } PMA_SCAN_TRACE;\n"
scan = function("static NvS64 _scanContiguousSearchLoop\n")
scan += function("static NvS64 _scanContiguousSearchLoopReverse\n")
scan += function("#if defined(NV_RM_PRESSURE_TRACE) && NV_RM_PRESSURE_TRACE\nNV_STATUS\npmaRegmapScanContiguousTrace")
scan += function("NV_STATUS pmaRegmapScanContiguous(")
assert scan.count("pRegmap->map[") == 6
prefix += scan.replace("pRegmap->map[i][curMapIdx]", "word(pRegmap,i,curMapIdx)")
prefix += r"""
typedef struct {NvU32 empty,late;NvU64 loops,copied;} SCRUB_TRACE;
#define PMA_ALLOCATE_CONTIGUOUS 64
#define PMA_ALLOCATE_DONT_EVICT 1
#define PORT_ATOMIC
#define portAtomicIncrementU32(x) (++*(x))
#define portAtomicCompareAndSwapU32(p,n,o) __sync_bool_compare_and_swap(p,o,n)
#define osGetCurrentThread(x) 0
static char msg[2048];
#define NV_PRINTF(l,...) do {size_t n=strlen(msg); int len=snprintf(msg+n,sizeof(msg)-n,__VA_ARGS__); assert(len>0 && len<400);} while(0)
"""
if "typedef struct PMA_REGION_TRACE" in alloc:
    prefix += section(alloc, "#if defined(NV_PMA_REGION_TRACE)", "\n#endif\n\nNV_STATUS\npmaAllocatePages")
else:
    prefix += section(alloc, "typedef struct PMA_TRACE_SEARCH", "#endif")
code = prefix + r"""
int main(void){
    unsigned failures=0,cases=0;
    for(unsigned rev=0;rev<2;rev++) for(unsigned kind=0;kind<14;kind++){
        PMA_REGMAP m={.totalFrames=128};
        PMA_TRACE_SEARCH trace={0};
        NvU64 base=0,lo=0,hi=0,alignment=65536,addr=99,count=0;
        unsigned skip=kind==7,localized=kind==10 && !rev;
        if(kind<7 || skip) m.map[kind%7][0]=m.map[kind%7][1]=~0ULL;
        if(kind==8) m.totalFrames=63;
        if(kind==9){base=65536;alignment=2097152;m.totalFrames=64;}
        if(kind==10 && rev) continue;
        if(kind==11){lo=96ULL<<16;hi=(128ULL<<16)-1;}
        if(kind==12){m.localizedFrameCount=128;m.localizationState[0].status=1;}
        reads=0;
        unsigned status=pmaRegmapScanContiguousTrace(&m,base,lo,hi,64,&addr,65536,
            alignment,localized,0,&count,skip,rev,TRACE_ARG);
        unsigned n=reads;
        NvU64 addr2=99,count2=0;
        reads=0;
        assert(status==pmaRegmapScanContiguous(&m,base,lo,hi,64,&addr2,65536,
            alignment,localized,0,&count2,skip,rev));
        assert(reads==n && addr==addr2 && count==count2);
        unsigned candidate=kind==0 || kind==4;
        assert(status==(candidate?NV_ERR_IN_USE:kind==13?NV_OK:NV_ERR_NO_MEMORY));
        if(candidate || kind==13) assert(addr==(rev?64ULL<<16:0));
        if(kind==13) continue;
        msg[0]=0;
        _pmaTraceFailure(&trace,2,skip?0xc3:0xc2,64,65536,alignment,2);
        char expected[180];
        snprintf(expected,sizeof expected,"denied=%u noLocal=%u searches=%u misses=%u span=%u alignMiss=%u localSkip=%u",
            skip,kind==10,!skip && kind!=10,!skip && !candidate && kind!=10,
            kind==8 || kind==11,kind==9,kind==12);
        failures+=!strstr(msg,expected);
        if(kind<7){
            snprintf(expected,sizeof expected,"blocked=%x evictBlocked=%x",
                     1U<<kind,candidate?0:1U<<kind);
            assert(strstr(msg,expected));
        }
        cases++;
    }
    printf("contiguous decision report errors %u/%u\n",failures,cases);
    return !!failures;
}
"""
code = code.replace("TRACE_ARG", "&trace.detail" if updated else "trace.blocked")
if updated:
    # Keep the original retry loop and both failure exits. Successful page
    # publication is outside these OOM tests; reaching it must fail the test.
    loop = section(alloc, "    tryEvict = evictFlag;", "        NvU64 i;\n")
    loop = loop[:loop.rindex("    if (status == NV_OK)\n    {")]
    exits = section(alloc, "normal_exit:", "\n}\n")
    code = code.replace("int main(void){", "int scans(void){")
    code += r"""
#undef NV_PRINTF
#define NV_PRINTF(...) ((void)0)
#define NV_ASSERT(x) assert(x)
#define NV_ERR_INSUFFICIENT_RESOURCES 4
#define PMA_REGION_SIZE 32
#define PMA_SCRUB_IN_PROGRESS 1
#define PMA_SCRUB_DONE 2
#define PMA_SCRUBBER_INVALID 0
#define MEMORY_PROTECTION_PROTECTED 1
#define MEMORY_PROTECTION_UNPROTECTED 0
#define portAtomicGetSize(p) (*(p))
#define portAtomicSetSize(p,v) (*(p)=(v))
#define portSyncSpinlockAcquire(p) assert(!locked++)
#define portSyncSpinlockRelease(p) assert(locked--==1)
#define portSyncRwLockReleaseRead(p) ((void)0)
#define portSyncMutexRelease(p) ((void)0)
#define portMemFree(p) ((void)0)
#define pmaStateCheck(p) 1
#define pmaOsSchedule() abort()
#define _pmaPredictOutOfMemory(...) ((mode&4)?NV_ERR_NO_MEMORY:NV_OK)
#define _pmaCheckScrubbedPages(...) NV_OK
#define _pmaFreeBlacklistPages(...) abort()
#define _pmaReallocBlacklistPages(...) abort()
#define _pmaClearScrubBit(...) abort()
#define pmaRegionPrint(...) ((void)0)
#define _pmaEvictPages(...) (abort(),NV_ERR_NO_MEMORY)
#define _pmaEvictContiguous(...) (calls++,NV_ERR_NO_MEMORY)
#define scrubCheckAndWaitForSize(...) NV_ERR_NO_MEMORY
#include <stdlib.h>
typedef unsigned MEMORY_PROTECTION;
typedef void *PSCRUB_NODE;
static unsigned calls,locked;
static unsigned run(unsigned mode){
    PMA_TRACE_SEARCH trace={0};
    PMA_REGMAP m={.totalFrames=128};
    m.map[(mode&1)?MAP_IDX_ALLOC_UNPIN:MAP_IDX_ALLOC_PIN][0]=~0ULL;
    m.map[(mode&1)?MAP_IDX_ALLOC_UNPIN:MAP_IDX_ALLOC_PIN][1]=~0ULL;
    struct {NvU64 base,limit;unsigned bProtected;} desc={65536,129ULL*65536-1,0};
    struct {
        unsigned regSize,initScrubbing,scrubberValid;
        void *evictRangeCb,*pRegions[1];
        __typeof__(desc) *pRegDescriptors[1];
        struct {NvU64 numFreeFrames,numFreeFramesProtected;} pmaStats;
        NvBool bUsedLocalization;
    } obj={1,2,1,(mode&8)?&m:NULL,{&m},{&desc},{0,0}},*pPma=&obj;
    struct {NvU64 physBegin,physEnd;} opts={0},*allocationOptions=&opts;
    unsigned flags=(mode&16?0x242:0xc2)|((mode>>1)&1);
    unsigned regionIdx,regId,status=0,prediction,tryEvict,evictFlag=!(mode&2);
    int regionList[1]={mode&32?-1:0};
    unsigned bScrubOnFree=1,tryAlloc=1,partialFlag=0,blacklistOffFlag=0;
    unsigned rangeFlag=0,localizedFlag=0,localizedUgpuNum=0,reverseFlag=0,contigFlag=1;
    unsigned blacklistOffPerRegion[1]={0},framesPerPage=mode&16?32:1;
    NvU64 blacklistOffAddrStart[1],blacklistOffRangeSize[1],addrBase,addrLimit;
    NvU64 rangeStart,rangeEnd,numPagesAllocatedThisTime,numPagesAllocatedSoFar;
    NvU64 numPagesLeftToAllocate,numFramesToAllocateTotal=64,pages[64],*curPages,*pPages=pages;
    NvU64 pageSize=framesPerPage*65536ULL,alignment=pageSize,allocationCount=64/framesPerPage;
    void *pMap;
    __typeof__(&pmaRegmapScanContiguous) useFunc=pmaRegmapScanContiguous;
""" + loop + """
    assert(status!=NV_OK);
""" + exits + r"""
}
int main(int argc,char **argv){
    if(argc==1) return scans();
    unsigned start=atoi(argv[1]);
    for(unsigned mode=start;mode<start+32;mode++){
        calls=0;msg[0]=0;
        assert(run(mode)==NV_ERR_NO_MEMORY && !locked);
        unsigned off=!!(mode&2),pred=!!(mode&4),empty=!!(mode&32);
        unsigned searched=!off && !empty,hit=searched && (mode&1);
        unsigned retry=!empty && !(off && pred);
        assert(calls==hit);
        char expected[256];
        snprintf(expected,sizeof expected,"requestOff=%u retryOff=%u predictExit=%u selectorEnd=%u badRange=0 cbSeen=%x",
            off,retry,pred && (off || !empty),empty && !(off && pred),searched?(mode&8?2:1):0);
        assert(strstr(msg,expected));
        snprintf(expected,sizeof expected,"denied=%u noLocal=0 searches=%u misses=%u",
            (!pred && !empty)*(1+off),searched,searched-hit);
        assert(strstr(msg,expected));
        snprintf(expected,sizeof expected,"evicts=%u eviction=%x",hit,hit?2:0);
        assert(strstr(msg,expected));
        if(searched)
            assert(strstr(msg,(mode&16)?"firstReg=0 lo=0 hi=127 pad=31":"firstReg=0 lo=0 hi=127 pad=0"));
    }
    printf("retry paths %u..%u passed\n",start,start+31);
}
"""
def run_tests(tmp):
    for cc, region in ((cc, r) for cc in ("gcc", "clang") for r in (0, 1)):
        exe = Path(tmp)/cc
        subprocess.run([cc,"-O1","-no-pie","-fsanitize=address,undefined",
                        "-fno-sanitize-recover=all","-DNV_RM_PRESSURE_TRACE=1",
                        f"-DNV_PMA_REGION_TRACE={region}",
                        "-Werror=format","-x","c","-","-o",exe],input=code,text=True,check=True)
        assert subprocess.run([exe]).returncode == int("--baseline" in sys.argv)
        if updated:
            for start in ("0","32"):
                subprocess.run([exe,start],check=True)

if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        run_tests(tmp)
