"""Exercise the UVM pages callback at PMA's inclusive physical limit."""
from pathlib import Path
import subprocess as sp, sys, tempfile
tree=Path(sys.argv[1]).resolve()
pma=(tree/'src/nvidia/src/kernel/gpu/mem_mgr/phys_mem_allocator/phys_mem_allocator.c').read_text()
assert 'NV_IS_ALIGNED((allocationOptions->physEnd + 1), pageSize)' in pma
assert 'evictPhysEnd   = NV_MIN(allocationOptions->physEnd, evictPhysEnd)' in pma
uvm=(tree/'kernel-open/nvidia-uvm/uvm_pmm_gpu.c').read_text()
i=uvm.index('static NV_STATUS uvm_pmm_gpu_pma_evict_pages(')
code=r'''
#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
typedef unsigned NvU32,NV_STATUS,uvm_page_index_t,UVM_PMA_GPU_MEMORY_TYPE;
typedef unsigned long long NvU64;
typedef struct {NvU64 address; bool is_zero;} uvm_gpu_chunk_t,uvm_gpu_root_chunk_t;
typedef struct {int lock,pma;} uvm_pmm_gpu_t;
#define UVM_CHUNK_SIZE_MAX (2ULL<<20)
#define NV_OK 0
#define NV_ERR_NO_MEMORY 1
#define NV_ERR_INVALID_ARGUMENT 2
#define UVM_PMA_GPU_MEMORY_TYPE_PROTECTED 1
#define UVM_PMA_CALLED_FROM_PMA_EVICTION 1
#define UVM_PMA_ALLOCATE_CONTIGUOUS 2
#define UVM_PMA_FREE_IS_ZERO 4
#define FREE_ROOT_CHUNK_MODE_PMA_EVICTION 0
#define FREE_ROOT_CHUNK_MODE_SKIP_PMA_FREE 1
#define UVM_ASSERT assert
#define IS_ALIGNED(x,y) ((x)%(y)==0)
#define pma_uses_protected_memory() 0
#define min(a,b) ((a)<(b)?(a):(b))
#define uvm_mutex_lock(l) assert(!(*(l))++)
#define uvm_mutex_unlock(l) assert(1==(*(l))--)
#define uvm_pmm_should_inject_pma_eviction_error(p) 0
static uvm_gpu_chunk_t chunks[2];
static unsigned picks, rejected, transferred, tail, rollback, fail;
static int pick(uvm_gpu_chunk_t **out){
    assert(picks<2);
    if(fail && picks==1)return 17;
    *out=chunks+picks++;
    return 0;
}
#define pick_and_evict_root_chunk_retry(p,t,c,out) pick(out)
#define root_chunk_from_chunk(p,c) (c)
#define free_root_chunk(p,r,m) do{assert(r==chunks+picks-1);if(m)transferred++;else rejected++;}while(0)
static void nvUvmInterfacePmaFreePages(int p,NvU64 *a,NvU64 n,NvU64 s,unsigned f){
    assert(f&1);
    if(f&2){
        assert(*a==chunks[picks-1].address+UVM_CHUNK_SIZE_MAX-n*s);
        assert(!!(f&4)==chunks[picks-1].is_zero);
        tail+=n;
    }else{
        assert(!!(f&4)==chunks[0].is_zero);
        for(unsigned j=0;j<n;j++)assert(a[j]==chunks[0].address+j*s);
        rollback+=n;
    }
}
'''+uvm[i:uvm.index('\n}',i)+2]+r'''
int main(void){
    unsigned wrong=0,total=0;
    const NvU64 z=UVM_CHUNK_SIZE_MAX;
    for(NvU64 s=65536;s<=z;s*=2) {
        if(s!=65536 && s!=131072 && s!=z)continue;
        unsigned per=z/s;
        for(unsigned prefix=0;prefix<=1;prefix++)
        for(unsigned take=1;take<=per;take++)
        for(unsigned zero=0;zero<4;zero++)
        for(unsigned mode=0;mode<6;mode++){
            if((mode==3 && prefix)||(mode==4 && !prefix))continue;
            uvm_pmm_gpu_t p={0};
            NvU64 a[64]={0},base=4*z;
            chunks[0]=(uvm_gpu_chunk_t){base,zero&1};
            chunks[1]=(uvm_gpu_chunk_t){base+z,!!(zero&2)};
            NvU64 end=base+(prefix+1)*z-1;
            NvU64 lo=base+(mode==3?s:0);
            NvU64 hi=end+(mode==1?s:0)-(mode==2?s:0);
            if(mode==5)hi=base+prefix*z+s-1;
            if(mode==5 && s==z)continue;
            if(mode==2 && s==z)continue;
            picks=rejected=transferred=tail=rollback=0;
            fail=mode==4;
            unsigned n=prefix*per+take;
            unsigned rc=uvm_pmm_gpu_pma_evict_pages(&p,s,a,n,lo,hi,0);
            unsigned expected=mode<=1?0:fail?17:1;
            assert(!p.lock);
            total++;
            if(rc!=expected){wrong++;continue;}
            if(rejected!=(expected==1) || transferred!=prefix+!expected){wrong++;continue;}
            assert(rollback==(expected?prefix*per:0) && tail==(expected?0:per-take));
            if(!rc)for(unsigned j=0;j<n;j++)assert(a[j]==base+j*s);
        }
    }
    printf("callback deviations=%u/%u\n",wrong,total);
    return !!wrong;
}
'''
with tempfile.TemporaryDirectory() as d:
    errors=[]
    for cc in ('gcc','clang'):
        exe=Path(d)/cc
        sp.run([cc,'-fsanitize=address,undefined','-fno-sanitize-recover=all','-x','c','-','-o',exe],input=code,text=True,check=True)
        errors.append(sp.run([exe]).returncode)
    sys.exit(any(errors))
