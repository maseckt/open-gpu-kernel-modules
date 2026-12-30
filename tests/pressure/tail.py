"""Verify split orders, caller flags, rejected reserve swaps and tail counters."""
from pathlib import Path
import subprocess as sp,sys,tempfile
vm=(Path(sys.argv[1])/'kernel-open/nvidia/nv-vm.c').read_text()
def fn(start):
    a=vm.index(start)
    return vm[a:vm.index('\n}',a)+2]+'\n'
code=r'''
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
typedef unsigned NvBool,gfp_t;
typedef unsigned long long NvU64;
enum { NV_TRUE=1,NV_FALSE=0,NV_BLOCK_RESERVE_ORDER=4,NV_SYSMEM_BLOCK_ORDER=3,
       NV_BLOCK_RESERVE_PAGES=16,NV_SYSMEM_BLOCK_PAGES=8,PAGE_SIZE=4096,
       __GFP_DIRECT_RECLAIM=2,__GFP_RETRY_MAYFAIL=4,__GFP_NORETRY=8,__GFP_NOWARN=16 };
typedef struct {struct {unsigned node;} flags;unsigned node_id,num_pages;} nv_alloc_t;
static unsigned pairs,swaps,swapfail,allocated,split,orders,held,expected,enabled;
static unsigned SYSMEM_BLOCK,SYSMEM_BLOCK_RESERVE,SYSMEM_BLOCK_FALLBACK,SYSMEM_BLOCK_TAIL;
static struct page {unsigned id;} pages[16];
#define NV_PRESSURE_EVENT(k,n) (k=(n)/4096)
#define numa_mem_id() 0
#define page_address(p) (p)
#define nv_alloc_set_page(a,i,x) assert((i)==expected++ && (i)<(a)->num_pages)
#define nv_block_reserve_kick()
#define preempt_disable() assert(!held++)
#define preempt_enable() assert(held--==1)
#define __free_pages(p,o) assert((p)==pages && (o)==4)
#define split_page(p,o) do{assert((p)==pages && orders==(o));split+=1U<<(o);}while(0)
#define nv_block_reserve_target enabled
#define READ_ONCE(v) (v)
static struct page *nv_block_reserve_pop(void){
    if(!pairs)return NULL;
    pairs--;return pages;
}
static struct page *alloc_pages_node(int node,unsigned g,unsigned order){
    assert(node==3 && g==(64|24));
    if(!held){assert(order==3);allocated++;return NULL;}
    swaps++;orders=order;return swapfail?NULL:pages;
}
'''+fn('static struct page *nv_block_reserve_take(')+fn('static unsigned int nv_alloc_sysmem_blocks(')+r'''
int main(void){
    unsigned wrong=0,tests=0;
    enabled=1;
    for(unsigned n=0;n<65;n++)for(unsigned first=0;first<=3;first++)
    for(unsigned k=0;k<5;k++)for(swapfail=0;swapfail<=1;swapfail++){
        nv_alloc_t a={{1},3,n+first};
        pairs=k;expected=first;swaps=allocated=split=0;
        SYSMEM_BLOCK=SYSMEM_BLOCK_RESERVE=SYSMEM_BLOCK_FALLBACK=SYSMEM_BLOCK_TAIL=0;
        unsigned got=nv_alloc_sysmem_blocks(&a,70,first);
        unsigned want=swapfail?0:((n/8<2*k)?n/8:2*k)*8;
        unsigned rest=n-want;
        assert(split==got && expected==first+got && !held && allocated==(n>=8));
        assert(swaps==k-pairs && SYSMEM_BLOCK==got && SYSMEM_BLOCK_RESERVE==got);
        wrong+=got!=want || SYSMEM_BLOCK_TAIL!=((rest>=8&&rest<16)?rest:0) ||
               SYSMEM_BLOCK_FALLBACK!=(rest>=16?rest:0);
        tests++;
    }
    printf("tail routing mismatches=%u/%u\n",wrong,tests);return !!wrong;
}
'''
with tempfile.TemporaryDirectory() as tmp:
    results=[]
    for cc in ('gcc','clang'):
        exe=Path(tmp)/cc
        sp.run([cc,'-O1','-no-pie','-fsanitize=address,undefined','-fno-sanitize-recover=all',
                '-x','c','-','-o',exe],input=code,text=True,check=True)
        results.append(sp.run([exe]).returncode)
    sys.exit(any(results))
