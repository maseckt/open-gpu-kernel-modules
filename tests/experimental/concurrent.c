static void *producer(void *arg){
    unsigned id=(uintptr_t)arg;
    for(unsigned n=1;n<=10000;n++){
        /* Reserve IDs 0..7 for the excluded Xids in queue.h. */
        unsigned xid=(id+1)*100000+n;
        assert(_gpuCanLogOobXidToGsp(devices,xid));
        _gpuDeferOobXidMessage(devices,xid,"test",4);
        if(n%7==0)sched_yield();
    }
    return NULL;
}
static void *worker(void *arg){
    for(;;){
        pthread_mutex_lock(&jobs);
        while(!pending && !done)pthread_cond_wait(&available,&jobs);
        if(!pending){
            pthread_mutex_unlock(&jobs);
            return NULL;
        }
        void *token=ticket;
        pending=0;
        pthread_mutex_unlock(&jobs);
        batch=0;
        _gpuLogOobXidMessageWorkItem(0,token);
    }
}
int main(void){
    pthread_t senders[4],drain;
    assert(!_gpuOobXidQueueConstruct(devices));
    assert(!pthread_create(&drain,NULL,worker,NULL));
    for(uintptr_t n=0;n<4;n++)assert(!pthread_create(&senders[n],NULL,producer,(void*)n));
    for(int n=0;n<4;n++)assert(!pthread_join(senders[n],NULL));
    pthread_mutex_lock(&jobs);
    done=1;
    pthread_cond_signal(&available);
    pthread_mutex_unlock(&jobs);
    assert(!pthread_join(drain,NULL));
    GPU_OOB_XID_QUEUE *q=s_gpuOobXidQueues;
    assert(!q->count && !q->bWorkItemPending && !pending);
    assert(delivered && delivered+dropped==40000);
    printf("Delivered %u, explicitly dropped at capacity %u\n",delivered,atomic_load(&dropped));
    _gpuOobXidQueueDestruct(devices);
}
