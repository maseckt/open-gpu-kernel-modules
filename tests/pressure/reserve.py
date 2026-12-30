"""Model delayed-work deadlines, reclaim and signed block accounting."""
from pathlib import Path
import sys,subprocess as sp,tempfile
vm=(Path(sys.argv[1])/'kernel-open/nvidia/nv-vm.c').read_text()
def fn(start):
    a=vm.index(start)
    return vm[a:vm.index('\n}',a)+2]+'\n'
code=r'''
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
typedef unsigned NvBool,gfp_t;
enum { NV_TRUE=1,NV_FALSE=0,NV_BLOCK_RESERVE_ORDER=10,
       GFP_KERNEL=1,__GFP_RETRY_MAYFAIL=2,__GFP_NOWARN=4,__GFP_NOMEMALLOC=8 };
struct page {struct page *lru;};
struct work_struct {int unused;};
struct shrinker {int unused;};
struct shrink_control {unsigned long nr_to_scan;};
#define SHRINK_STOP (~0UL)
#define NV_NR_KERNEL_MISC_RECLAIMABLE_PRESENT 1
#define mod_node_page_state(n,i,d) (total+=(d))
#define READ_ONCE(v) (v)
#define list_add(p,h) ((*(p)=head),head=block)
#define list_first_entry_or_null(l,t,f) head
#define list_del(p) (head=*(p))
#define spin_lock(p)
#define spin_unlock(p)
#define __free_pages(p,o) free(p)
#define min(a,b) ((a)<(b)?(a):(b))
#define msecs_to_jiffies(t) (t)
#define mod_delayed_work(q,w,t) (delay=(t))
#define queue_delayed_work(q,w,t) do{if(delay<0)delay=(t);}while(0)
static int delay=-1;
static long total;
static unsigned available;
static struct page *head;
static unsigned long nv_block_reserve_blocks,nv_block_reserve_target;
static struct page *alloc_pages(unsigned g,unsigned o){
    if(!available)return NULL;
    --available;return calloc(1,sizeof(struct page));
}
'''+vm[vm.index('#define NV_BLOCK_RESERVE_RETRY_MIN_MS'):vm.index('static void nv_block_reserve_refill(struct work_struct *work);')]+fn('static void nv_block_reserve_mod_reclaimable')+fn('static void nv_block_reserve_kick')+fn('static void nv_block_reserve_refill(struct work_struct *work)\n{')+fn('static struct page *nv_block_reserve_pop')+fn('static unsigned long\nnv_block_reserve_shrinker_scan')+r'''
int main(void){
    int lost=0;
    nv_block_reserve_target=5;
    int expected[]={5000,10000,20000,40000,60000,60000};
    for(unsigned i=0;i<6;i++){
        delay=-1;nv_block_reserve_refill(NULL);assert(delay==expected[i]);
        for(unsigned j=0;j<100;j++)nv_block_reserve_kick();
        lost+=delay!=expected[i];
    }
    fprintf(stderr,"retry deadlines overridden=%d/6\n",lost);
    available=3;delay=-1;nv_block_reserve_refill(NULL);
    assert(total==3072 && delay==5000 && nv_block_reserve_blocks==3);
    available=2;delay=-1;nv_block_reserve_refill(NULL);
    assert(total==5120 && delay==-1 && nv_block_reserve_blocks==5);
    struct shrink_control sc={2};
    assert(nv_block_reserve_shrinker_scan(NULL,&sc)==2 && total==3072);
    nv_block_reserve_kick();lost+=delay!=60000;
    sc.nr_to_scan=9;
    assert(nv_block_reserve_shrinker_scan(NULL,&sc)==3 && !total && !head);
    assert(nv_block_reserve_shrinker_scan(NULL,&sc)==SHRINK_STOP);
    nv_block_reserve_target=0;delay=-1;nv_block_reserve_kick();assert(delay==-1);
    return !!lost;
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
