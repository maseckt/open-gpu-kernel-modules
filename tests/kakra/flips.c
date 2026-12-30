// Exercise the DRM commit and completion paths at deterministic IRQ boundaries.
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

struct list_head { struct list_head *next, *prev; };
#define LIST_HEAD(n) struct list_head n = {&n,&n}
#define list_empty(h) ((h)->next == (h))
static void init(struct list_head *h) { h->next = h->prev = h; }
static void list_add(struct list_head *n, struct list_head *h)
{
    n->next=h->next; n->prev=h; h->next->prev=n; h->next=n;
}
#define list_add_tail(n,h) list_add(n,(h)->prev)
static void list_del(struct list_head *n)
{
    n->prev->next=n->next; n->next->prev=n->prev;
    n->prev=n->next=NULL;
}
#define entry(p,t,m) ((t *)((char *)(p)-__builtin_offsetof(t,m)))
#define list_first_entry_or_null(h,t,m) (list_empty(h)?NULL:entry((h)->next,t,m))
#define list_last_entry(h,t,m) entry((h)->prev,t,m)
#define list_for_each_entry(v,h,m) \
    for (struct list_head *it=(h)->next; it!=(h) && ((v)=entry(it,typeof(*v),m),1); it=it->next)
#define list_for_each_entry_safe(v,tmp,h,m) \
    for (struct list_head *it=(h)->next,*next; it!=(h) && \
        (next=it->next,(v)=entry(it,typeof(*v),m),1); it=next)
#define spin_lock(p) do { assert(!*(p)); *(p)=1; } while (0)
#define spin_unlock(p) do { assert(*(p)); *(p)=0; } while (0)
#define likely(x) (x)
#define WARN_ON(x) (x)
#define NV_DRM_DEV_LOG_ERR(...)
#define ARRAY_SIZE(a) (sizeof(a)/sizeof((a)[0]))
struct drm_pending_vblank_event { int id; };
struct drm_device { int event_lock; };
struct nv_drm_device { void *pDevice; bool supportsSyncpts,subOwnershipGranted; };
struct drm_crtc_state { bool active; struct drm_pending_vblank_event *event; };
struct nv_drm_crtc_state { struct drm_crtc_state base; struct nv_drm_flip *nv_flip; int req_config; };
struct drm_crtc { struct drm_device *dev; struct drm_crtc_state *state; };
struct nv_drm_crtc {
    struct drm_crtc base;
    struct list_head flip_list;
    int head,flip_list_lock,refs,events;
};
struct NvKmsKapiRequestedModeSetConfig { int headRequestedConfig[4],headsMask; };
struct NvKmsKapiModeSetReplyConfig { int unused; };
typedef struct {
    struct NvKmsKapiRequestedModeSetConfig config;
    struct nv_drm_crtc crtc[2];
    struct nv_drm_crtc_state old[2],fresh[2];
} nv_drm_atomic_state_base_t;
static nv_drm_atomic_state_base_t state;
static struct nv_drm_device device;
static struct drm_device dev;
static struct drm_pending_vblank_event events[]={{1},{2},{3}};
static int nv_drm_vblank_module_param,fail_get,irq,applied,sync_error,prior,second_hw;
static int sent[4],count,canceled,committed,timeout,errors;
#define to_nv_device(d) (&device)
#define to_nv_atomic_state(s) (s)
#define to_nv_crtc(c) ((struct nv_drm_crtc *)(c))
#define to_nv_crtc_state(s) ((struct nv_drm_crtc_state *)(s))
#define for_each_oldnew_crtc_in_state(s,c,o,n,i) \
    for(i=0;i<2 && ((c)=&(s)->crtc[i].base,(o)=&(s)->old[i].base,(n)=&(s)->fresh[i].base,1);i++)
#define for_each_new_crtc_in_state(s,c,n,i) \
    for(i=0;i<2 && ((c)=&(s)->crtc[i].base,(n)=&(s)->fresh[i].base,1);i++)
#define for_each_old_crtc_in_state(s,c,o,i) \
    for(i=0;i<2 && ((c)=&(s)->crtc[i].base,(o)=&(s)->old[i].base,1);i++)
#define __will_generate_flip_event(c,o) \
    (to_nv_crtc_state((c)->state)->nv_flip->pending_events=to_nv_crtc(c)->events)
#define drm_crtc_vblank_get(c) (fail_get ? -EINVAL : (to_nv_crtc(c)->refs++,0))
#define drm_crtc_vblank_put(c) (to_nv_crtc(c)->refs--)
#define drm_crtc_vblank_on(c)
#define drm_crtc_vblank_off(c)
#define nv_drm_write_combine_flush()
#define nv_drm_cancel_pending_semaphores(p) canceled++
#define nv_drm_commit_pending_semaphores(p) committed++
#define __nv_drm_get_syncpt_data(...) sync_error
#define drm_atomic_helper_prepare_planes(...) 0
#define drm_atomic_helper_unprepare_planes(...)
#define __nv_drm_convert_in_fences(...) 0
#define drm_atomic_helper_swap_state(...) 0
#define drm_atomic_helper_update_legacy_modeset_state(...)
#define wake_up_all(...)
#define nv_drm_free free
static void __nv_drm_handle_flip_event(struct nv_drm_crtc *);
static bool apply(void *p,struct NvKmsKapiRequestedModeSetConfig *req,
                  struct NvKmsKapiModeSetReplyConfig *reply,bool commit)
{
    assert(req->headsMask==10);
    if(commit && irq) __nv_drm_handle_flip_event(&state.crtc[0]);
    return applied;
}
static struct {
    struct { bool bAllowWriteCombining; } systemInfo;
    typeof(apply) *applyModeSetConfig;
} api={.applyModeSetConfig=apply}, *nvKms=&api;
static void nv_drm_crtc_send_vblank_event(struct drm_crtc *c,struct drm_pending_vblank_event *e)
{
    assert(dev.event_lock && count<4);
    sent[count++]=e->id;
}
static int wait_irq(struct nv_drm_crtc *c)
{
    if (prior && !list_empty(&c->flip_list)) {
        prior=0;
        __nv_drm_handle_flip_event(c);
    }
    if (!list_empty(&c->flip_list)) timeout++;
    return list_empty(&c->flip_list);
}
#define wait_event_timeout(q,cond,t) wait_irq(nv_crtc)
/* DRIVER */

static struct nv_drm_flip *new_flip(void)
{
    struct nv_drm_flip *f=calloc(1,sizeof *f);
    init(&f->deferred_flip_list);
    return f;
}
static void check(int older,int planes,int mode)
{
    state=(nv_drm_atomic_state_base_t){0};
    count=canceled=committed=timeout=0;
    prior=older;
    applied=mode!=0;
    device.supportsSyncpts=sync_error=mode==2;
    for(int i=0;i<2;i++) {
        struct nv_drm_crtc *c=&state.crtc[i];
        c->head=3-2*i;
        c->events=i?second_hw:planes;
        c->base.dev=&dev;
        c->base.state=&state.fresh[i].base;
        c->base.state->event=&events[i+1];
        state.fresh[i].nv_flip=new_flip();
        init(&c->flip_list);
    }
    struct nv_drm_crtc *c=state.crtc;
    if(older) {
        // Submit the previous flip through the same reference acquisition path.
        int saved_irq=irq;
        irq=0; applied=1; c->events=1;
        state.fresh[0].base.event=&events[0];
        state.fresh[1].base.event=NULL;
        assert(!nv_drm_atomic_commit(&dev,&state,true));
        assert(!count && !list_empty(&c->flip_list));
        irq=saved_irq; applied=0; c->events=planes; committed=0;
        for(int i=0;i<2;i++) {
            state.fresh[i].nv_flip=new_flip();
            state.fresh[i].base.event=&events[i+1];
        }
        if(irq) prior=0;
    }
    assert(nv_drm_atomic_apply_modeset_config(&dev,&state,false,NULL)==(applied?0:-EINVAL));
    assert(!count && !canceled && !committed && state.fresh[0].base.event);
    assert(!nv_drm_atomic_commit(&dev,&state,!older));
    int bad=timeout || canceled!=!applied || committed!=applied;
    int remains=applied && planes>irq;
    bad |= list_empty(&c->flip_list)==remains;
    bad |= list_empty(&state.crtc[1].flip_list)==(second_hw && applied);
    bad |= c->refs!=(remains && nv_drm_vblank_module_param && !fail_get);
    if(!list_empty(&state.crtc[1].flip_list)) __nv_drm_handle_flip_event(&state.crtc[1]);
    while(!list_empty(&c->flip_list)) __nv_drm_handle_flip_event(c);
    bad |= count!=2+older || c->refs || state.crtc[1].refs;
    if(older) bad |= sent[0]!=1 || sent[1]!=2 || sent[2]!=3;
    else bad |= sent[remains]!=2 || sent[!remains]!=3;
    for(int i=0;i<2;i++) {
        bad |= state.fresh[i].nv_flip!=NULL;
        free(state.fresh[i].nv_flip);
    }
    errors+=!!bad;
}
int main(void)
{
    int cases=0;
    for(nv_drm_vblank_module_param=0;nv_drm_vblank_module_param<=1;nv_drm_vblank_module_param++)
    for(fail_get=0;fail_get<=nv_drm_vblank_module_param;fail_get++)
    for(second_hw=0;second_hw<2;second_hw++)
    for(irq=0;irq<2;irq++)
    for(int planes=1;planes<=2;planes++) {
        for(int mode=0;mode<3;mode++) {check(0,planes,mode); cases++;}
        if(!second_hw) {check(1,planes,0); cases++;}
    }
    printf("flip failures=%d/%d\n",errors,cases);
    return errors!=0;
}
