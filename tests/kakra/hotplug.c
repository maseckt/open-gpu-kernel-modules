// Deterministic workqueue interleavings. Display handlers stand in for
// modeset lock acquisition; flip completions must bypass them.
#include <assert.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef unsigned NvU32, NvKmsKapiDisplay;
typedef unsigned char NvU8;
typedef int NvBool,spinlock_t;
typedef void nvkms_per_open_handle_t;
enum NvKmsClientType { NVKMS_CLIENT_USER_SPACE, NVKMS_CLIENT_KERNEL_SPACE };
enum { FALSE, TRUE, NvKmsPerOpenTypeUndefined=0, NvKmsPerOpenTypeIoctl=1,
       NV_DPY_ID_MAX_DPYS_IN_LIST=32, NVKMS_HDCP_TOPOLOGY_SIZE=1296 };
enum NvKmsEventType { NVKMS_EVENT_TYPE_DPY_CHANGED, NVKMS_EVENT_TYPE_DYNAMIC_DPY_CONNECTED,
    NVKMS_EVENT_TYPE_FLIP_OCCURRED, NVKMS_EVENT_TYPE_DPY_CONTENT_PROTECTION_CHANGED,
    NVKMS_EVENT_TYPE_DPY_CP_TOPOLOGY_CHANGED };
enum NvKmsContentProtection { OFF, ON };
struct NvKmsEventDpyCpTopologyChanged { int deviceHandle,dpyId; const void *topology; };
struct NvKmsPerOpenEventListEntry {
    struct { int eventType; struct { struct NvKmsEventDpyCpTopologyChanged dpyCpTopologyChanged; } u; } event;
};
struct NvKmsPerOpen {
    int type,clientType,pid;
    void *pOpenKernel;
    struct {struct NvKmsPerOpenEventListEntry *eventList;} ioctl;
};
struct NvKmsGetNextEventParams { struct { int valid; typeof(((struct NvKmsPerOpenEventListEntry *)0)->event) event; } reply; };
struct Device { NvU8 eventTopology[NVKMS_HDCP_TOPOLOGY_SIZE]; };
static struct Connector { NvU8 cpTopology[NVKMS_HDCP_TOPOLOGY_SIZE]; } connector;
typedef struct Dpy { struct Connector *pConnectorEvo; } *NVDpyEvoPtr;
static struct Dpy display_info={&connector};
static int missing;
#define GetPerOpenDpy(o,h,id) (missing ? NULL : &display_info)
#define nvAssert assert
#define nvListIsEmpty(h) (!*(h))
#define nvListFirstEntry(h,t,m) (*(h))
#define nvListDel(p) (pOpen->ioctl.eventList=NULL)
#define nvListAppend(...)
#define nvCalloc calloc
#define nvKmsClose free
#define nvFree(p) free(p)
#define nvkms_event_queue_changed(...)
#define nvkms_memcpy memcpy
struct NvKmsKapiEvent {
    enum NvKmsEventType type;
    void *privateData;
    union {
        struct { unsigned display; } displayChanged,dynamicDisplayConnected;
        struct { unsigned display; enum NvKmsContentProtection cp; } displayCpChanged;
        struct { unsigned display; const void *topology; } displayCpTopologyChanged;
        struct { unsigned head,layer; } flipOccurred;
    } u;
};
struct work_struct { void (*fn)(struct work_struct *); int queued; };
struct nv_drm_device {
    int lock,enable_event_handling,hotplug_event_work,content_protection_event_work;
    struct work_struct display_event_work;
    struct nv_drm_display_events *display_events;
};
static struct nv_drm_device dev;
static int active,blocked,flips,dynamic,changes,cp,topologies,injected,paused,errors;
static pthread_t publisher;
static pthread_barrier_t entered,resume_work;
static unsigned seen;
static NvU8 copy[NVKMS_HDCP_TOPOLOGY_SIZE];
#define container_of(p,t,m) ((t *)((char *)(p)-offsetof(t,m)))
#define atomic_read(p) (*(p))
#define atomic_set(p,v) (*(p)=(v))
#define spin_lock_init(p) (*(p)=0)
#define spin_lock(p) do { assert(!*(p)); *(p)=1; } while(0)
#define spin_unlock(p) do { assert(*(p)); *(p)=0; } while(0)
#define mutex_lock spin_lock
#define mutex_unlock spin_unlock
#define INIT_WORK(w,f) ((w)->fn=(f))
#define INIT_DELAYED_WORK(w,f) (*(w)=0)
#define schedule_work(w) ((w)->queued=1)
#define cancel_delayed_work_sync(w) (*(w)=0)
#define WARN_ON(x) (x)
#define BIT(i) (1UL<<(i))
#define __ffs(v) __builtin_ctzl(v)
static void cancel_work_sync(struct work_struct *work)
{
    work->queued=0;
    if(paused) {
        pthread_barrier_wait(&resume_work);
        assert(!pthread_join(publisher,NULL));
        paused=0;
    }
}
static void send(enum NvKmsEventType type,unsigned display,const void *data);
static void nv_drm_handle_flip_occurred(struct nv_drm_device *d,unsigned head,unsigned layer)
{ assert(active); flips++; }
static void nv_drm_handle_dynamic_display_connected(struct nv_drm_device *d,unsigned id)
{
    blocked+=active; dynamic++;
    if(paused) {
        pthread_barrier_wait(&entered);
        pthread_barrier_wait(&resume_work);
    }
    d->hotplug_event_work=1;
}
static void nv_drm_handle_display_change(struct nv_drm_device *d,unsigned id)
{
    blocked+=active; changes++; seen|=id; d->hotplug_event_work=1;
    if(injected==1 && !active) { injected++; send(NVKMS_EVENT_TYPE_DPY_CHANGED,id,NULL); }
}
static void nv_drm_handle_display_cp_change(struct nv_drm_device *d,unsigned id,int value)
{ assert(dynamic); blocked+=active; cp=value; d->content_protection_event_work=1; }
static void nv_drm_handle_display_cp_topology_change(struct nv_drm_device *d,unsigned id,const void *data)
{ blocked+=active; topologies++; memcpy(copy,data,sizeof(copy)); }
/* DRIVER */

static void send(enum NvKmsEventType type,unsigned display,const void *data)
{
    struct NvKmsKapiEvent event={.privateData=&dev,.type=type};
    event.u.displayChanged.display=display;
    if(type==NVKMS_EVENT_TYPE_DPY_CP_TOPOLOGY_CHANGED) event.u.displayCpTopologyChanged.topology=data;
    if(type==NVKMS_EVENT_TYPE_DPY_CONTENT_PROTECTION_CHANGED) event.u.displayCpChanged.cp=data?ON:OFF;
    active=1; nv_drm_event_callback(&event); active=0;
}
static void drain(void)
{
    int count=0;
    while(dev.display_event_work.queued) {
        assert(++count<5);
        dev.display_event_work.queued=0;
        dev.display_event_work.fn(&dev.display_event_work);
    }
}
static void *run_publisher(void *arg)
{
    struct work_struct *work=arg;
    assert(work->queued);
    work->queued=0;
    work->fn(work);
    return NULL;
}
int main(void)
{
    struct Device device={0};
    struct NvKmsPerOpen *open=nvKmsOpen(0,NVKMS_CLIENT_KERNEL_SPACE,NULL);
    struct NvKmsPerOpen *user=nvKmsOpen(1,NVKMS_CLIENT_USER_SPACE,NULL);
    open->type=user->type=NvKmsPerOpenTypeIoctl;
    struct NvKmsGetNextEventParams params={0};
    struct NvKmsPerOpenEventListEntry *entry=calloc(1,sizeof(*entry));
    entry->event.eventType=NVKMS_EVENT_TYPE_DPY_CP_TOPOLOGY_CHANGED;
    entry->event.u.dpyCpTopologyChanged.topology=connector.cpTopology;
    open->ioctl.eventList=entry;
    memset(connector.cpTopology,42,sizeof(copy));
    prepare(&params,&device);
    assert(GetNextEvent(open,&params) && params.reply.valid);
    free(open);
    const NvU8 *payload=params.reply.event.u.dpyCpTopologyChanged.topology;
    memset(connector.cpTopology,7,sizeof(copy));
    errors+=!payload || payload[0]!=42;
    dev.display_events=calloc(1,sizeof(*dev.display_events));
    start(&dev);
    send(NVKMS_EVENT_TYPE_DYNAMIC_DPY_CONNECTED,1,NULL);
    send(NVKMS_EVENT_TYPE_DPY_CONTENT_PROTECTION_CHANGED,1,NULL);
    send(NVKMS_EVENT_TYPE_DPY_CONTENT_PROTECTION_CHANGED,1,&dev);
    send(NVKMS_EVENT_TYPE_DPY_CP_TOPOLOGY_CHANGED,1,payload);
    memset(device.eventTopology,5,sizeof(copy));
    for(unsigned i=0;i<32;i++) send(NVKMS_EVENT_TYPE_DPY_CHANGED,1u<<i,NULL);
    send(NVKMS_EVENT_TYPE_FLIP_OCCURRED,0,NULL);
    errors+=blocked!=0 || flips!=1;
    injected=1;
    drain();
    errors+=changes!=33 || seen!=UINT32_MAX || dynamic!=1 || cp!=ON || topologies!=1;
    for(unsigned i=0;i<sizeof(copy);i++) if(copy[i]!=42) {errors++;break;}
    open=nvKmsOpen(0,NVKMS_CLIENT_KERNEL_SPACE,NULL);
    open->type=NvKmsPerOpenTypeIoctl;
    for(int i=0;i<4;i++) {
        entry=calloc(1,sizeof(*entry));
        entry->event.eventType=NVKMS_EVENT_TYPE_DPY_CP_TOPOLOGY_CHANGED;
        struct NvKmsPerOpen *client=i==0?user:open;
        if(i!=3) prepare(&params,&device);
        client->ioctl.eventList=entry;
        missing=i==1;
        display_info.pConnectorEvo=i==2?NULL:&connector;
        assert(GetNextEvent(client,&params) && params.reply.valid);
        assert(!params.reply.event.u.dpyCpTopologyChanged.topology);
        assert(device.eventTopology[0]==5);
        send(NVKMS_EVENT_TYPE_DPY_CP_TOPOLOGY_CHANGED,1,NULL);
        assert(!dev.display_event_work.queued);
    }
    dev.hotplug_event_work=dev.content_protection_event_work=0;
    send(NVKMS_EVENT_TYPE_DYNAMIC_DPY_CONNECTED,1,NULL);
    send(NVKMS_EVENT_TYPE_DPY_CONTENT_PROTECTION_CHANGED,1,NULL);
    assert(!pthread_barrier_init(&entered,NULL,2));
    assert(!pthread_barrier_init(&resume_work,NULL,2));
    paused=1;
    assert(!pthread_create(&publisher,NULL,run_publisher,&dev.display_event_work));
    pthread_barrier_wait(&entered);
    mutex_lock(&dev.lock);
    stop(&dev);
    mutex_unlock(&dev.lock);
    assert(!pthread_barrier_destroy(&entered));
    assert(!pthread_barrier_destroy(&resume_work));
    assert(dynamic==2 && cp==OFF);
    send(NVKMS_EVENT_TYPE_DPY_CHANGED,2,NULL);
    send(NVKMS_EVENT_TYPE_FLIP_OCCURRED,0,NULL);
    errors+=paused || dev.display_event_work.queued || dev.hotplug_event_work ||
            dev.content_protection_event_work || flips!=1;
    free(dev.display_events);
    free(user);
    free(open);
    printf("display event failures=%d/5\n",errors);
    return !!errors;
}
