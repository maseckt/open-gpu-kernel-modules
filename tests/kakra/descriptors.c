/* Exercise memdescDestroy with parent, child, callback and standby lifetimes. */
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>

typedef struct Descriptor MEMORY_DESCRIPTOR;
typedef struct Callback {
    struct Callback *pNext;
    void (*destroyCallback)(void *, void *, MEMORY_DESCRIPTOR *);
    void *pObject;
} MEM_DESC_DESTROY_CALLBACK;
struct Descriptor {
    unsigned RefCount, childDescriptorCnt, _flags, id;
    MEMORY_DESCRIPTOR *_pParentDescriptor, *standby;
    MEM_DESC_DESTROY_CALLBACK cb;
    void *pGpu, *_pMemData, *pFabricIommuMappingLock;
    void *pPteSpaMappings, *pSubMemDescList, *pPteEgmMappings;
    void (*_pMemDataReleaseCallback)(MEMORY_DESCRIPTOR *);
    int _addressSpace;
    void *pHeap;
};
enum { NV_FALSE = 0, ADDR_FBMEM = 1, MEMDESC_FLAGS_PRE_ALLOCATED = 2 };
static unsigned depth, peak, notified, retired, standby_frees, order[16384];
#define memdescRemoveRef(d) do { assert((d)->RefCount); (d)->RefCount--; } while (0)
#define memdescGetDestroyCallbackList(d) (&(d)->cb)
#define _memdescFreeInternal(d) (++retired)
#define NV_ASSERT assert
#define memdescGetStandbyBuffer(d) ((d)->standby)
#define memdescSetStandbyBuffer(d,v) ((d)->standby = (v))
#define memdescFree(d) (++standby_frees)
#define _memdescFreeIommuMappings(d) ((void)0)
#define listDestroy(...)
#define portSyncMutexDestroy(...)
#define portMemFree free
#define memdescHasSubDeviceMemDescs(d) NV_FALSE
static void memdescDestroy(MEMORY_DESCRIPTOR *);
/* DRIVER */

static void memdescDestroy(MEMORY_DESCRIPTOR *d)
{
    if (++depth > peak) peak = depth;
    destroy_body(d);
    depth--;
}

static void notify(void *gpu, void *object, MEMORY_DESCRIPTOR *d)
{
    assert(!d->RefCount && !d->childDescriptorCnt);
    assert(notified < sizeof(order)/sizeof(*order));
    order[notified++] = d->id;
}

static MEMORY_DESCRIPTOR *node(unsigned id, MEMORY_DESCRIPTOR *parent)
{
    MEMORY_DESCRIPTOR *d = calloc(1, sizeof(*d));
    assert(d);
    d->id = id;
    d->RefCount = 1;
    d->cb.destroyCallback = notify;
    d->_pParentDescriptor = parent;
    if (parent) {
        parent->RefCount++;
        parent->childDescriptorCnt++;
    }
    return d;
}

static unsigned chain(unsigned length)
{
    MEMORY_DESCRIPTOR *d = NULL;
    for (unsigned i = 0; i < length; i++) {
        MEMORY_DESCRIPTOR *child = node(i, d);
        memdescDestroy(d); /* Drop the old mapping's own reference. */
        d = child;
    }
    assert(!notified && !retired);
    peak = 0;
    memdescDestroy(d);
    assert(notified == length && retired == length);
    for (unsigned i = 0; i < length; i++) assert(order[i] == length - i - 1);
    printf("%u descriptors, max destroy depth %u\n", length, peak);
    notified = retired = 0;
    return peak;
}

int main(void)
{
    /* Stop before the long case on a recursive baseline. */
    if (chain(256) != 1 || chain(16384) != 1) return 1;
    MEMORY_DESCRIPTOR *root = node(1, NULL);
    MEMORY_DESCRIPTOR *a = node(2, root), *b = node(3, root);
    memdescDestroy(root);
    memdescDestroy(a);
    assert(notified == 1 && order[0] == 2);
    assert(root->RefCount == 1 && root->childDescriptorCnt == 1);
    memdescDestroy(b);
    assert(notified == 3 && order[1] == 3 && order[2] == 1);

    MEMORY_DESCRIPTOR pre = {.RefCount = 1, .id = 4, .cb.destroyCallback = notify,
                             ._flags = MEMDESC_FLAGS_PRE_ALLOCATED};
    pre.standby = node(5, NULL);
    memdescDestroy(&pre);
    assert(!pre.RefCount && !pre.standby && standby_frees == 1);
    assert(notified == 5 && retired == 5 && order[3] == 4 && order[4] == 5);

    /* A preallocated child holds a reference but isn't counted as a child. */
    root = node(6, NULL);
    pre = (MEMORY_DESCRIPTOR){.RefCount = 1, .id = 7, .cb.destroyCallback = notify,
                              ._flags = MEMDESC_FLAGS_PRE_ALLOCATED,
                              ._pParentDescriptor = root};
    root->RefCount++;
    memdescDestroy(&pre);
    assert(!pre._pParentDescriptor && !pre.RefCount);
    assert(root->RefCount == 1 && !root->childDescriptorCnt);
    memdescDestroy(root);
    assert(notified == 7 && retired == 7 && order[5] == 7 && order[6] == 6);
    return 0;
}
