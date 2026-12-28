static void burst(OBJGPU *g){
    for(unsigned i=0;i<9;i++)_gpuDeferOobXidMessage(g,40+i,"burst",5);
}
static void reload(OBJGPU *g){
    _gpuOobXidQueueUnload(g);
    _gpuOobXidQueueLoad(g);
    submitError=0;
    _gpuDeferOobXidMessage(g,109,"new",3);
}
int main(void){
    OBJGPU *g=devices;
    GPU_OOB_XID_QUEUE *q=s_gpuOobXidQueues;
    failAlloc=1;
    assert(_gpuOobXidQueueConstruct(g)==NV_ERR_NO_MEMORY);
    failAlloc=0;
    assert(!_gpuOobXidQueueConstruct(g));
    for(unsigned xid=0;xid<8;xid++)assert(!_gpuCanLogOobXidToGsp(g,xid));
    for(properties=0;properties<32;properties++)
        assert(!!_gpuCanLogOobXidToGsp(g,13)==((properties&16) && !(properties&12) && (properties&3)!=1));
    properties=16;
    int *blocks[]={&reset,&recovery,&unloading,&shutdown,&lowPower,&gsp.bFatalError,
                   &gsp.bGspRmUnloaded,&gsp.bGspRmForceUnloaded};
    for(unsigned i=0;i<8;i++){
        *blocks[i]=1;assert(!_gpuCanLogOobXidToGsp(g,13));*blocks[i]=0;
    }
    for(rpc.timeoutCount=0;rpc.timeoutCount<5;rpc.timeoutCount++)
        assert(_gpuCanLogOobXidToGsp(g,13)==(rpc.timeoutCount<3));
    rpc.timeoutCount=0;
    for(unsigned mask=0;mask<64;mask++){
        isr=mask&1;group=mask&2;deviceLock=mask&4;raised=mask&8;bc=mask&16;polling=mask&32;
        int accept=!isr && group;
        int defer=accept && (raised || !deviceLock || bc || polling);
        sent=scheduled=0;
        gpuLogOobXidMessage_KERNEL(g,13,"hello",5);
        assert(sent==(accept&&!defer) && scheduled==defer && q->count==defer);
        polling=0;
        if(defer)_gpuLogOobXidMessageWorkItem(0,ticket);
        assert(sent==accept && !q->bWorkItemPending && bc==(mask&16));
    }
    sent=scheduled=0;
    char msg[100];memset(msg,'a',sizeof msg);
    for(int round=0;round<3;round++){
        for(unsigned i=0;i<10;i++)_gpuDeferOobXidMessage(g,20+i,msg,sizeof msg);
        assert(scheduled==round+1 && q->count==8 && q->entries[q->head].len==80);
        _gpuLogOobXidMessageWorkItem(0,ticket);
        assert(sent==8 && !q->count && !q->bWorkItemPending);
        for(unsigned i=0;i<8;i++)assert(order[i]==20+i);
        sent=0;
    }
    assert(overflows==6);
    submitError=1;
    _gpuDeferOobXidMessage(g,13,msg,1);
    assert(!q->bWorkItemPending && !q->count);
    assert(submitFailures==1 && submitDrops==1);
    duringSubmit=burst;
    _gpuDeferOobXidMessage(g,13,msg,1);
    assert(!q->count && !q->bWorkItemPending && overflows==8);
    assert(submitFailures==2 && submitDrops==9);
    duringSubmit=reload;
    _gpuDeferOobXidMessage(g,31,msg,1);
    assert(submitFailures==3 && submitDrops==9 && q->count==1 && q->bWorkItemPending);
    _gpuLogOobXidMessageWorkItem(0,ticket);
    assert(sent==1 && order[0]==109 && !q->count && !q->bWorkItemPending);
    submitError=0;
    for(failure=1;failure<=5;failure++){
        sent=0;
        _gpuDeferOobXidMessage(g,13,msg,1);
        _gpuDeferOobXidMessage(g,31,msg,1);
        _gpuLogOobXidMessageWorkItem(0,ticket);
        assert(sent==1 && !q->count && !q->bWorkItemPending);
    }
    sent=failure=0;
    _gpuDeferOobXidMessage(g,13,msg,1);
    void *old=ticket;
    _gpuOobXidQueueUnload(g);
    _gpuDeferOobXidMessage(g,31,msg,1);
    assert(!q->count && !q->bWorkItemPending);
    _gpuOobXidQueueLoad(g);
    _gpuDeferOobXidMessage(g,109,msg,1);
    _gpuLogOobXidMessageWorkItem(0,old);
    assert(!sent && q->count==1 && q->bWorkItemPending);
    _gpuLogOobXidMessageWorkItem(0,ticket);
    assert(sent==1 && order[0]==109);
    sent=scheduled=0;refill=19;
    _gpuDeferOobXidMessage(g,20,msg,1);
    for(int i=1;i<=3;i++){
        assert(scheduled==i && q->bWorkItemPending);
        _gpuLogOobXidMessageWorkItem(0,ticket);
        assert(sent==(i==3?20:i*8));
    }
    for(unsigned i=0;i<20;i++)assert(order[i]==20+i);
    assert(!q->bWorkItemPending && q->count==0);
    sent=scheduled=0;refill=8;
    _gpuDeferOobXidMessage(g,13,msg,1);
    submitError=1;
    _gpuLogOobXidMessageWorkItem(0,ticket);
    assert(sent==8 && scheduled==2 && !q->bWorkItemPending && !q->count);
    assert(submitFailures==4 && submitDrops==10);
    submitError=0;
    _gpuDeferOobXidMessage(g,31,msg,1);
    _gpuLogOobXidMessageWorkItem(0,ticket);
    assert(sent==9 && order[8]==31 && !q->bWorkItemPending && !q->count);
    puts("Submission drops: single=1 burst=8 stale=0 handoff=1; recovery OK");
    _gpuOobXidQueueDestruct(g);
    assert(!q->pLock);
    _gpuOobXidQueueDestruct(g);
    return 0;
}
