"""Inject demand/shrinker activity before list detach and during sorting."""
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
#include <stddef.h>
typedef unsigned NvBool,NV_STATUS;
typedef unsigned long long NvU64;
enum { NV_FALSE=0,NV_TRUE=1,NV_OK=0,PAGE_SHIFT=12,HZ=100,pageblock_order=9 };
struct list_head {struct list_head *prev,*next;};
typedef struct {struct list_head list_node;unsigned long virt_addr;} nv_page_pool_entry_t;
typedef struct {unsigned long order,pages_owned,last_demand;struct list_head clean_list;} nv_page_pool_t;
static unsigned long jiffies=7000,stage,reason,locks,freed_count,mode;
static nv_page_pool_t pool;
#define INIT_LIST_HEAD(h) ((h)->next=(h)->prev=(h))
static void add(struct list_head *e,struct list_head *h){
    e->next=h->next;e->prev=h;h->next->prev=e;h->next=e;
}
static void list_move(struct list_head *e,struct list_head *h){
    e->prev->next=e->next;e->next->prev=e->prev;add(e,h);
}
static void splice(struct list_head *l,struct list_head *h){
    while(l->next!=l)list_move(l->next,h);
}
#define list_splice_init splice
#define list_splice splice
#define list_for_each_entry(e,h,m) for(e=(void*)(h)->next;(void*)e!=(void*)(h);e=(void*)e->m.next)
static unsigned long nv_mem_pool_move_pages(struct list_head *d,struct list_head *s,unsigned long n){
    while(n && s->next!=s){list_move(s->next,d);n--;}return n;
}
static int lock(void){
    if(++locks==stage){
        if(reason==1)pool.last_demand=jiffies;
        if(reason==2)pool.pages_owned-=3;
    }
    return 0;
}
#define os_acquire_mutex(p) lock()
#define os_release_mutex(p)
#define WARN_ON(p) assert(!(p))
#define READ_ONCE(p) (p)
#define time_before(a,b) ((long)((a)-(b))<0)
#define min(a,b) ((a)<(b)?(a):(b))
#define max(a,b) ((a)>(b)?(a):(b))
#define page_to_pfn(p) ((unsigned long)(p)>>12)
#define virt_to_page(p) (p)
#define sort(a,b,c,d,e) qsort(a,b,c,d)
#define kvmalloc_array(n,z,f) (mode==1?NULL:calloc(n,z))
#define kcalloc(n,z,f) (mode==2?NULL:calloc(n,z))
#define kfree free
#define kvfree free
#define nv_printf(...)
#define os_vram_pressure_event(...)
#define NV_PRESSURE_EVENT(...)
static void nv_mem_pool_release_pages(nv_page_pool_t *p,struct list_head *l,unsigned long n){
    nv_page_pool_entry_t *e;
    list_for_each_entry(e,l,list_node){freed_count++;if(!mode)assert(e->virt_addr>=1UL<<21);}
    assert(n==freed_count);
}
'''+vm[vm.index('#define NV_MEM_POOL_TRIM_PERIOD'):vm.index('static void nv_mem_pool_trim(struct work_struct *work);')]+fn('static unsigned long nv_mem_pool_trim_floor')+vm[vm.index('static int nv_mem_pool_entry_cmp'):vm.index('// Teardown cancels this work')]+r'''
int main(void){
    unsigned wrong=0,tests=0;
    for(unsigned o=0;o<=5;o++)for(mode=0;mode<3;mode++)
    for(stage=1;stage<=2;stage++)for(reason=0;reason<=2;reason++){
        pool=(nv_page_pool_t){.order=o,.pages_owned=(8192U>>o)+4};
        INIT_LIST_HEAD(&pool.clean_list);
        nv_page_pool_entry_t a[12];
        for(unsigned j=0;j<12;j++){
            a[j].virt_addr=j<4?(j+1UL)<<21:(j-4UL)<<(12+o);
            add(&a[j].list_node,&pool.clean_list);
        }
        locks=freed_count=0;
        unsigned rearm=nv_mem_pool_trim_pool(&pool);
        unsigned long remaining=0;nv_page_pool_entry_t *e;
        list_for_each_entry(e,&pool.clean_list,list_node){assert(++remaining<=12);}
        assert(remaining+freed_count==12);
        assert(pool.pages_owned+freed_count==(8192U>>o)+(reason==2?1:4));
        wrong+=reason?freed_count!=0||!rearm:freed_count!=4||rearm;
        tests++;
    }
    printf("idle trim policy mismatches=%u/%u\n",wrong,tests);return !!wrong;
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
