"""Exercise the actual GR deferred initialization function with host allocation failures."""
from pathlib import Path
import subprocess as sp,sys,tempfile
here=Path(__file__).resolve().parent
root=here.parents[1]
s=(root/'src/nvidia/src/kernel/gpu/gr/kernel_graphics.c').read_text()
i=s.index('NV_STATUS\nkgraphicsInitializeDeferredStaticData_IMPL\n')
body=s[i:s.index('\n}',i)+2]
code=r'''
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef unsigned NvU32,NvHandle;
typedef int NV_STATUS,NvBool,OBJGPU,KernelMIGManager,MIG_INSTANCE_REF,RM_ENGINE_TYPE,Subdevice,RsClient;
typedef struct { int engineContextBuffersInfo[1]; } NV2080_CTRL_INTERNAL_STATIC_GR_GET_CONTEXT_BUFFERS_INFO_PARAMS;
typedef struct {int bInitialized; struct {int *pContextBuffersInfo;} staticInfo;} KGRAPHICS_PRIVATE_DATA;
typedef struct {KGRAPHICS_PRIVATE_DATA *pPrivate; unsigned instance; int bCollectingDeferredStaticData;
 struct {struct {int bAllocated;} pGlobalCtxBuffers[1];} globalCtxBuffersInfo;} KernelGraphics;
typedef struct api {int (*Control)(struct api*,int,int,int,void*,size_t);int (*Free)(struct api*,int,int);} RM_API;
static int fail,allocs,clients,controls,globals;
static int ctrl(RM_API*a,int h,int sub,int cmd,void*p,size_t n){
    controls++;*(int*)p=42;return fail==3?31:0;
}
static int release(RM_API*a,int h,int v){assert(h==7&&v==7&&clients==1);clients--;return 0;}
static RM_API api={ctrl,release};
static void *allocate(size_t size){return ++allocs==fail?NULL:malloc(size);}
#define portMemAllocNonPaged allocate
#define portMemSet memset
#define portMemCopy(d,n,s,m) memcpy(d,s,m)
#define portMemFree free
#define NV_TRUE 1
#define NV_FALSE 0
#define NV_OK 0
#define NV_ERR_NO_MEMORY 81
#define NV_ERR_NOT_READY 19
#define NV_ERR_INVALID_STATE 64
#define NV01_NULL_OBJECT 0
#define NV2080_CTRL_CMD_INTERNAL_STATIC_KGR_GET_CONTEXT_BUFFERS_INFO 0
#define GPU_GFID_PF 0
#define GPU_GET_KERNEL_MIG_MANAGER(x) NULL
#define rmapiGetInterface(x) (&api)
#define vgpuGetCallingContextGfid(g,v) (*(v)=0,0)
#define vgpuIsCallingContextPlugin(g,v) (*(v)=0,0)
#define IS_MODS_AMODEL(g) 0
#define IS_MIG_IN_USE(g) 0
#define KMIGMGR_SWIZZID_INVALID 0
#define kmigmgrGetMIGReferenceFromEngineType(...) 0
#define pKernelMIGGpuInstance unused
#define serverGetClientUnderLock(...) 0
#define subdeviceGetByHandle(...) 0
#define kmigmgrGetInstanceRefFromDevice(...) 0
#define kmigmgrGetGlobalToLocalEngineType(...) 0
#define RM_ENGINE_TYPE_GR_IDX(x) 0
#define gpuIsClientRmAllocatedCtxBufferEnabled(x) 0
#define kgraphicsAllocGrGlobalCtxBuffers_HAL(...) (++globals,0)
#define _kgraphicsInternalClientAlloc(g,k,s,c,d,u) (++clients,*(c)=7,0)
#define NV_ASSERT_OK_OR_RETURN(x) do{int r=(x);if(r)return r;}while(0)
#define NV_ASSERT_OR_RETURN(x,r) do{if(!(x))return r;}while(0)
#define NV_CHECK_OK_OR_GOTO(s,l,x,f) do{if((s=(x)))goto f;}while(0)
#define NV_CHECK_OK_OR_RETURN(l,x) NV_ASSERT_OK_OR_RETURN(x)
typedef struct {int swizzId;} Partition;
typedef struct {Partition *unused;} Ref;
#define MIG_INSTANCE_REF Ref
'''+body+r'''
int main(void){
 int bad=0;
 for(int ext=0;ext<2;ext++)for(int injection=0;injection<=3;injection++){
    KGRAPHICS_PRIVATE_DATA priv={.bInitialized=1};
    KernelGraphics kg={.pPrivate=&priv};
    fail=injection;allocs=clients=controls=globals=0;
    int rc=kgraphicsInitializeDeferredStaticData_IMPL(NULL,&kg,ext,1);
    assert(rc==(fail==3?31:fail?81:0));
    assert(globals==!fail);
    int busy=kg.bCollectingDeferredStaticData,owned=clients;
    fail=0;
    int retry=kgraphicsInitializeDeferredStaticData_IMPL(NULL,&kg,ext,1);
    if(busy||owned||retry||!priv.staticInfo.pContextBuffersInfo||globals!=1||clients){
       printf("ext=%d fail=%d busy=%d outstanding=%d retry=%d data=%d\n",ext,injection,busy,owned,retry,!!priv.staticInfo.pContextBuffersInfo);
       bad++;
    }else assert(*priv.staticInfo.pContextBuffersInfo==42);
    free(priv.staticInfo.pContextBuffersInfo);
 }
 printf("GR init: %d/8\n",8-bad);
 return !!bad;
}
'''
with tempfile.TemporaryDirectory() as tmp:
    errors=[]
    for cc in ('gcc','clang'):
        exe=Path(tmp)/cc
        sp.run([cc,'-x','c','-','-O1','-fsanitize=address,undefined','-fno-sanitize-recover=all','-o',exe],input=code,text=True,check=True)
        errors.append(sp.run([exe]).returncode)
    assert not any(errors)
