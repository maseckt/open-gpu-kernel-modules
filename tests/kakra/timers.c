#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
typedef unsigned NvU32;
typedef int NvBool, NVEvoUpdateState[1];
enum { FALSE, TRUE, NV_TRUE=1, NVKMS_MAX_HEADS_PER_DISP=2 };
typedef struct nvkms_timer_t {
    void (*proc)(void *, NvU32);
    void *dataPtr;
    NvU32 dataU32;
    int isRefPtr,cancel,complete,kernel_timer_created;
} nvkms_timer_handle_t;
typedef struct Disp *NVDispEvoPtr;
typedef struct {
    nvkms_timer_handle_t *gpuCpuTimeDiffRefreshTimer, *postFlipIMPTimer;
    NvU32 numHeads;
    NVDispEvoPtr disp;
} *NVDevEvoPtr;
struct Disp {
    NVDevEvoPtr pDevEvo;
    int rgInterruptCallbackList[2];
    struct { nvkms_timer_handle_t *unstallTimer; } vrr;
};
static int live,fail,calls,locked;
static nvkms_timer_handle_t *schedule(void (*proc)(void *,NvU32),void *data)
{
    if(fail) return NULL;
    nvkms_timer_handle_t *t=calloc(1,sizeof *t);
    t->proc=proc; t->dataPtr=data; live++;
    return t;
}
#define nvkms_alloc_timer(f,d,n,t) schedule(f,d)
#define nvkms_free(p,s) do { live--; free(p); } while(0)
#define spin_lock_irqsave(...)
#define spin_unlock_irqrestore(...)
#define list_del(...)
#define nv_timer_delete_sync(...)
#define nvkms_read_lock_pm_lock()
#define nvkms_read_unlock_pm_lock()
#define down(p) do { assert(!locked); locked=1; } while(0)
#define up(p) do { assert(locked); locked=0; } while(0)
#define nvkms_dec_ref(p) (p)
#define kfree(p) abort()
#define FOR_ALL_EVO_DISPLAYS(d,i,v) for(i=0,d=(v)->disp;i<1;i++)
#define nvListIsEmpty(p) (!*(p))
#define VrrUnstallNow(d) calls++
#define nvUpdateGpuCpuTimeDiff(d) calls++
#define TryLoweringUsageBoundsOneHead(...) TRUE
#define TryEnablingMidFrameAndDWCFWatermarkOneHead(...) FALSE
#define nvDoIMPUpdateEvo(...) calls++
/* DRIVER */

int main(void)
{
    int errors=0;
    typeof(*(NVDevEvoPtr)0) dev={.numHeads=1};
    struct Disp disp={.pDevEvo=&dev};
    dev.disp=&disp;
    for(int kind=0;kind<3;kind++)
    for(int cancel=0;cancel<2;cancel++)
    for(int active=0;active<2;active++)
    for(int oom=0;oom<2;oom++) {
        nvkms_timer_handle_t **slot=kind==0?&disp.vrr.unstallTimer:
            kind==1?&dev.postFlipIMPTimer:&dev.gpuCpuTimeDiffRefreshTimer;
        disp.rgInterruptCallbackList[1]=active;
        calls=fail=0;
        nvkms_timer_handle_t *t=*slot=schedule(kind==0?VrrUnstallTimer:
            kind==1?TryToDoPostFlipIMP:GpuCpuTimeDiffRefreshTimerFired,
            kind==0?(void *)&disp:(void *)&dev);
        if(cancel) { nvkms_free_timer(t); *slot=NULL; }
        fail=oom;
        nvkms_kthread_q_callback(t);
        int rearmed=kind==2 && !cancel && active && !oom;
        errors+=live!=rearmed || !!*slot!=rearmed || calls!=!cancel || locked;
        if(*slot) {
            nvkms_free_timer(*slot);
            nvkms_kthread_q_callback(*slot);
            *slot=NULL;
        }
        if(live) nvkms_free_timer(t); // reclaim an orphan on unpatched sources
        assert(!live);
    }
    printf("timer failures=%d/24\n",errors);
    return !!errors;
}
