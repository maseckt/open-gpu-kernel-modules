/* The driver owns the entire reuse algorithm. Replace its container and allocator APIs. */
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef uint64_t NvU64;
typedef int NV_STATUS, NvBool, PORT_MEM_ALLOCATOR;
enum { NV_OK, NV_ERR_IN_USE, NV_ERR_NOT_SUPPORTED, NV_ERR_NO_MEMORY, NV_ERR_OTHER };
enum { NV_FALSE = 0, REUSE_MAPPING_DB_MAP_FLAGS_SINGLE_RANGE = 1,
       REUSE_MAPPING_DB_MAP_FLAGS_NO_REUSE = 2 };
typedef struct { NvU64 start, size; } MemoryRange;
typedef struct { MemoryRange *pRanges; NvU64 numRanges; } MemoryArea;
#define mrangeMake(a,b) ((MemoryRange){(a),(b)})
#define mrangeLimit(r) ((r).start + (r).size)
#define mrangeContains(a,b) ((a).start <= (b).start && mrangeLimit(a) >= mrangeLimit(b))
#define mrangeIntersects(a,b) ((a).start < mrangeLimit(b) && (b).start < mrangeLimit(a))
#define NV_ASSERT_OR_RETURN(ok,e) do { if (!(ok)) return (e); } while (0)
#define NV_ASSERT_TRUE_OR_GOTO(s,ok,e,label) do { if (!(ok)) { s=e; goto label; } } while (0)
#define NV_ASSERT_OK_OR_GOTO(s,call,label) do { s=(call); if (s) goto label; } while (0)
#define portMemSet memset
#define PORT_FREE(a,p) free(p)
#define PORT_ALLOC(a,n) (fail_at && ++attempt == fail_at ? NULL : calloc(1,n))
static unsigned fail_at, attempt;

typedef struct Entry {
    NvU64 size, refCount;
    union {
        struct { void *pAllocCtx; } trackingInfo;
        struct { struct Entry *pNextEntry; NvU64 virtualOffset, physicalOffset; } newMappingNode;
    };
} ReuseMappingDbEntry;
typedef struct {
    int count, owns;
    NvU64 keys[8];
    void *values[8];
} Map, ReuseMappingDbPhysicalMap;

static void insert(Map *m, NvU64 key, void *p)
{
    assert(m->count < 8);
    int i = m->count++;
    while (i && m->keys[i-1] > key) {
        m->keys[i] = m->keys[i-1];
        m->values[i] = m->values[i-1];
        i--;
    }
    assert(!i || m->keys[i-1] != key);
    m->keys[i] = key;
    m->values[i] = p;
}
static int fail_context;
static void *mapInsertNew(Map *m, NvU64 key)
{
    if (fail_context) return NULL;
    Map *child = calloc(1, sizeof(*child));
    insert(m, key, child);
    return child;
}
static int slot(Map *m, void *p)
{
    for (int i = 0; i < m->count; i++)
        if (m->values[i] == p) return i;
    abort();
}
static void mapRemove(Map *m, void *p)
{
    int i = slot(m, p);
    if (m->owns) free(p);
    for (--m->count; i < m->count; i++) {
        m->keys[i] = m->keys[i+1];
        m->values[i] = m->values[i+1];
    }
}
static void mapDestroy(Map *m)
{
    while (m->count) mapRemove(m, m->values[0]);
}
static void *lookup(Map *m, NvU64 key, int dir)
{
    void *lower = NULL;
    for (int i = 0; i < m->count; i++) {
        if (m->keys[i] == key || (dir > 0 && m->keys[i] > key))
            return m->values[i];
        if (m->keys[i] < key && dir < 0) lower = m->values[i];
    }
    return lower;
}
#define mapInit(m,a) (*(m) = (Map){.owns=1})
#define mapInitIntrusive(m) (*(m) = (Map){0})
#define mapCount(m) ((m)->count)
#define mapInsertExisting insert
#define mapFind(m,k) lookup(m,k,0)
#define mapFindGEQ(m,k) lookup(m,k,1)
#define mapFindLEQ(m,k) lookup(m,k,-1)
#define mapKey(m,p) ((m)->keys[slot(m,p)])
#define mapNext(m,p) (slot(m,p)+1 < (m)->count ? (m)->values[slot(m,p)+1] : NULL)
typedef int (*Add)(void *, NvU64, NvU64, NvU64);
typedef int (*ReuseMappingDbMapFunction)(void *, void *, MemoryRange, NvU64, void *, Add);
typedef void (*ReuseMappingDbUnnmapFunction)(void *, void *, MemoryRange);
typedef void *ReuseMappingDbSplitMappingFunction;
typedef struct {
    Map virtualMap, allocCtxPhysicalMap;
    void *pGlobalCtx, *pAllocator;
    ReuseMappingDbMapFunction pMapCb;
    ReuseMappingDbUnnmapFunction pUnmapCb;
    ReuseMappingDbSplitMappingFunction pSplitCb;
} ReuseMappingDb;

static int releases;
#define portMemFree(p) (++releases)
static int fallback(MemoryArea *pMemArea, int bUnmanagedRange, int status)
{
/* DRIVER */

static int unmaps;
static void *second_ctx;
static int map_cb(void *db, void *ctx, MemoryRange r, NvU64 flags, void *token, Add add)
{
    return add(token, r.start, r.start + (ctx == second_ctx ? 2000 : 1000), r.size);
}
static void unmap_cb(void *db, void *ctx, MemoryRange r)
{
    unmaps++;
}

int main(void)
{
    int owner = 0, reuse = 0, cleanup = 0;
    for (int borrowed = 0; borrowed <= 1; borrowed++) {
        for (int s = 0; s <= NV_ERR_OTHER; s++) {
            MemoryRange range = {0};
            MemoryArea a = {&range, 1};
            releases = 0;
            int rc = fallback(&a, borrowed, s);
            owner += rc != (s == NV_ERR_IN_USE ? NV_ERR_NOT_SUPPORTED : s) ||
                     releases != (!borrowed && s != NV_OK) ||
                     (borrowed && a.pRanges != &range);
        }
    }
    ReuseMappingDb db;
    reusemappingdbInit(&db, NULL, NULL, map_cb, unmap_cb, NULL);
    int ctx;
    const MemoryRange x = {10, 4}, y = {20, 4};
    MemoryArea a, b;
    for (int i = 1; i <= 2; i++) {
        fail_at = i;
        attempt = unmaps = 0;
        a = (MemoryArea){NULL, 99};
        assert(reusemappingdbMap(&db, &ctx, x, &a, 1) == NV_ERR_NO_MEMORY);
        cleanup += db.allocCtxPhysicalMap.count || db.virtualMap.count ||
                   a.pRanges || a.numRanges || unmaps != i-1;
    }
    fail_at = unmaps = 0;
    assert(reusemappingdbMap(&db, &ctx, x, &a, 1) == NV_OK);
    assert(a.numRanges == 1 && a.pRanges[0].start == 1010);
    ReuseMappingDbEntry *entry = db.virtualMap.values[0];
    fail_at = 1;
    attempt = 0;
    b = (MemoryArea){NULL, 99};
    assert(reusemappingdbMap(&db, &ctx, x, &b, 1) == NV_ERR_NO_MEMORY);
    reuse += entry->refCount != 1 || b.pRanges || b.numRanges;
    /* Isolate the subsequent lifetime test even on an unfixed checkout. */
    entry->refCount = 1;
    fail_at = 0;
    assert(reusemappingdbMap(&db, &ctx, x, &b, 1) == NV_OK);
    assert(entry->refCount == 2 && b.pRanges[0].start == 1010);
    reusemappingdbUnmap(&db, &ctx, b.pRanges[0]);
    free(b.pRanges);
    assert(!unmaps && entry->refCount == 1);
    assert(reusemappingdbMap(&db, &ctx, y, &b, 1) == NV_OK);
    reusemappingdbUnmap(&db, &ctx, a.pRanges[0]);
    assert(db.allocCtxPhysicalMap.count == 1 && db.virtualMap.count == 1 && unmaps == 1);
    reusemappingdbUnmap(&db, &ctx, b.pRanges[0]);
    cleanup += db.allocCtxPhysicalMap.count != 0 || db.virtualMap.count != 0 || unmaps != 2;
    free(a.pRanges);
    free(b.pRanges);
    assert(reusemappingdbMap(&db, &ctx, x, &a, 2) == NV_OK);
    cleanup += db.allocCtxPhysicalMap.count != 0 || db.virtualMap.count != 0;
    reusemappingdbUnmap(&db, &ctx, a.pRanges[0]);
    assert(unmaps == 3);
    free(a.pRanges);
    /* Two contexts may use identical physical ranges at distinct VAs. */
    int other;
    second_ctx = &other;
    assert(reusemappingdbMap(&db, &ctx, x, &a, 1) == NV_OK);
    assert(reusemappingdbMap(&db, &other, x, &b, 1) == NV_OK);
    assert(a.pRanges[0].start == 1010 && b.pRanges[0].start == 2010);
    assert(db.allocCtxPhysicalMap.count == 2);
    reusemappingdbUnmap(&db, &ctx, a.pRanges[0]);
    assert(db.allocCtxPhysicalMap.count == 1 && db.virtualMap.count == 1);
    reusemappingdbUnmap(&db, &other, b.pRanges[0]);
    assert(!db.allocCtxPhysicalMap.count && !db.virtualMap.count);
    free(a.pRanges);
    free(b.pRanges);
    fail_context = 1;
    a = (MemoryArea){NULL, 99};
    assert(reusemappingdbMap(&db, &ctx, x, &a, 1) == NV_ERR_NO_MEMORY);
    assert(!db.allocCtxPhysicalMap.count && !a.pRanges && !a.numRanges);
    reusemappingdbDestruct(&db);
    printf("failures: ownership=%d reuse=%d context cleanup=%d\n", owner, reuse, cleanup);
    return owner || reuse || cleanup;
}
