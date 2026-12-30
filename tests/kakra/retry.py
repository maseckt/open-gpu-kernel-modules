"""Verify GFP flags for fallback-capable, discontiguous sysmem only."""
from pathlib import Path
import subprocess as sp,sys,tempfile
tree=Path(sys.argv[1])
src=(tree/'kernel-open/nvidia/nv-vm.c').read_text()
sysmem=(tree/'src/nvidia/src/kernel/mem_mgr/system_mem.c').read_text()
i=src.index('static unsigned int nv_compute_gfp_mask(')
mask=src[i:src.index('\n}',i)+2]
tag=sysmem.index('memdescTagAlloc(rmStatus, NV_FB_ALLOC_RM_INTERNAL_OWNER_UNNAMED_TAG_132')
gate=sysmem[sysmem.rindex('    }',0,tag)+5:tag]
code=r'''
#include <stdio.h>
#include <assert.h>
#define NV_GFP_KERNEL 1
#define NV_GFP_DMA32 2
#define __GFP_RETRY_MAYFAIL 4
#define __GFP_NORETRY 8
#define __GFP_ACCOUNT 16
#define __GFP_ZERO 32
#define __GFP_THISNODE 64
#define __GFP_COMP 128
#define LINUX_VERSION_CODE 700
#define KERNEL_VERSION(a,b,c) 514
#define nv_requires_dma_remap(nv) 1
#define nv_is_dma_direct(dev) 0
#define nv_max_sysmem_address 100
#define memdescGetContiguity(d,a) ((d)->flags.contig)
#define memdescSetFlag(d,f,v) ((d)->flags.fail_fast=(v))
#define NV_TRUE 1
#define RS_PRIV_LEVEL_KERNEL 1
#define FLD_TEST_DRF(n,a,f,v,x) ((x)&(1U<<24))
struct device {unsigned *dma_mask;};
typedef struct {unsigned force_dma32_alloc;} nv_state_t;
typedef struct {struct device *dev;unsigned order;struct {unsigned zeroed,node,fail_fast,contig;}flags;} nv_alloc_t;
'''+mask+r'''
int main(void){
    unsigned wrong=0;
    for(unsigned b=0;b<1024;b++){
        struct {struct {unsigned privLevel;} secInfo;} ctx={{!!(b&256)}},*pCallContext=&ctx;
        struct {unsigned attr2;} data={(b&512)?(1U<<24):0},*pAllocData=&data;
        unsigned bRetry=b&1,bScanoutCarveoutAllocated=b&2;
        nv_state_t nv={b&4};
        nv_alloc_t a={.order=(b>>6)&3,.flags={b&8,b&16,0,b&32}},*pMemDesc=&a;
        '''+gate+r'''
        unsigned want=(bRetry || (b&768)==768) && !bScanoutCarveoutAllocated && !a.flags.contig && a.order;
        unsigned f=nv_compute_gfp_mask(&nv,&a);
        assert((f&~12U)==(1|16|(nv.force_dma32_alloc?2:0)|(a.flags.zeroed?32:0)|(a.flags.node?64:0)|(a.order?128:0)));
        wrong+=(f&12)!=(want?8:4);
    }
    printf("wrong retry policy %u/1024\n",wrong);
    return !!wrong;
}
'''
with tempfile.TemporaryDirectory() as tmp:
    errors=0
    for cc in ('gcc','clang'):
        exe=Path(tmp)/cc
        sp.run([cc,'-O1','-no-pie','-fsanitize=address,undefined','-fno-sanitize-recover=all',
                '-x','c','-','-o',exe],input=code,text=True,check=True)
        rc=sp.run([exe]).returncode
        assert rc in (0,1)
        errors+=rc
    sys.exit(bool(errors))
