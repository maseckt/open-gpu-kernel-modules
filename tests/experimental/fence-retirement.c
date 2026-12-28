/* Host lifecycle model. The retirement queue represents a delayed core free,
 * not a real RCU implementation. No kernel module operations are performed. */
#include <assert.h>
#include <errno.h>
#include <stdint.h>
#include <stddef.h>
#include <stdlib.h>

typedef uint32_t NvU32;
typedef uint64_t NvU64;
struct list_head {struct list_head *prev,*next;};
#define INIT_LIST_HEAD(h) ((h)->prev=(h)->next=(h))
#define list_empty(h) ((h)->next==(h))
#define list_entry(p,t,m) ((t *)((char *)(p)-offsetof(t,m)))
#define list_first_entry(h,t,m) list_entry((h)->next,t,m)
#define list_for_each(p,h) for((p)=(h)->next;(p)!=(h);(p)=(p)->next)
#define typeof __typeof__
static void list_add_tail(struct list_head *n,struct list_head *h){
    n->prev=h->prev;n->next=h;h->prev->next=n;h->prev=n;
}
static void list_del(struct list_head *n){
    n->prev->next=n->next;n->next->prev=n->prev;n->prev=n->next=NULL;
}
struct dma_fence {int refs,signaled,error,pinned;NvU64 seqno;};
struct nv_drm_prime_fence {struct dma_fence base;struct list_head list_entry;int lock;};
struct nv_drm_device {int pDevice;};
struct nv_drm_fence_context {struct nv_drm_device *nv_dev;int context,fenceSemIndex;};
struct nv_drm_prime_fence_context {
    struct nv_drm_fence_context base;
    NvU32 *pLinearAddress;
    int lock,cb,pSemSurface;
    struct list_head pending;
    unsigned last_seqno;
};
struct nv_drm_semsurf_fence {
    struct dma_fence base;int lock;struct list_head pending_node;
    NvU64 wait_value,timeout;
};
struct nv_drm_semsurf_fence_ctx {
    struct nv_drm_fence_context base;int lock;
    struct list_head pending_fences,pending_waits;
};
static int pins,retired,phase;
static struct dma_fence *queue[8];
static void dma_fence_free(struct dma_fence *f){
    assert(!f->refs && f->signaled && retired<8);
    if(f->pinned)assert(pins>0);
    queue[retired++]=f;
}
static void reclaim(void){
    while(retired)free(queue[--retired]);
}
static void nv_drm_pinned_fence_release(struct dma_fence *);
static void dma_fence_put(struct dma_fence *f){
    assert(f->refs>0);
    if(--f->refs)return;
    if(f->pinned)nv_drm_pinned_fence_release(f);
    else dma_fence_free(f);
}
static void dma_fence_signal(struct dma_fence *f){
    assert(!f->signaled && f->refs>0);
    f->signaled=1;
}
static void event_free(int d,int cb){assert(phase==0);phase=1;}
static void unmap(int d,int s,int t,void *p){assert(phase==1);phase=2;}
static void memory_free(int d,int s){assert(phase==2);phase=3;}
static struct {
    void (*freeChannelEvent)(int,int);
    void (*unmapMemory)(int,int,int,void *);
    void (*freeMemory)(int,int);
} kms={event_free,unmap,memory_free},*nvKms=&kms;
#define NVKMS_KAPI_MAPPING_TYPE_KERNEL 0
#define to_nv_prime_fence_context(p) ((struct nv_drm_prime_fence_context *)(p))
#define NV_DRM_SEMAPHORE_SURFACE_FENCE_MAX_TIMEOUT_MS 5000
#define nv_drm_timeout_from_ms(t) (t)
#define __nv_drm_semsurf_ctx_reg_callbacks(c) assert(!(c)->lock)
#define nv_drm_yield() abort()
#define nv_drm_calloc calloc
#define nv_drm_free free
#define ERR_PTR(r) ((struct dma_fence *)(intptr_t)(r))
#define BUILD_BUG_ON(x) _Static_assert(!(x),"layout")
#define WARN_ON(x) assert(!(x))
#define try_module_get(m) (++pins)
#define module_put(m) do{assert(pins>0);pins--;}while(0)
#define spin_lock_init(p) (*(p)=0)
#define spin_lock(p) do{assert(!*(p));*(p)=1;}while(0)
#define spin_unlock(p) do{assert(*(p));*(p)=0;}while(0)
#define spin_is_locked(p) (*(p))
#define spin_lock_irqsave(p,f) spin_lock(p)
#define spin_unlock_irqrestore(p,f) spin_unlock(p)
#define dma_fence_get(f) (++(f)->refs)
#define dma_fence_set_error(f,e) ((f)->error=(e))
static const int nv_drm_gem_prime_fence_ops=1;
#ifdef NV_DRM_FENCE_DETACHES_ON_SIGNAL
static const int nv_drm_semsurf_fence_ops=0;
#else
static const int nv_drm_semsurf_fence_ops=1;
#endif
#define dma_fence_init(f,o,l,c,s) do{(f)->refs=1;(f)->pinned=*(o);(f)->seqno=(s);}while(0)

/* DRIVER_FUNCTIONS */

static void prime(int keep,int wrap){
    struct nv_drm_device dev={0};
    struct nv_drm_prime_fence_context *c=calloc(1,sizeof(*c));
    NvU32 values[5]={0,0,0,0,9};
    c->base.nv_dev=&dev;c->base.fenceSemIndex=1;c->pLinearAddress=values;
    INIT_LIST_HEAD(&c->pending);
    phase=0;
    struct dma_fence *a=__nv_drm_prime_fence_context_create_fence(c,10);
    struct dma_fence *b=__nv_drm_prime_fence_context_create_fence(c,11);
    assert(a->refs==2 && b->refs==2 && pins==2);
    nv_drm_gem_prime_fence_event(c,0);
    assert(!a->signaled && !b->signaled);
    values[4]=10;
    nv_drm_gem_prime_fence_event(c,0);
    assert(a->signaled && !b->signaled && a->refs==1 && pins==2);
    dma_fence_put(a);
    assert(pins==1 && retired==1);
    if(keep)dma_fence_get(b);
    dma_fence_put(b);
    if(wrap){
        struct dma_fence *next=__nv_drm_prime_fence_context_create_fence(c,1);
        assert(!next->signaled && pins==1+keep && retired==2-keep);
        dma_fence_put(next);
    }
    __nv_drm_prime_fence_context_destroy(&c->base);
    assert(phase==3 && pins==keep && retired==2+wrap-keep);
    reclaim();
    if(keep){
        assert(b->signaled && b->refs==1);
        dma_fence_put(b);
        assert(!pins && retired==1);
        reclaim();
    }
}
static void sem(int keep){
    struct nv_drm_semsurf_fence_ctx c={0};
    INIT_LIST_HEAD(&c.pending_fences);INIT_LIST_HEAD(&c.pending_waits);
    struct dma_fence *a=__nv_drm_semsurf_fence_ctx_create_fence(NULL,&c,20,0);
    struct dma_fence *b=__nv_drm_semsurf_fence_ctx_create_fence(NULL,&c,10,1);
    assert(a->refs==2 && b->refs==2 && pins==2*nv_drm_semsurf_fence_ops);
    assert(list_first_entry(&c.pending_fences,struct nv_drm_semsurf_fence,pending_node)->base.seqno==10);
    dma_fence_put(a);
    if(!keep)dma_fence_put(b);
    __nv_drm_semsurf_force_complete_pending(&c);
    assert(list_empty(&c.pending_fences) && retired==2-keep);
    assert(pins==keep*nv_drm_semsurf_fence_ops);
    reclaim();
    if(keep){
        assert(b->signaled && b->error==-ETIMEDOUT && b->refs==1);
        dma_fence_put(b);
        assert(!pins && retired==1);
        reclaim();
    }
}
int main(void){
    for(int keep=0;keep<2;keep++){
        for(int wrap=0;wrap<2;wrap++)prime(keep,wrap);
        sem(keep);
    }
    assert(!pins && !retired);
}
