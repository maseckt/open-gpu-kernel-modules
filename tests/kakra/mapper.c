// Exercise the constructor after the internal semaphore surface is acquired.
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>

enum { NV_OK, NV_ERR_NO_MEMORY, DEP_ERROR, NV01_NULL_OBJECT = 0 };
enum { SUCCESS, DEPENDENCY, LOCK, PARAMS };
static int fault, ends, surfaces, locks, dependencies, allocations;
typedef struct {
    void *pMemoryMapper, *pLock;
    unsigned numRefs;
} Worker;
typedef struct {
    Worker *pWorkerParams;
    void *pNotification, *pOperationQueue;
    int hInternalClient, hInternalSemaphoreSurface;
    struct { void (*func)(void); void *arg; } semaphoreCallback;
} Mapper;

static void memmapperSemaphoreEventCallback(void) {}
static void *alloc(size_t size)
{
    void *ptr = malloc(size);
    assert(ptr);
    allocations++;
    return ptr;
}
static void portMemFree(void *ptr)
{
    if (ptr) allocations--;
    free(ptr);
}
static void release(void *api, int client, int surface)
{
    assert(client == 1 && surface == 2);
    surfaces++;
}
static int lock;
static void portSyncRwLockDestroy(void *ptr)
{
    assert(ptr == &lock && locks == 1);
    locks--;
}
#define portMemAllocNonPaged(n) (fault == PARAMS ? NULL : alloc(n))
#define portSyncRwLockCreate(...) (fault == LOCK ? NULL : (locks++, &lock))
#define memmgrMemEndTransfer(...) ends++
#define refAddDependant(...) (dependencies++, fault == DEPENDENCY ? DEP_ERROR : NV_OK)
#define NV_ASSERT_OK_OR_GOTO(s, call, label) do { if ((s = (call)) != NV_OK) goto label; } while (0)
#define NV_CHECK_TRUE_OR_GOTO(s, level, ok, err, label) \
    do { if (!(ok)) { s = err; goto label; } } while (0)

static int construct(Mapper *pMemoryMapper)
{
    int status = NV_OK;
    struct { void (*Free)(void *, int, int); } api = { release }, *pRmApi = &api;
/* DRIVER */

int main(void)
{
    int failures = 0;
    for (fault = SUCCESS; fault <= PARAMS; fault++) {
        ends = surfaces = locks = dependencies = allocations = 0;
        Mapper mapper = { .pOperationQueue = alloc(1), .pNotification = &mapper,
                          .hInternalClient = 1, .hInternalSemaphoreSurface = 2 };
        int status = construct(&mapper);
        if (fault == SUCCESS) {
            assert(status == NV_OK && dependencies == 1 && !ends && !surfaces);
            assert(allocations == 2 && locks == 1 && mapper.pWorkerParams->numRefs == 1);
            assert(mapper.pWorkerParams->pMemoryMapper == &mapper);
            portSyncRwLockDestroy(mapper.pWorkerParams->pLock);
            portMemFree(mapper.pWorkerParams);
            portMemFree(mapper.pOperationQueue);
        } else if (status != (fault == DEPENDENCY ? DEP_ERROR : NV_ERR_NO_MEMORY) ||
                   ends != 1 || surfaces != 1 || dependencies != (fault == DEPENDENCY) ||
                   locks || allocations) {
            fprintf(stderr, "fault=%d status=%d locks=%d allocations=%d\n",
                    fault, status, locks, allocations);
            failures++;
        }
    }
    printf("MemoryMapper constructor failures=%d/4\n", failures);
    return failures != 0;
}
