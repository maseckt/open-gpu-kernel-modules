"""Host regression checks for prepared NVIDIA sources. No driver loading."""
from pathlib import Path
import sys, subprocess, tempfile

root = Path(sys.argv[1]) / 'src/nvidia/src'
vm = (root/'kernel/mem_mgr/virtual_mem.c').read_text()
rs = (root/'libraries/resserv/src/rs_server.c').read_text()
mapping = (root/'kernel/rmapi/mapping.c').read_text()
client = (root/'kernel/rmapi/client.c').read_text()
checks = {
    'explicit unmap opts into rollback': 'params.pbRetained = &bRetained;' in mapping,
    'client forwards retention': 'unmapFromParams.pbRetained = pParams->pbRetained;' in client,
    'rollback for size zero': 'pParams->pbRetained && *pParams->pbRetained' in rs,
    'DMA failure retains ordinary explicit mapping': '*pParams->pbRetained = NV_TRUE;' in vm,
    'no independent client rounding': 'NV_ERR_INVALID_STATE' in vm[vm.index('if (bPartialUnmap && !bIsIndirectPeer'):vm.index('NV_ASSERT_OR_RETURN(!bPartialUnmap || !bIsIndirectPeer')],
    'only sysmem promotion': 'addrSpace != ADDR_SYSMEM)' in vm and 'pDmaMappingInfo->mapPageSize != RM_PAGE_SIZE' in vm,
    'preserve split metadata': all(f'pDmaMappingInfo{x}->{field}' in vm for x in ('Left','Right','Unmap') for field in ('aperture','bNeedL2InvalidateAtUnmap')),
}
for name, ok in checks.items():
    print('PASS' if ok else 'FAIL', name)
if not all(checks.values()):
    sys.exit(1)

# Compile the actual arithmetic from the patched helpers with host equivalents
# of NVIDIA integer macros. Hardware and object lookups are outside this test.
align = vm[vm.index('    effPageSize = NV_MAX'):vm.index('    if (_virtmemMappingForbidsPartialUnmap',vm.index('    effPageSize = NV_MAX'))]
shift = vm[vm.index('    if ((bigPageSize <= RM_PAGE_SIZE)',vm.index('virtmemNormalizeShiftedFullUnmap\n')):]
shift = shift[:shift.index('    NV_PRINTF')]
retain = vm[vm.index('            if ((pParams->pbRetained != NULL)'):]
retain = retain[:retain.index('\n        }\n')]
rollback = rs[rs.index('    if (status != NV_OK && (bPartialUnmap ||'):]
rollback = rollback[:rollback.index('\n    {')]
c = r'''
#include <stdint.h>
#include <stddef.h>
#include <assert.h>
#define NV_FALSE 0
#define NV_MAX(a,b) ((a)>(b)?(a):(b))
#define NV_MIN(a,b) ((a)<(b)?(a):(b))
#define NV_U64_MAX UINT64_MAX
#define ONEBITSET(x) ((x) && !((x)&((x)-1)))
#define NV_ALIGN_DOWN64(x,p) ((x)&~((p)-1))
#define NV_ALIGN_UP64(x,p) NV_ALIGN_DOWN64((x)+(p)-1,p)
#define NV_IS_ALIGNED64(x,p) (!((x)&((p)-1)))
#define RM_PAGE_SIZE 4096ULL
typedef uint64_t U;
#define NV_TRUE 1
#define NV_OK 0
#define _P2P_ENABLE 1
#define _KERNEL_MAPPING 2
#define _NONE 0
#define _ENABLE 2
#define FLD_TEST_DRF(n,f,field,value,flags) (((flags)&(field))==(value))
static void failure(int explicitRequest,int sized,int rpc,int reserve,int peer,int bar,int flags,int expected){
 int retained=0,status=NV_OK,dmaStatus=42,bIsIndirectPeer=peer,bPartialUnmap=sized;
 struct params {int *pbRetained;} params={explicitRequest?&retained:0},*pParams=&params;
 struct memory {int bRpcAlloc;} memory={rpc},*pMemory=&memory;
 struct vm {int bReserveVaOnAlloc;} vm={reserve},*pVirtualMemory=&vm;
 struct dma {int bP2P, Flags;} dma={bar,flags},*pDmaMappingInfo=&dma;
''' + retain + r'''
 assert(!expected && !retained);
 return;
failed:
 assert(expected && retained && status==42);
''' + rollback + r'''
     return;
 assert(0);
}
static int split(U mapLo,U mapHi,U reqLo,U reqHi,U descPageSize,U mapPageSize,U lo,U hi){
 U effPageSize,mask,alignedLo,alignedHi;
''' + align + r'''
 assert(alignedLo==lo && alignedHi==hi);
 return 1;
}
static int normalize(U bigPageSize,U vaStart,U vaSize,U reqLo){
 U shift, out, *pUnmapDmaOffset=&out;
''' + shift + r'''
 return 1;
}
int main(void){
 failure(1,0,0,1,0,0,0,1);
 failure(1,1,0,1,0,0,0,1);
 failure(0,0,0,1,0,0,0,0);
 failure(0,1,0,1,0,0,0,0);
 failure(1,0,1,1,0,0,0,0);
 failure(1,0,0,0,0,0,0,0);
 failure(1,0,0,1,1,0,0,0);
 failure(1,0,0,1,0,1,0,0);
 failure(1,0,0,1,0,0,1,0);
 failure(1,0,0,1,0,0,2,0);
 assert(split(0,131072,4096,8192,65536,4096,0,65536));
 assert(split(0,131072,65535,65537,4096,65536,0,131072));
 assert(split(23,8100,24,8099,4096,4096,23,8100));
 assert(split(0,UINT64_MAX,UINT64_MAX-2,UINT64_MAX-1,4096,4096,UINT64_MAX-4095,UINT64_MAX));
 assert(!split(0,8192,0,4096,4096,4096,0,0));
 assert(!split(0,8192,1,7,0,0,0,0));
 assert(!split(0,8192,1,7,4097,4096,0,0));
 for(U i=0;i<=65536;i++){
   assert(normalize(65536,65536,327680,65536+i)==(i>=4096 && i<65536));
   assert(!normalize(131072,131072,262144,131072+i));
   assert(!normalize(65536,65537,327680,65537+i));
   assert(!normalize(65536,65536,327681,65536+i));
 }
}
'''
with tempfile.TemporaryDirectory() as d:
    for cc in ('gcc','clang'):
        exe = Path(d)/cc
        subprocess.run([cc,'-x','c','-','-fsanitize=undefined','-fno-sanitize-recover=all','-o',exe],input=c.encode(),check=True)
        subprocess.run([exe],check=True)
        print(cc, 'range and DMA failure branch tests passed')
