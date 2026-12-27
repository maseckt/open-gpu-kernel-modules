"""Verify that pre-walk failures reach the GM107 DMA caller."""
from pathlib import Path
import subprocess,sys,tempfile
tree=Path(sys.argv[1]) if len(sys.argv)>1 else Path.cwd()
k=tree/'src/nvidia/src/kernel'
v=(k/'mem_mgr/gpu_vaspace.c').read_text()
d=(k/'gpu/mem_mgr/arch/maxwell/virt_mem_allocator_gm107.c').read_text()
start='NV_STATUS\ngvaspaceUnmapChecked\n' if 'gvaspaceUnmapChecked' in v else 'void\ngvaspaceUnmap_IMPL\n'
func=v[v.index(start):v.index('NV_STATUS\ngvaspaceInvalidateTlb_IMPL')]
branch=d[d.index('    if (bUnmap)\n'):].split('    else',1)[0]
tlb=d[d.index('    // Invalidate VAS TLB entries.',d.index('    if (bUnmap)\n')):].split('#if NV_PRINTF_LEVEL_ENABLED',1)[0]
code=r'''
#include <stdio.h>
#include <assert.h>
#include <stdint.h>
typedef uint64_t NvU64;
typedef int NV_STATUS,OBJGPU,MMU_WALK_USER_CTX;
enum { NV_OK=0,NV_FALSE=0,NV_ERR_INVALID_ARGUMENT=1,NV_ERR_INVALID_STATE=2,VASPACE_FLAGS_SPARSIFIED=1 };
typedef struct {struct {int bSparse;}flags;} GVAS_BLOCK;
typedef struct {GVAS_BLOCK *pData;} EMEMBLOCK;
typedef struct {EMEMBLOCK *(*eheapGetBlock)(void*,NvU64,int);} Heap;
typedef struct {Heap *pHeap;int flags;} OBJGVASPACE;
static int fail,active,removed,walk,sparse;
static GVAS_BLOCK block;
static EMEMBLOCK mem={&block};
static EMEMBLOCK *lookup(void *p,NvU64 lo,int x){return fail==1?NULL:&mem;}
#define NV_ASSERT_OR_RETURN_VOID(x) do{if(!(x))return;}while(0)
#define NV_ASSERT_OR_RETURN(x,y) do{if(!(x))return y;}while(0)
#define NV_ASSERT_OK(x) assert((x)==0)
#define NV_PRINTF(...) ((void)0)
#define gvaspaceUnmap gvaspaceUnmap_IMPL
#define _gvaspaceMappingRemove(...) (fail==3?3:(removed++,0))
#define gvaspaceWalkUserCtxAcquire(...) (fail==2?2:(active++,0))
#define gvaspaceWalkUserCtxRelease(...) (active--)
#define mmuWalkSparsify(...) (sparse++,0)
#define mmuWalkUnmap(...) (walk++,0)
#define kbusFlush_HAL(...) ((void)0)
#define gvaspaceInvalidateTlb(...) (fail==4?4:0)
#define DMA_TLB_INVALIDATE 0
''' + func + r'''
int main(void){
 Heap heap={lookup};OBJGVASPACE vas={&heap,0},*pGVAS=&vas;OBJGPU *pGpu=NULL;
 int bUnmap=1,bad=0;NvU64 vaLo=0,vaHi=4095;
 int late=0;
 for(int i=0;i<3;i++)for(fail=0;fail<5;fail++){
    int status=0,deferInvalidate=0;void *pTgtPteMem=NULL;
    block.flags.bSparse=i==1;vas.flags=i==2;active=removed=walk=sparse=0;
''' + branch + tlb + r'''
    if(fail==4){
      assert(!active && status==4 && removed && (walk+sparse)==1);
      late++;continue;
    }
    if(status!=fail||active||removed!=!fail||walk!=(!fail&&!i)||sparse!=(!fail&&i!=0))bad++;
 }
 printf("Known limitation: %d TLB errors after tree removal and MMU walk; no hardware rollback tested\n",late);
 printf("VAS pre-walk: %d / 12 failed\n",bad);return !!bad;
}
'''
with tempfile.TemporaryDirectory() as tmp:
    for cc in ('gcc','clang'):
        exe=Path(tmp)/cc
        subprocess.run([cc,'-std=c17','-fsanitize=undefined','-fno-sanitize-recover=all','-x','c','-','-o',exe],input=code,text=True,check=True)
        if subprocess.run([exe]).returncode:sys.exit(1)
