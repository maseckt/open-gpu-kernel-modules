#include <pthread.h>
#include <stdatomic.h>
#include <sched.h>
#include <stdio.h>
static pthread_mutex_t ring=PTHREAD_MUTEX_INITIALIZER, jobs=PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t available=PTHREAD_COND_INITIALIZER;
static atomic_uint dropped;
static int pending,done;
static unsigned delivered, previous[4],batch;
#undef portSyncSpinlockAcquire
#undef portSyncSpinlockRelease
#undef NV_PRINTF
#define portSyncSpinlockAcquire(l) assert(!pthread_mutex_lock(&ring))
#define portSyncSpinlockRelease(l) assert(!pthread_mutex_unlock(&ring))
#define LEVEL_WARNING 1
#define LEVEL_ERROR 2
#define NV_PRINTF(level,...) do{assert(level==LEVEL_WARNING);atomic_fetch_add(&dropped,1);}while(0)
static int schedule(void *arg){
    pthread_mutex_lock(&jobs);
    assert(!pending);
    ticket=arg;
    pending=1;
    pthread_cond_signal(&available);
    pthread_mutex_unlock(&jobs);
    return 0;
}
static int receive(NV2080_CTRL_INTERNAL_LOG_OOB_XID_PARAMS *x){
    unsigned id=x->xid/100000-1, seq=x->xid%100000;
    assert(id<4 && seq>previous[id] && seq<=10000 && ++batch<=8);
    assert(x->len==4 && !strcmp(x->message,"test"));
    previous[id]=seq;
    delivered++;
    return 0;
}
#define osQueueWorkItem(g,fn,arg,flags) schedule(arg)
#define _gpuSendOobXidRpc(g,x) receive(x)
