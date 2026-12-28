#include <assert.h>
#include <stdint.h>
#include <string.h>
#include <stdlib.h>
typedef uint32_t NvU32;
typedef uintptr_t NvUPtr;
typedef int NvBool, NV_STATUS, PORT_SPINLOCK, GPU_MASK, KernelOob;
typedef struct gpu {NvU32 gpuId,instance,gspRmInitialized,hInternalClient,hInternalSubdevice;
    int (*getProperty)(struct gpu*,int);} OBJGPU;
typedef struct {NvU32 xid,len;char message[81];} NV2080_CTRL_INTERNAL_LOG_OOB_XID_PARAMS;
typedef struct {int apiLock,bLockGpuGroupDevice,bRequiresGpu,bDontFreeParams,bFallbackToDpc;} OsQueueWorkItemFlags;
enum {NV_FALSE=0,NV_TRUE=1,NV_MAX_DEVICES=2,NV0000_CTRL_GPU_INVALID_ID=99,
      NV2080_INTERNAL_OOB_XID_MESSAGE_BUFFER_SIZE=81};
enum {NV_OK,NV_ERR_TIMEOUT,NV_ERR_RESET_REQUIRED,NV_ERR_GPU_IS_LOST,
      NV_ERR_GPU_IN_FULLCHIP_RESET,NV_ERR_GPU_NOT_FULL_POWER,NV_ERR_INVALID_ARGUMENT,NV_ERR_NO_MEMORY};
enum {GSP_ERROR,GSP_RPC_TIMEOUT,UNRECOVERABLE_ECC_ERROR_ESCAPE,MEMORY_SUBSYSTEM_ERROR,
      ROBUST_CHANNEL_GPU_HAS_FALLEN_OFF_THE_BUS,SEC_FAULT_ERROR,GPU_CONTAINMENT_ERROR,GSP_OOM_ERROR};
enum {WORKITEM_FLAGS_API_LOCK_NOT_ACQUIRED,WORKITEM_FLAGS_API_LOCK_READ_ONLY};
enum {PDB_PROP_GPU_IN_PM_CODEPATH=1,PDB_PROP_GPU_IN_PM_RESUME_CODEPATH=2,
      PDB_PROP_GPU_PREPARING_FULLCHIP_RESET=4,PDB_PROP_GPU_IS_LOST=8,PDB_PROP_GPU_IS_CONNECTED=16};
static int properties=16,reset,recovery,unloading,shutdown,lowPower;
static int prop(OBJGPU *g,int flag){return properties&flag;}
static OBJGPU devices[2]={{17,0,1,1,1,prop},{34,1,1,1,1,prop}};
typedef struct {unsigned timeoutCount;} OBJRPC;
typedef struct {OBJRPC *pRpc; unsigned gspRpcTimeoutGpuResetThreshold;
    int bFatalError,bGspRmUnloaded,bGspRmForceUnloaded,bPollingForRpcResponse;} KernelGsp;
static OBJRPC rpc;
static KernelGsp gsp={&rpc,3};
#define GPU_GET_KERNEL_GSP(g) (&gsp)
#define NV01_NULL_OBJECT 0
#define IS_GSP_CLIENT(g) 1
#define API_GPU_IN_RESET_SANITY_CHECK(g) reset
#define API_GPU_IN_RECOVERY_SANITY_CHECK(g) recovery
#define gpuIsStateUnloading(g) unloading
#define osIsGpuShutdown(g) shutdown
#define gpuIsGpuFullPowerForPmResume(g) (!lowPower)
static int failAlloc,raised,isr,group,deviceLock,bc,polling,unavailable,failure,submitError;
static unsigned sent,scheduled,order[32],refill;
static void _gpuDeferOobXidMessage(OBJGPU *,NvU32,const char *,NvU32);
static void *ticket;
#define NV_MIN(a,b) ((a)<(b)?(a):(b))
#define NV_ASSERT_OR_RETURN(expr,e) do{if(!(expr))return (e);}while(0)
#include <stdio.h>
#define LEVEL_WARNING 1
#define LEVEL_ERROR 2
static unsigned overflows,submitFailures,submitDrops;
static void report(int level,const char *text){
    if(level==LEVEL_WARNING){overflows++;return;}
    assert(level==LEVEL_ERROR);
    submitFailures++;
    const char *count=strstr(text,"discarded ");
    unsigned n;
    if(count && sscanf(count,"discarded %u",&n)==1)submitDrops+=n;
}
#define NV_PRINTF(l,...) do{char text[192];snprintf(text,sizeof text,__VA_ARGS__);report(l,text);}while(0)
#define gpuGetInstance(g) ((g)->instance)
#define gpumgrGetGpu(i) (&devices[i])
#define portSyncSpinlockCreate(...) (failAlloc?NULL:calloc(1,sizeof(int)))
#define portSyncSpinlockAcquire(l) do{assert(*(l)==0);*(l)=1;}while(0)
#define portSyncSpinlockRelease(l) do{assert(*(l)==1);*(l)=0;}while(0)
#define portSyncSpinlockDestroy(l) free(l)
#define portMemSet memset
#define portMemCopy(dst,size,src,len) memcpy(dst,src,len)
#define FULL_GPU_SANITY_CHECK(g) (!unavailable)
#define polling gsp.bPollingForRpcResponse
#define gpumgrGetBcEnabledStatus(g) bc
#define gpumgrSetBcEnabledStatus(g,b) (bc=(b))
#define gpuIsStateLoaded(g) 1
#define RMCFG_FEATURE_KERNEL_RM 1
#define RMCFG_MODULE_KERNEL_GSP 1
#define GPU_GET_KERNEL_OOB(g) NULL
#define koobLogMessageCommon(...) ((void)0)
#define osIsISR() isr
#define osIsRaisedIRQL() raised
#define rmGpuGroupLockIsOwner(...) group
#define rmDeviceGpuLockIsOwner(i) deviceLock
static int _gpuSendOobXidRpc(OBJGPU *g,NV2080_CTRL_INTERNAL_LOG_OOB_XID_PARAMS *x){
    assert(!bc && !polling && x->len<=80 && !x->message[x->len] && sent<32);
    order[sent++]=x->xid;
    if(refill){--refill;_gpuDeferOobXidMessage(g,x->xid+1,"next",4);}
    return failure;
}
static void (*duringSubmit)(OBJGPU *);
static int osQueueWorkItem(OBJGPU *g,void(*fn)(NvU32,void*),void *arg,OsQueueWorkItemFlags flags){
    assert(flags.bLockGpuGroupDevice && flags.bRequiresGpu && flags.bDontFreeParams);
    ticket=arg;scheduled++;
    int rc=submitError;
    if(duringSubmit){
        void (*hook)(OBJGPU *)=duringSubmit;
        duringSubmit=NULL;
        hook(g);
    }
    return rc;
}
