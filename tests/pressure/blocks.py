"""Exercise extracted allocation, rollback and release across mixed page sources."""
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
typedef unsigned NvBool,NvU32,NV_STATUS,nv_state_t;
typedef struct {unsigned long virt_addr,phys_addr;} nvidia_pte_t;
typedef struct {
 struct {unsigned node,zeroed,pool,unencrypted,aliased,coherent,contig,blocks,carveout;} flags;
 unsigned sysmem_kind,num_pages,order,cache_type,node_id,accounting_mm_work;
 nvidia_pte_t page_table[512];
} nv_alloc_t;
struct list_head { unsigned n; };
typedef struct {unsigned long virt_addr; struct list_head list_node;} nv_page_pool_entry_t;
typedef struct {unsigned node_id,order,pages_owned;struct list_head dirty_list;} nv_page_pool_t;
enum { NV_OK=0,NV_ERR_NO_MEMORY=1,NV_GFP_DMA32=1,NV_MEMORY_CACHED=1,PAGE_SIZE=4096,
       NV_FALSE=0,NV_TRUE=1,NV_UNCACHED_POOL_SUPPORTED=1,PAGE_SHIFT=12 };
static unsigned uncached_pool_max_mb=1,nodes=1,mask,issued,limit,avail[2],live[512],uc[512];
static unsigned bad,changes,tests,account,metadata,fail_at,interleave,queued;
static long nv_uncached_pool_pages,node_total;
static nv_page_pool_t pools[2];
#define READ_ONCE(x) (x)
#define NV_MIN(a,b) ((a)<(b)?(a):(b))
#define NV_CEIL(a,b) (((a)+(b)-1)/(b))
#define nv_get_kern_phys_address(v) (v)
#define nv_printf(...)
#define numa_mem_id() 0
#define num_online_nodes() nodes
#define nv_compute_gfp_mask(n,a) mask
#define nv_mem_pool_get(n,o) (&pools[0])
#define nv_mem_pool_get_uncached(n,o) (&pools[1])
#define NV_ALLOC_PAGES_NODE(x,n,o,g) ((x)=take(0))
#define NV_GET_FREE_PAGES(x,o,g) ((x)=take(0))

#define NV_FREE_PAGES(x,o) release(x,o)
#define nv_account_mm_alloc(n) (++account)
#define nv_set_memory_decrypted_zeroed(...)
static unsigned long take(unsigned uncached){
    if(issued==limit)return 0;
    ++issued;assert(!live[issued]);live[issued]=1;uc[issued]=uncached;
    return (unsigned long)issued<<20;
}
static void release(unsigned long x,unsigned order){
    unsigned j=x>>20; assert(live[j]);live[j]=0;bad+=uc[j];
}
static void nv_set_memory_type(nv_alloc_t *a,unsigned first,unsigned count,unsigned cached){
    assert(first+count<=a->num_pages);
    for(unsigned i=first;i<first+count;i+=1U<<a->order){
        unsigned j=a->page_table[i].virt_addr>>20;
        assert(live[j] && uc[j]==cached);
        uc[j]=!cached;changes++;
    }
}

typedef unsigned long long NvU64;
typedef unsigned gfp_t;
#define NV_BLOCK_RESERVE_PAGES 16U
#define NV_BLOCK_RESERVE_ORDER 4U
#define nv_block_reserve_target 0
#define nv_block_reserve_take(n,g,o) (abort(),(struct page*)0)
#define nv_block_reserve_kick()
#define NV_VRAM_PRESSURE_SYSMEM_BLOCK_RESERVE taken
#define NV_VRAM_PRESSURE_SYSMEM_BLOCK_TAIL left
enum { NV_MEMORY_WRITECOMBINED=2,NV_SYSMEM_CACHED,NV_SYSMEM_WC,NV_SYSMEM_UC };
static long nv_sysmem_used_pages[6];
#define atomic_long_add(n,p) (*(p)+=(long)(n))
#define atomic_long_sub(n,p) (*(p)-=(long)(n))
#define NV_PRESSURE_COUNTERS 1
enum {__GFP_DIRECT_RECLAIM=2,__GFP_RETRY_MAYFAIL=4,__GFP_NORETRY=8,__GFP_NOWARN=16,
      __GFP_COMP=32,NV_SYSMEM_BLOCK_ORDER=3,NV_SYSMEM_BLOCK_PAGES=8};
static unsigned sysmem_blocks,budget,attempts,splits,taken,left,returns;
struct page {unsigned long addr;} block[8];
#define page_address(p) _Generic((p),struct page*:address,default:identity)(p)
static unsigned long address(struct page *p){return p->addr;}
static unsigned long identity(void *v){return (unsigned long)v;}
static struct page *alloc_pages_node(int node,unsigned flags,unsigned order){
    assert(order==3 && flags==((mask&~6U)|24) && node==0);
    if(attempts++==budget)return NULL;
    for(unsigned j=0;j<8;j++){block[j].addr=take(0);assert(block[j].addr);}
    return block;
}
#define split_page(p,o) (++splits)
#define NV_PRESSURE_EVENT(id,n) NV_VRAM_PRESSURE_##id+=(n)
#define NV_VRAM_PRESSURE_SYSMEM_BLOCK taken
#define NV_VRAM_PRESSURE_SYSMEM_BLOCK_FALLBACK left
#define os_vram_pressure_event(id,n) ((id)+=(n))
#define page_to_nid(p) 0
#define nv_account_mm_free(p) assert(account--==1)
#define nv_set_memory_encrypted(...)
#define nv_mem_pool_free_pages(p,a) (++returns,NV_ERR_NO_MEMORY)
#define nv_mem_pool_free_uncached_pages(p,a) (++returns,NV_ERR_NO_MEMORY)
'''+fn('static void\nnv_alloc_set_page\n')+fn('static NvBool nv_uncached_pool_usable(')+r'''
static unsigned nv_mem_pool_alloc_pages(nv_page_pool_t *p,nv_alloc_t *a,unsigned start,unsigned n){
    unsigned k=p==pools+1,got=NV_MIN(avail[k],n);
    for(unsigned i=0;i<got;i++)nv_alloc_set_page(a,start+i,take(k));
    return got;
}
'''+fn('static NvBool nv_sysmem_blocks_usable')+fn('static unsigned int nv_alloc_sysmem_blocks(')+fn('NV_STATUS\nnv_alloc_system_pages\n')+fn('void\nnv_free_system_pages\n')+r'''
int main(void){
    for(unsigned i=0;i<256;i++){
        nv_alloc_t a={.order=i&1,.num_pages=16};
        a.flags.contig=i&2;a.flags.unencrypted=i&4;a.flags.carveout=i&8;
        a.flags.coherent=i&16;a.flags.aliased=i&32;sysmem_blocks=1;
        assert(!!nv_sysmem_blocks_usable(&a,((i&64)?1:0)|((i&128)?32:0))==!i);
    }
    unsigned mismatch=0,gauge=0;
    mask=6|64|128;
    for(sysmem_blocks=0;sysmem_blocks<2;sysmem_blocks++)
    for(unsigned n=7;n<=26;n++)for(unsigned u=0;u<=2;u++)for(unsigned c=0;c<=2;c++)
    for(budget=0;budget<4;budget++){
        unsigned b=sysmem_blocks?NV_MIN(budget,(n-u-c)/8):0;
        unsigned tail=n-u-c-b*8;
        for(limit=n-tail;limit<=n;limit++){
            nv_alloc_t a={.num_pages=n,.flags.zeroed=1,.cache_type=(n&1)?2:0};
            attempts=splits=taken=left=issued=returns=0;avail[0]=c;avail[1]=u;
            unsigned rc=nv_alloc_system_pages(NULL,&a);
            assert((!!rc)==(limit<n) && issued==limit && account==!rc);
            gauge+=nv_sysmem_used_pages[(n&1)?NV_SYSMEM_WC:NV_SYSMEM_UC]!=(!rc?n:0);
            mismatch+=splits!=b || a.flags.blocks!=!!b || attempts!=b+(sysmem_blocks&&tail>=8) ||
                      taken!=b*8*4096 || left!=((sysmem_blocks&&tail>=8)?tail*4096:0);
            if(!rc){
                for(unsigned j=1;j<=n;j++)assert(live[j]&&uc[j]);
                nv_free_system_pages(&a);
                assert(!splits || !returns);
            }
            assert(!account&&!bad);
            for(unsigned k=0;k<6;k++)assert(!nv_sysmem_used_pages[k]);
            for(unsigned j=1;j<=n;j++)assert(!live[j]);
            tests++;
        }
    }
    printf("mixed alloc/free mismatches=%u/%u gauge=%u\n",mismatch,tests,gauge);
    return !!(mismatch||gauge);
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
