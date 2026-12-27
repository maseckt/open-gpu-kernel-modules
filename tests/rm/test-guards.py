"""Host checks of the cleanup and pre-split branches. No kernel module build."""
from pathlib import Path
import subprocess, sys, tempfile

root = Path(sys.argv[1]) if len(sys.argv)>1 else Path.cwd()
k = root/'src/nvidia/src/kernel'
gr = (k/'gpu/gr/kernel_graphics.c').read_text().split('\nkgraphicsCreateGoldenImageChannel_IMPL\n',1)[1]
cleanup = gr.split('\ncleanup:\n',1)[1].split('    // Restore the reentrancy count',1)[0]
vm = (k/'mem_mgr/virtual_mem.c').read_text().split('\nvirtmemUnmapFrom_IMPL\n',1)[1]
guard = vm[vm.index('    NvU64 unmapSize ='):vm.index('    if (FLD_TEST_DRF(OS46, _FLAGS, _KERNEL_MAPPING')]
code = r'''
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
typedef uint64_t NvU64;
typedef int NV_STATUS, NvBool;
enum { NV_OK=0, NV_ERR_INVALID_STATE=1, NV_ERR_INVALID_ARGUMENT=2, RMAPI_GPU_LOCK_INTERNAL=1 };
#define NV_ASSERT_OK_OR_CAPTURE_FIRST_ERROR(s,e) do{int r=(e);if(r && !(s))s=r;}while(0)
#define rmGpuLocksAcquire(...) (acquired++,lockError)
#define rmapiGetInterface(i) (&apis[i])
#define portMemFree free
typedef struct api {int (*Free)(struct api *,int,int); int gpu;} API;
static int freed, mode;
static int release(API *p,int a,int b){freed++;mode=p->gpu;return 0;}
static int test_cleanup(int bAcquireLock,int lockError,int status,int bRetainGoldenImageChannel){
 API apis[]={{release,0},{release,1}},*pRmApi=&apis[!bAcquireLock];
 struct {struct {int bConstructed;} goldenImageChannelInfo;} gr={{1}},*pKernelGraphics=&gr;
 void *pVaParams=NULL,*pMemAllocParams=NULL,*pChannelGPFIFOAllocParams=NULL;
 int acquired=0,hClientId=5,expected=status?status:(bAcquireLock?lockError:0);
 freed=0;mode=-1;
''' + cleanup + r'''
 return status!=expected || acquired!=bAcquireLock ||
        freed!=(!bRetainGoldenImageChannel||expected!=0) ||
        (freed && mode!=(!bAcquireLock||!lockError));
}
#define NV_ASSERT_OR_RETURN(x,y) do{if(!(x))return y;}while(0)
#define NV_CHECK_OR_RETURN(l,x,y) NV_ASSERT_OR_RETURN(x,y)
#define portSafeAddU64(a,b,c) (!__builtin_add_overflow(a,b,c))
#define gpuIsSplitVasManagementServerClientRmEnabled(g) split
#define _virtmemAlignPartialUnmap(...) realign
static int check(NvU64 base,NvU64 len,NvU64 dmaOffset,NvU64 size,int reserve,int rpc,int split,int realign,int explicit){
 struct desc {NvU64 Size;} desc={len};
 struct {NvU64 DmaOffset;struct desc *pMemDesc;} info={base,&desc},*pDmaMappingInfo=&info;
 struct {NvU64 size;int *pbRetained;} params={size,explicit?&explicit:NULL},*pParams=&params;
 struct {int bReserveVaOnAlloc,bRpcAlloc;} obj={reserve,rpc},*pVirtualMemory=&obj,*pMemory=&obj;
 int bIsIndirectPeer=0;
''' + guard + r'''
 return NV_OK;
}
int main(void){
 int bad=0,total=0;
 for(int i=0;i<2;i++)for(int j=0;j<2;j++)for(int k=0;k<2;k++)for(int r=0;r<2;r++){
  total++;bad+=test_cleanup(i,j*9,k*7,r);
 }
 printf("1498: %d / %d failed\n",bad,total);
 int locks=bad;bad=total=0;
#define CASE(want,...) do{total++;if(check(__VA_ARGS__)!=(want))bad++;}while(0)
 CASE(0,4096,8192,4096,8192,0,0,0,0,1);
 CASE(0,4096,8192,4096,4096,1,0,0,0,1);
 CASE(0,4096,8192,8192,4096,1,0,0,0,1);
 CASE(1,4096,8192,5000,1000,1,0,0,1,1);
 CASE(2,4096,8192,8192,4096,0,0,0,0,1);
 CASE(2,4096,8192,8192,4096,0,1,1,0,1);
 CASE(0,4096,8192,8192,4096,0,1,0,0,1);
 CASE(0,4096,8192,8192,4096,0,0,0,0,0);
 CASE(2,4096,8192,4095,4096,1,0,0,0,1);
 CASE(2,4096,8192,8192,4097,1,0,0,0,1);
 CASE(2,4096,8192,4096,0,1,0,0,0,1);
 CASE(2,4096,8192,8192,UINT64_MAX,1,0,0,0,1);
 CASE(2,UINT64_MAX-2047,4096,UINT64_MAX-2047,512,1,0,0,0,1);
 printf("1653: %d / %d failed\n",bad,total);
 return !!(bad+locks);
}
'''
with tempfile.TemporaryDirectory() as tmp:
    for cc in ('gcc','clang'):
        exe=Path(tmp)/cc
        subprocess.run([cc,'-std=c17','-fsanitize=undefined','-fno-sanitize-recover=all','-x','c','-','-o',exe],input=code,text=True,check=True)
        if subprocess.run([exe]).returncode:sys.exit(1)
