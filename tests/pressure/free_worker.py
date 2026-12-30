"""Model worker dispatch and final drain; verify signed page deltas."""
from pathlib import Path
import subprocess as sp,sys,tempfile
ko=Path(sys.argv[1])/'kernel-open/nvidia'
nv=(ko/'nv.c').read_text()
vm=(ko/'nv-vm.c').read_text()
def fn(s,start):
    a=s.index(start)
    return s[a:s.index('\n}',a)+2]+'\n'
exitfn=fn(nv,'nv_module_state_exit(nv_stack_t *sp)')
assert exitfn.index('nv_kthread_q_stop(&nv_kthread_q)') < exitfn.index('flush_work(&nv_deferred_free_work)') < exitfn.index('nv_destroy_page_pools()')
assert vm.index('nv_kthread_q_stop(&mem_pool->scrubber_queue)')<vm.index('nv_mem_pool_free_page_list(mem_pool, &mem_pool->clean_list)')
code=r'''
#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
typedef struct {unsigned order,uncached;} nv_page_pool_t;
#define NV_NR_KERNEL_MISC_RECLAIMABLE_PRESENT 1
#define mod_node_page_state(a,b,c) (total+=(c))
#define atomic_long_add(d,c) (cnt+=(d))
long total,cnt;
''' +fn(vm,'static void nv_mem_pool_mod_node_reclaimable')+fn(vm,'static void nv_mem_pool_mod_misc_reclaimable')+r'''
typedef int NvBool,NV_STATUS,nv_state_t,NvU32;
enum { NV_OK=0, NV_TRUE=1, NV_FALSE=0, NV_MEMORY_CACHED=1 };
struct work_struct {int unused;};
typedef struct alloc {
    struct alloc *deferred_free_node;
    struct {unsigned guest,coherent,unencrypted,contig;} flags;
    unsigned import_sgt,usage_count,cache_type,pages,freed;
} nv_alloc_t;
static nv_alloc_t *head;
static unsigned pending,defer_uncached_free;
#define llist_node alloc
#define llist_add(node,l) ((*(node)=head),head=at,!*(node))
static nv_alloc_t *pop(void){nv_alloc_t *h=head;head=NULL;return h;}
#define llist_del_all(l) pop()
#define llist_for_each_entry_safe(a,n,h,f) for(a=h;a && ((n=a->f),1);a=n)
#define queue_work(q,w) (++pending)
#define nv_free_contig_pages(a) assert((a)->flags.contig && !(a)->pages++)
#define nv_free_system_pages(a) assert(!(a)->flags.contig && !(a)->pages++)
#define nvos_free_alloc(a) assert(!(a)->freed++ && !(a)->usage_count)
#define atomic64_dec_and_test(x) (!--*(x))
#define nv_printf(...)
#define NV_PRINT_AT(...)
#define NV_API_CALL
''' +fn(nv,'static void nv_deferred_free_worker')+fn(nv,'static NvBool nv_defer_free_pages')+fn(nv,'NV_STATUS NV_API_CALL nv_free_pages(')+r'''
int main(void){
    for(unsigned o=0;o<6;o++)for(unsigned u=0;u<2;u++){
        nv_page_pool_t p={o,u};
        nv_mem_pool_mod_misc_reclaimable(&p,3);
        assert(total==(3L<<o) && cnt==u*total);
        nv_mem_pool_mod_misc_reclaimable(&p,-3);
        assert(!cnt && !total);
    }
    nv_alloc_t a[256]={0};
    for(unsigned i=0;i<256;i++){
        nv_alloc_t *p=&a[i];
        p->flags.guest=i&1;p->import_sgt=i&2;p->flags.coherent=i&4;
        p->flags.unencrypted=i&8;p->cache_type=!!(i&16);p->flags.contig=i&32;
        defer_uncached_free=i&64;p->usage_count=1+!!(i&128);
        if(i&128){
            assert(!nv_free_pages(NULL,1,0,0,p));
            assert(!p->freed && !p->pages && p->usage_count==1);
        }
        assert(!nv_free_pages(NULL,1,0,0,p));
        unsigned queued=defer_uncached_free && !(i&31);
        assert(p->freed==!queued && p->pages==(!(i&3) && !queued));
        if(i==127 || i==255){
            assert(pending==1);pending=0;
            nv_deferred_free_worker(NULL);
            assert(!head);
        }
    }
    for(unsigned i=0;i<256;i++)assert(a[i].freed==1 && a[i].pages==!(i&3));
    puts("worker decisions=256/256 drains=2/2 deltas=12/12");
}
'''
with tempfile.TemporaryDirectory() as tmp:
    for cc in ('gcc','clang'):
        exe=Path(tmp)/cc
        sp.run([cc,'-O1','-no-pie','-fsanitize=address,undefined','-fno-sanitize-recover=all',
                '-x','c','-','-o',exe],input=code,text=True,check=True)
        sp.run([exe],check=True)
