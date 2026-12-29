/* Existing node selected under the surface lock; test the registration transaction. */
#include <stdio.h>
typedef struct Listener { int Data; struct Listener *Next; } Listener;
typedef struct { int newValue; Listener *pListeners; } Node;
enum { NV_OK, NV_ERR_STATE_IN_USE, OOM };
#define NV_PRINTF(...)
#define portSyncSpinlockRelease(...)
#define registerEventNotification(...) register_result
#define listRemove(list,node) (removed++)
#define portMemFree(node) ((void)0)
static int removed;

static int add(Node *pValueListeners, int newValue, int notificationHandle, int register_result)
{
    Listener *pListener;
    int rmStatus = NV_OK;
/* DRIVER */
    return rmStatus;
}

int main(void)
{
    /* initial update, listener, requested update, handle, registration result,
       expected status, retained update, number of nodes removed */
    static const int cases[][8] = {
        {7, 0, 9, 0, NV_OK, NV_ERR_STATE_IN_USE, 7, 0},
        {7, 1, 0, 1, NV_OK, NV_ERR_STATE_IN_USE, 7, 0},
        {0, 1, 9, 1, NV_OK, NV_ERR_STATE_IN_USE, 0, 0},
        {7, 0, 0, 2, OOM, OOM, 7, 0},
        {0, 1, 9, 2, OOM, OOM, 0, 0},
        {0, 0, 9, 2, OOM, OOM, 0, 1},
        {0, 0, 0, 2, OOM, OOM, 0, 1},
        {0, 0, 9, 0, NV_OK, NV_OK, 9, 0},
        {7, 1, 0, 2, NV_OK, NV_OK, 7, 0},
    };
    int failed = 0;
    for (unsigned i = 0; i < sizeof(cases)/sizeof(cases[0]); i++) {
        const int *c = cases[i];
        Listener listener = {1, NULL};
        Node node = {c[0], c[1] ? &listener : NULL};
        removed = 0;
        int rc = add(&node, c[2], c[3], c[4]);
        failed += rc != c[5] || (!removed && node.newValue != c[6]) || removed != c[7];
    }
    printf("waiter failures: %d/9\n", failed);
    return failed != 0;
}
