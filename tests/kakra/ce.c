/* Register a completion event and record teardown order at the RM boundary. */
#include <assert.h>
#include <stdio.h>
#include <string.h>
typedef int NvU32,NvU64,NV_STATUS,NvBool,MemoryManager,CeUtilsCallback;
typedef struct gpu { int (*getProperty)(struct gpu *,int); } OBJGPU;
static int attached(OBJGPU *gpu,int prop) { return 0; }
static OBJGPU gpu={attached};
#define API_GPU_ATTACHED_SANITY_CHECK(g) ((g)!=NULL)
#define NV_ERR_GPU_IS_LOST 99
#define PDB_PROP_GPU_IS_LOST 1
enum { NV_OK, NV_ERR_GENERIC, NV_TRUE=1, NV_FALSE=0 };
typedef struct {
    int hClient,eventId,bCompletionEventRegistered,callback,bUseBar1,bClientUserd;
    void *pControlGPFifo,*pbCpuVA,*pTokenFromNotifier,*pFinishPayloadSemaMemDesc;
} OBJCHANNEL;
typedef struct {
    OBJCHANNEL *pChannel;
    OBJGPU *pGpu;
    CeUtilsCallback *completionCallbacks;
    int lastSubmittedPayload,lastCompletedPayload,bCompletionCallbackEnabled;
} CeUtils;
typedef struct api {
    int (*Free)(struct api *,int,int);
    int (*AllocWithHandle)(struct api *,int,int,int,int,void *,unsigned);
    int (*Control)(struct api *,int,int,int,void *,unsigned);
} RM_API;
typedef struct { int event,action; } NV2080_CTRL_EVENT_SET_NOTIFICATION_PARAMS;
static int fault,live,bad,processed,events,clients,transfers;
static OBJCHANNEL channel;
static int alloc(RM_API *api,int c,int s,int h,int type,void *arg,unsigned n)
{
    assert(h==42);
    live=fault!=1;
    return !live;
}
static int control(RM_API *api,int c,int s,int cmd,void *arg,unsigned n) { return fault==2; }
static int release(RM_API *api,int c,int h)
{
    assert(c==7 && processed==(fault!=5));
    if (h==42) {
        bad += !live || transfers || !channel.pFinishPayloadSemaMemDesc;
        events++;
    } else {
        assert(h==7 && transfers==3);
        clients++;
    }
    live=0;
    return NV_OK;
}
static RM_API api={release,alloc,control};
#define NV01_EVENT_KERNEL_CALLBACK_EX 1
#define NV2080_NOTIFIERS_FIFO_EVENT_MTHD 2
#define NV01_EVENT_NONSTALL_INTR 4
#define NV2080_CTRL_EVENT_SET_NOTIFICATION_ACTION_REPEAT 5
#define NV2080_CTRL_CMD_EVENT_SET_NOTIFICATION 6
#define NV_PTR_TO_NvP64(x) 1
#define portMemSet memset
#define NV_PRINTF(...)
#define GPU_GET_MEMORY_MANAGER(g) NULL
#define rmapiGetInterface(x) (&api)
#define TRANSFER_FLAGS_USE_BAR1 1
#define TRANSFER_FLAGS_NONE 0
#define channelWaitForFinishPayload(...) (fault==5?NV_ERR_GPU_IS_LOST:NV_OK)
#define _ceutilsProcessCompletionCallbacks(c) (++processed)
#define portSyncSpinlockAcquire(...)
#define portSyncSpinlockRelease(...)
#define portSyncSpinlockDestroy(...)
#define listCount(p) (*(p)!=NULL)
#define listHead(p) (*(p))
#define listRemove(p,v) do {assert(*(p)==(v));*(p)=NULL;} while(0)
#define listDestroy(...)
#define portMemFree(...)
#define NV_ASSERT assert
#define NV_ASSERT_OK(x) assert((x)==NV_OK)
#define kbusIsBarAccessBlocked(x) 0
#define memmgrMemDescEndTransfer(...) do { bad+=live && fault!=4; transfers++; } while(0)
static int registration(OBJCHANNEL *pChannel)
{
    typedef struct { int hParentClient,hClass,notifyIndex,data; } NV0005_ALLOC_PARAMETERS;
    NV0005_ALLOC_PARAMETERS nv0005AllocParams;
    NV2080_CTRL_EVENT_SET_NOTIFICATION_PARAMS nv2080EventNotificationParams;
    int rmStatus,subDeviceHandle=9;
    RM_API *pRmApi=&api;
/* DRIVER */
int main(void)
{
    for (fault=0;fault<6;fault++) {
        channel=(OBJCHANNEL){.hClient=7,.eventId=42,.bClientUserd=1,
            .pControlGPFifo=&api,.pbCpuVA=&api,.pTokenFromNotifier=&api,
            .pFinishPayloadSemaMemDesc=&api};
        CeUtilsCallback pending=1;
        CeUtils ce={.pChannel=&channel,.pGpu=&gpu,.bCompletionCallbackEnabled=fault!=4,
                    .completionCallbacks=fault==5?&pending:NULL};
        processed=events=clients=transfers=live=0;
        if (fault!=3 && registration(&channel)) {
            /* Failed constructors unwind via the HAL's client free. */
            assert(fault==1 || fault==2);
            assert(live==(fault==2));
            assert(!channel.bCompletionEventRegistered);
            live=0;
            continue;
        }
        ceutilsDestruct_IMPL(&ce);
        bad += events!=(fault==0 || fault==5) || clients!=1 ||
               channel.pFinishPayloadSemaMemDesc!=NULL || ce.completionCallbacks!=NULL;
    }
    printf("CE teardown failures=%d\n",bad);
    return bad!=0;
}
