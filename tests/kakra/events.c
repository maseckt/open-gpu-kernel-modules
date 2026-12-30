/* Real engine insertion, drain, removal and unregister; single-node engine lists. */
#include <assert.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include <stdatomic.h>
#include <pthread.h>
#include <sched.h>
typedef int NV_STATUS, NvHandle, NvBool, NvP64, Memory, RM_ENGINE_TYPE;
typedef int KernelMIGManager, MIG_INSTANCE_REF;
enum { NV_OK, NV_ERR_INVALID_ARGUMENT, NV_ERR_NO_MEMORY, NV_TRUE=1, NV_FALSE=0,
       NV01_EVENT_NONSTALL_INTR=8 };
typedef struct GpuEngineEventNotificationList GpuEngineEventNotificationList;
typedef struct {
    GpuEngineEventNotificationList *pNonStallIntrEventList;
    int bNonStallIntrEvent, NotifyIndex, bUserOsEventHandle, Data;
} EVENTNOTIFICATION, *PEVENTNOTIFICATION;
typedef struct { EVENTNOTIFICATION *pEventNotify; Memory *pMemory; } ENGINE_EVENT_NOTIFICATION;
typedef struct { ENGINE_EVENT_NOTIFICATION *pValue; int seen; } EngineEventNotificationListIter;
struct GpuEngineEventNotificationList {
    pthread_mutex_t *pSpinlock;
    atomic_uint activeNotifyThreads;
    ENGINE_EVENT_NOTIFICATION *eventNotificationList;
};
typedef struct { GpuEngineEventNotificationList *engineNonstallIntrEventNotifications[2]; } OBJGPU;
typedef struct { OBJGPU *gpu; } Subdevice;
typedef struct { Subdevice *pResource; } RsResourceRef;
static GpuEngineEventNotificationList lists[2];
static OBJGPU gpu={{&lists[0],&lists[1]}};
static Subdevice device={&gpu};
static RsResourceRef ref={&device};
static int failAlloc, failLookup, lookups, bad, derefs, wrongList;
static atomic_int waiting, finished;
#define NV_CHECK_OR_RETURN(level,cond,err) do { if (!(cond)) return err; } while(0)
#define NV_CHECK_OK_OR_GOTO(s,l,x,label) do { s=(x); if (s) goto label; } while(0)
#define NV_ASSERT(x) ((void)0)
#define portMemSet memset
#define portMemAllocNonPaged(n) (failAlloc ? NULL : malloc(n))
#define portMemFree free
#define portSyncSpinlockAcquire pthread_mutex_lock
#define portSyncSpinlockRelease pthread_mutex_unlock
#define osSpinLoop() (atomic_store(&waiting,1),sched_yield())
#define listPrependExisting(head,node) (*(head)=(node))
#define listIterAll(head) ((EngineEventNotificationListIter){*(head),0})
#define listIterNext(it) ((it)->pValue && !(it)->seen++)
#define listRemove(head,node) (*(head)=NULL)
#define serverutilGetResourceRef(c,h,out) (++lookups,*(out)=&ref,failLookup)
#define dynamicCast(p,t) (p)
#define GPU_RES_GET_GPU(d) ((d)->gpu)
#define GPU_RES_SET_THREAD_BC_STATE(d) ((void)0)
#define eventGetEngineTypeFromSubNotifyIndex(i,out) (*(out)=wrongList,0)
#define IS_MIG_IN_USE(g) 0
#define GPU_GET_KERNEL_MIG_MANAGER(g) NULL
#define kmigmgrGetInstanceRefFromDevice(...) 0
#define kmigmgrGetLocalToGlobalEngineType(...) 0
#define osDereferenceObjectCount(...) (++derefs)
static int _removeEventNotification(PEVENTNOTIFICATION *head,int c,int h,int m,int d,
                                    PEVENTNOTIFICATION *target)
{
    if (!*head) return NV_ERR_INVALID_ARGUMENT;
    *target=*head;
    *head=NULL;
    return NV_OK;
}
/* DRIVER */
static EVENTNOTIFICATION *head;
static void *remove_event(void *arg)
{
    int rc=unregisterEventNotificationWithData(&head,1,2,3,0,0);
    bad += rc!=NV_OK;
    atomic_store(&finished,1);
    return NULL;
}
int main(void)
{
    pthread_mutex_t lock=PTHREAD_MUTEX_INITIALIZER;
    lists[0].pSpinlock=lists[1].pSpinlock=&lock;
    for (int i=0;i<4;i++) {
        head=calloc(1,sizeof(*head));
        init_event(head,NV01_EVENT_NONSTALL_INTR);
        head->bUserOsEventHandle=1;
        failAlloc=1;
        assert(_gpuEngineEventNotificationInsert(&lists[0],head,NULL)==NV_ERR_NO_MEMORY);
        assert(!head->pNonStallIntrEventList && !lists[0].eventNotificationList);
        failAlloc=0;
        assert(!_gpuEngineEventNotificationInsert(&lists[0],head,NULL));
        bad += head->pNonStallIntrEventList!=&lists[0];
        failLookup=i==1;
        wrongList=i==2;
        finished=waiting=0;
        if (i==3) {
            lists[0].activeNotifyThreads=1;
            pthread_t t;
            assert(!pthread_create(&t,NULL,remove_event,NULL));
            while (!waiting && !finished) sched_yield();
            bad += finished || !lists[0].eventNotificationList;
            lists[0].activeNotifyThreads=0;
            assert(!pthread_join(t,NULL));
        } else remove_event(NULL);
        bad += head!=NULL || lists[0].eventNotificationList!=NULL;
        free(lists[0].eventNotificationList);
        lists[0].eventNotificationList=NULL;
    }
    head=calloc(1,sizeof(*head));
    head->pNonStallIntrEventList=&lists[1];
    init_event(head,0);
    assert(!head->bNonStallIntrEvent && !head->pNonStallIntrEventList);
    remove_event(NULL);
    assert(derefs==4 && !head);
    assert(unregisterEventNotificationWithData(&head,1,2,3,0,0)==NV_ERR_INVALID_ARGUMENT);
    pthread_mutex_destroy(&lock);
    printf("engine list failures=%d, repeated lookups=%d\n",bad,lookups);
    return bad || lookups;
}
