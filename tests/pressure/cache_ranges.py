"""Verify aligned range selection, boundaries and unchanged page fallback."""
from pathlib import Path
import subprocess as sp,sys,tempfile
vm=(Path(sys.argv[1])/'kernel-open/nvidia/nv-vm.c').read_text()
code=r'''
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef unsigned NvU32,NvBool,NV_STATUS;
#define NV_SET_PAGES_ARRAY_UC_PRESENT 1
#define NV_UNCACHED_POOL_SUPPORTED 1
#define NV_OK 0
#define PAGE_SIZE 4096
#define ARRAY_SIZE(a) (sizeof(a)/sizeof(*(a)))
struct page {unsigned uc;};
typedef struct {unsigned phys_addr;} nvidia_pte_t;
typedef struct {struct {unsigned contig,blocks;} flags;nvidia_pte_t page_table[128];} nv_alloc_t;
static struct page pages0[128];
static unsigned mode,barriers,unmaps,wb_batches;
#define NV_GET_PAGE_STRUCT(i) (&pages0[(i)/4096])
#define os_alloc_mem(out,n) (mode?1:(!(*(out)=malloc(n))))
#define os_free_mem(p) free(p)

typedef unsigned long long NvU64;
#define NV_SYSMEM_BLOCK_PAGES 8U
#define PAGE_SHIFT 12
#define NV_SET_PAGES_UC_PRESENT 1
static unsigned calls;
static int change(struct page *p,unsigned n,unsigned cached){
    if(n>1){assert(n%8==0 && (p-pages0)%8==0);calls++;}
    for(unsigned j=0;j<n;j++){assert(p[j].uc==cached);p[j].uc=!cached;}
    return 0;
}
#define set_pages_uc(p,n) change(p,n,0)
#define set_pages_wb(p,n) change(p,n,1)
static void set_pages_array_wb(struct page **p,unsigned n){
    wb_batches++;for(unsigned i=0;i<n;i++){assert(p[i]->uc);p[i]->uc=0;}
}
static void set_pages_array_uc(struct page **p,unsigned n){
    for(unsigned i=0;i<n;i++){assert(!p[i]->uc);p[i]->uc=1;}
}
'''+vm[vm.index('static inline int nv_set_page_range_memory_type'):vm.index('static NvU64 nv_max_sysmem_address')]+r'''
int main(void){
    unsigned wrong=0,tests=0;
    for(mode=0;mode<2;mode++)for(unsigned on=0;on<2;on++)
    for(unsigned hole=0;hole<=32;hole++)for(unsigned first=0;first<=15;first++)
    for(unsigned end=first;end<=32;end++){
        nv_alloc_t a={.flags.blocks=on};
        for(unsigned j=0;j<32;j++)a.page_table[j].phys_addr=(j==hole?65:j)*4096;
        unsigned runs=0,prev=0;
        for(unsigned j=0;j<32;j+=8){
            unsigned ok=on && j>=first && j+8<=end && hole/8!=j/8;
            runs+=ok&&!prev;prev=ok;
        }
        calls=0;
        nv_set_memory_type(&a,first,end-first,0);
        for(unsigned j=0;j<32;j++)assert(pages0[j==hole?65:j].uc==(j>=first&&j<end));
        nv_set_memory_type(&a,first,end-first,1);
        for(unsigned j=0;j<128;j++)assert(!pages0[j].uc);
        wrong+=calls!=runs*2;tests++;
    }
    printf("range batching mismatches=%u/%u\n",wrong,tests);
    return !!wrong;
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
