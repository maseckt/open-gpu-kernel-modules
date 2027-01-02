"""Catch a successful wait skipping the queue transfer, including ring wrap."""
from pathlib import Path
import re, subprocess as sp, tempfile
root=Path(__file__).resolve().parents[2]/'src/nvidia'
src=(root/'src/kernel/gpu/mem_mgr/mem_scrub.c').read_text()
hdr=(root/'inc/kernel/gpu/mem_mgr/mem_scrub.h').read_text()
def body(name):
    a=src.index('\n'+name+'\n(')
    return src[src.rindex('\n',0,a-1):src.index('\n}',a)+2]
defs=''
if 'SCRUB_TRACE_ARG' in hdr:
    defs=hdr[hdr.index('#if defined(NV_RM_PRESSURE_TRACE)'):hdr.index('NV_STATUS scrubCheckAndWaitForSize')]
code=r'''
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef unsigned NvU32, NV_STATUS, RMTIMEOUT;
typedef struct gpu {int (*getProperty)(struct gpu*,int);} OBJGPU;
static int healthy(OBJGPU*g,int id){return 0;}
static OBJGPU gpu={healthy};
#define API_GPU_ATTACHED_SANITY_CHECK(g) ((g)!=NULL)
#define PDB_PROP_GPU_IS_LOST 1
#define NV_ERR_GPU_IS_LOST 99
typedef unsigned long long NvU64, NvLength;
typedef struct {NvU64 base,size;} SCRUB_NODE,*PSCRUB_NODE;
#define MAX_SCRUB_ITEMS 4096
typedef struct {OBJGPU *pGpu; NvU64 lastSeenIdByClient,scrubListSize;
    SCRUB_NODE pScrubList[MAX_SCRUB_ITEMS];} OBJMEMSCRUB;
#define NV_OK 0
#define NV_ERR_NO_MEMORY 81
#define NV_ERR_INSUFFICIENT_RESOURCES 2
#define NV_ERR_TIMEOUT 3
#define NV_ASSERT assert
#define NV_PRINTF(...)
#define NV_CHECK_OK_OR_GOTO(s,l,v,d) do {s=(v);if(s) goto d;}while(0)
#define _scrubGetFreeEntries(s) (MAX_SCRUB_ITEMS-(s)->scrubListSize)
#define portMemSet memset
#define portMemCopy(d,n,s,m) (assert((n)==(m)),memcpy(d,s,m))
static unsigned mode,loops,locked,live;
#define portSyncMutexAcquire(x) assert(!locked++)
#define portSyncMutexRelease(x) assert(locked--==1)
static void *portMemAllocNonPaged(size_t n){
    if(mode==3)return NULL;
    live++;return memset(malloc(n),0x55,n);
}
#define portMemFree(p) do {assert(!locked && live--==1);free(p);}while(0)
#define gpuSetTimeout(...)
#define _serviceInterrupts(s) (++loops)
#define gpuCheckTimeout(g,t) (mode>=4?NV_ERR_TIMEOUT:NV_OK)
static NvU64 _scrubCheckProgress(OBJMEMSCRUB *s){
    assert(locked && loops<=3);
    return s->lastSeenIdByClient+((mode==1 || (mode==2 && loops==3) ||
        (mode==5 && loops))?s->scrubListSize:(mode==6 && loops?1:0));
}
''' + defs + body('_scrubCopyListItems')+body('_scrubWaitAndSave')+body('scrubCheckAndWaitForSize')+r'''
int main(void){
    unsigned errors=0,missing=0;
    for(unsigned wrap=0;wrap<2;wrap++)
    for(unsigned full=0;full<2;full++)
    for(mode=0;mode<7;mode++){
        unsigned start=wrap?4095:0,n=mode?(full?4096:3):0;
        OBJMEMSCRUB s={.pGpu=&gpu,.lastSeenIdByClient=start,.scrubListSize=n};
        for(unsigned i=0;i<n;i++)s.pScrubList[(start+i)%4096]=(SCRUB_NODE){i+1,65536};
        PSCRUB_NODE list=NULL; NvU64 count=99;
        loops=0;
#if NV_RM_PRESSURE_TRACE && defined(SCRUB_TRACE_ARG)
        SCRUB_TRACE tr={0};
#endif
        unsigned rc=scrubCheckAndWaitForSize(&s,full?4096:1,65536,&list,&count
#ifdef SCRUB_TRACE_ARG
            SCRUB_TRACE_ARG(&tr)
#endif
        );
        unsigned expected[]={81,0,0,2,3,0,3};
        unsigned taken=rc?0:(full?4096:2);
        assert(rc==expected[mode] && !locked && count==taken && !!list==!!taken);
        assert(loops==(mode==2?3:mode>=4?1:0));
        unsigned bad=s.lastSeenIdByClient!=start+taken || s.scrubListSize!=n-taken;
        for(unsigned i=0;i<n;i++){
            SCRUB_NODE x=s.pScrubList[(start+i)%4096];
            if(i<taken)bad|=x.base||x.size||list[i].base!=i+1||list[i].size!=65536;
            else assert(x.base==i+1 && x.size==65536);
        }
        if(bad){assert(mode==5);errors++;}
        if(list)portMemFree(list);
        assert(!live);
#if NV_RM_PRESSURE_TRACE && defined(SCRUB_TRACE_ARG)
        assert(tr.loops==loops && tr.empty==(mode==0) && tr.late==(mode==5)
               && tr.copied==(bad?0:taken));
#elif NV_RM_PRESSURE_TRACE
        missing++;
#endif
    }
    printf("late transfer errors=%u/28 missing trace=%u\n",errors,missing);
    return errors+missing;
}
'''

wait_test = code
code=code.split('int main(void)')[0].replace('base,size;', 'base,size,id;').replace(
    'lastSeenIdByClient,scrubListSize;', 'lastSeenIdByClient,scrubListSize,lastSubmittedWorkId;')
code=code.replace('live--==1','live-->0').replace('#define _scrubGetFreeEntries(s) (MAX_SCRUB_ITEMS-(s)->scrubListSize)',body('_scrubGetFreeEntries'))
code+=r'''
typedef NvU64 RmPhysAddr;
#define NV_ERR_GENERIC 4
#define DBG_BREAKPOINT()
#define NV_CHECK_OR_GOTO(l,x,d) do {if(!(x))goto d;}while(0)
#define NV_ASSERT_OK_OR_GOTO(s,x,d) NV_CHECK_OK_OR_GOTO(s,0,x,d)
#define NV_CHECK_OK_OR_RETURN(l,s) do {if(s)return s;}while(0)
#define _scrubMemory(s,b,z,c,i,f) (assert(locked && (i)==(NvU32)((s)->lastSubmittedWorkId+1)),0)
static int occupied,excess;
#undef NV_ASSERT
#define NV_ASSERT(x) do {if(!(x)){if(strstr(#x,"_scrubGetFreeEntries"))excess++;else occupied++;}}while(0)
static NV_STATUS _scrubCombinePages(NvU64 *pages,NvU64 size,NvU64 count,PSCRUB_NODE *out,NvU64 *n){
    *out=malloc(count*sizeof(**out));live++;*n=count;
    for(unsigned i=0;i<count;i++)(*out)[i]=(SCRUB_NODE){pages[i],size,0};
    return 0;
}
'''+body('_scrubAddWorkToList')+body('_scrubCheckAndSubmit')+body('scrubSubmitPages')+r'''
int main(void){
    unsigned errors=0,total=0;
    for(unsigned start=0;start<2;start++)
    for(unsigned slots=0;slots<=2;slots++)
    for(unsigned kind=0;kind<3;kind++){
        unsigned old=4096-slots;
        NvU64 first=start?0xffffffffULL:0;
        OBJMEMSCRUB s={.pGpu=&gpu,.lastSeenIdByClient=first,.scrubListSize=old,.lastSubmittedWorkId=first+old};
        for(unsigned i=0;i<old;i++)
            s.pScrubList[(first+i)%4096]=(SCRUB_NODE){(i+1)*65536ULL,65536,first+i+1};
        NvU64 pages[]={0x20000000,0x20020000},n=0;
        PSCRUB_NODE out=NULL;
        mode=kind==2?5:kind+1;
        loops=occupied=excess=0;
        unsigned rc=scrubSubmitPages(&s,65536,pages,2,&out,&n,0);
        assert(!rc && !locked && n==2-slots && !!out==!!n);
        total++;
        if(occupied||excess){
            assert(mode==5 && n && occupied==n && excess==n && s.scrubListSize==4096+n);
            errors++;
        }else{
            assert(s.scrubListSize==4096 && s.lastSeenIdByClient==first+n);
            for(unsigned i=0;i<n;i++)assert(out[i].id==first+i+1 && out[i].base==(i+1)*65536ULL);
            mode=1;loops=0;
            PSCRUB_NODE rest=NULL; NvU64 count=0;
#if NV_RM_PRESSURE_TRACE && defined(SCRUB_TRACE_ARG)
            SCRUB_TRACE tr={0};
#endif
            assert(!scrubCheckAndWaitForSize(&s,4096,65536,&rest,&count
#ifdef SCRUB_TRACE_ARG
                SCRUB_TRACE_ARG(&tr)
#endif
            ));
            assert(count==4096 && !s.scrubListSize && s.lastSeenIdByClient==first+old+2);
            for(unsigned i=0;i<count;i++){
                assert(rest[i].id==first+n+i+1);
                assert(rest[i].base==(i<4094?(n+i+1)*65536ULL:pages[i-4094]));
            }
            portMemFree(rest);
        }
        if(out)portMemFree(out);
        assert(!live);
    }
    printf("submit ring errors %u/%u\n",errors,total);
    return errors;
}
'''

submit_test = code
code=code.split('int main(void)')[0]
code=code[:code.index('#define _scrubMemory')]+r'''
#define NV_ASSERT_OR_RETURN(expr,err) do{if(!(expr))return err;}while(0)
#define SCRUB_MAX_BYTES_PER_LINE 0xffffffffULL
static unsigned failAt,attempts,retries;
#define _scrubMemory(s,b,z,c,i,f) (++attempts==failAt?NV_ERR_INSUFFICIENT_RESOURCES:NV_OK)
'''+code[code.index('static int occupied'):]
code=code[:code.index('static NV_STATUS _scrubCombinePages')]+body('_scrubCombinePages')+code[code.index('static void\n_scrubAddWorkToList'):]

anchor='while (freeEntriesInList < scrubListSize)\n        {'
assert code.count(anchor)==1
code=code.replace(anchor,anchor+r'''
            if(++retries>2 || (retries>1 && !totalSubmitted)){
                status=NV_ERR_GENERIC;
                *ppList=pScrubListCopy;
                goto cleanup;
            }''')
code=code.replace('if(mode==3)return NULL;', 'if(mode==3 || (mode==7 && live))return NULL;')
code+=r'''
static unsigned cleared,invalid;
typedef struct {void *pScrubObj;unsigned scrubberValid;} PMA;
#define NV_ASSERT_OR_GOTO(c,d) do{if(!(c))goto d;}while(0)
#define PMA_SCRUBBER_INVALID 0
#define portAtomicSetSize(p,v) (invalid++)
#define _pmaClearScrubBit(p,list,n) do {assert(!locked && (list) && (n)==2);cleared+=(n);}while(0)
static unsigned simulated,deliver;
static unsigned fake(void *p,NvU64 z,NvU64 *pages,NvU64 n,PSCRUB_NODE *out,NvU64 *count,unsigned flags){
    static SCRUB_NODE items[2];
    *out=deliver?items:NULL;*count=deliver;
    return simulated;
}
#define scrubSubmitPages fake
'''
root=Path(__file__).resolve().parents[2]/'src/nvidia/src/kernel/gpu/mem_mgr/phys_mem_allocator'
sites=0
for name in ['numa.c','phys_mem_allocator_util.c','phys_mem_allocator.c']:
    s=(root/name).read_text()
    for m in re.finditer(r'^ +.*scrubSubmitPages\(pPma->',s,re.M):
        end=s.index('// Free the actual list' if name=='phys_mem_allocator.c' else
            '// Wait for our scrubbing' if 'evictPages' in s[m.start():m.start()+130] else
            'if ((status = _pmaCheckScrubbedPages',m.start())
        block=s[m.start():end]
        if name=='phys_mem_allocator_util.c' and 'evictStart' in block:
            block=block.rstrip()[:-1]
        code+=f'static int site{sites}(void){{\n'+r'''
        PMA obj={0},*pPma=&obj;
        NvU64 count=0,actualSize=1,gpaPhysAddr=1,pageSize=1,i=1,evictSize=1,evictStart=1,
              evictPageCount=1,evictPages[1]={0},pPages[1]={0},size=1,pageCount=1;
        unsigned flags=0,scrubFlags=0,status=0;
        PSCRUB_NODE pPmaScrubList=NULL;
'''+block+r'''
        return invalid!=0;
scrub_exit:
        return status!=0;
}
'''
        sites+=1
assert sites==5
code+=r'''
#undef scrubSubmitPages
int main(void){
    int (*sites[])(void)={site0,site1,site2,site3,site4};
    unsigned wrong=0,miss=0,total=0;
    for(unsigned i=0;i<5;i++)for(simulated=0;simulated<2;simulated++)
    for(deliver=0;deliver<=2;deliver+=2){
        cleared=invalid=0;
        assert(sites[i]()==simulated);
        wrong+=cleared!=deliver;
    }
    for(unsigned slots=0;slots<=3;slots++)for(unsigned fault=0;fault<=6;fault++){
        OBJMEMSCRUB s={.pGpu=&gpu,.scrubListSize=4096-slots,.lastSubmittedWorkId=4096-slots};
        for(unsigned j=0;j<4096-slots;j++)
            s.pScrubList[j]=(SCRUB_NODE){(j+1)*65536ULL,65536,j+1};
        NvU64 pages[]={0x20000000,0x20020000,0x20040000},n=0;
        PSCRUB_NODE out=NULL;
        mode=fault==4?4:fault==5?3:fault==6?7:1;
        failAt=fault<=3?fault:0;
        loops=attempts=retries=0;
        unsigned rc=scrubSubmitPages(&s,65536,pages,3,&out,&n,0);
        unsigned accepted=s.lastSubmittedWorkId-(4096-slots);
        unsigned waitFails=slots<3 && fault==4;
        unsigned oom=fault==5 || (slots<3 && fault==6);
        unsigned want=oom?NV_ERR_NO_MEMORY:waitFails?NV_ERR_TIMEOUT:failAt?NV_ERR_INSUFFICIENT_RESOURCES:0;
        unsigned complete=oom||waitFails?0:3-slots;
        assert(!locked && !occupied && !excess && !!rc==!!want);
        assert(accepted==(oom||waitFails?0:failAt?failAt-1:3));
        assert(s.lastSeenIdByClient==complete && s.scrubListSize==4096-slots+accepted-complete);
        miss+=rc!=want || n!=complete || !!out!=!!n || retries>1;
        for(unsigned j=0;j<n;j++)assert(out[j].id==j+1 && out[j].base==(j+1)*65536ULL);
        if(out)portMemFree(out);
        assert(!live);total++;
    }
    printf("contract failures=%u/%u caller failures=%u/20\n",miss,total,wrong);
    fflush(stdout);
    return !!(miss||wrong);
}
'''
code=code.replace('int main(void){','int small(void){',1)
code=code.replace('assert(locked && loops<=3);','''assert(locked && loops<=3);
    if(mode==8)
        return s->lastSeenIdByClient+(s->scrubListSize==4096?0:s->scrubListSize);''')
code+=r'''
int main(void){
    assert(!small());
    static NvU64 pages[4099];
    for(unsigned i=0;i<4099;i++)pages[i]=0x20000000ULL+i*131072ULL;
    for(unsigned initial=0;initial<3;initial++)
    for(unsigned fault=0;fault<5;fault++){
        unsigned old=initial==2?4096:initial;
        OBJMEMSCRUB s={.pGpu=&gpu,.scrubListSize=old,.lastSubmittedWorkId=old};
        for(unsigned j=0;j<old;j++)
            s.pScrubList[j]=(SCRUB_NODE){(j+1)*65536ULL,65536,j+1};
        PSCRUB_NODE out=NULL;NvU64 n=99;
        loops=attempts=retries=0;
        mode=fault==4?8:1;
        failAt=fault==1?4096:fault==2?4097:fault==3?4099:0;
        unsigned rc=scrubSubmitPages(&s,65536,pages,4099,&out,&n,0);
        unsigned timeout=fault==4;
        unsigned accepted=timeout?(old==4096?0:4096):failAt?failAt-1:4099;
        unsigned copied=timeout?(old==4096?0:old):old+(fault==1?0:3);
        assert(rc==(timeout?NV_ERR_TIMEOUT:failAt?NV_ERR_INSUFFICIENT_RESOURCES:0));
        assert(n==copied && !!out==!!n && s.lastSeenIdByClient==n);
        assert(s.lastSubmittedWorkId==old+accepted && s.scrubListSize==old+accepted-n);
        for(unsigned i=0;i<old+accepted;i++){
            SCRUB_NODE item=i<n?out[i]:s.pScrubList[i%4096];
            assert(item.id==i+1 && item.size==65536);
            assert(item.base==(i<old?(i+1)*65536ULL:pages[i-old]));
        }
        if(out)portMemFree(out);
        assert(!live && !locked && !occupied && !excess);
    }
    puts("4099 entries: 15/15 across two batches");
}
'''

with tempfile.TemporaryDirectory() as tmp:
    for cc in ['gcc','clang']:
        for trace in (0,1):
            for source in (wait_test, submit_test, code):
                exe=Path(tmp)/cc
                sp.run([cc,'-O1','-no-pie','-fsanitize=address,undefined','-fno-sanitize-recover=all',
                        f'-DNV_RM_PRESSURE_TRACE={trace}','-x','c','-','-o',exe],input=source,text=True,check=True)
                sp.run([exe],check=True)
