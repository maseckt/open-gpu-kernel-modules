from pool_fixture import *
c=prefix+r'''
typedef struct {NvU64 address;void *pMetadata;} POOLALLOC_HANDLE;
typedef int (*allocCallback_t)(void *,NvU64,NvU64,POOLALLOC_HANDLE *);
typedef struct {NvU64 pageAddr,bitmap;void *pParent;} POOLNODE;
typedef struct {
    int freeList,partialList,flags;
    NvU64 upstreamPageSize;
    struct {allocCallback_t allocCb;void (*freeCb)(void*,NvU64,POOLALLOC_HANDLE*);void *pUpstreamCtx;} callBackInfo;
} POOLALLOC;
static int held,failed,invalid,failCb,failNode;
static POOLNODE node;
static int alloc(void *ctx,NvU64 size,NvU64 count,POOLALLOC_HANDLE *h){
    assert(!held&&count==1);
    if(failCb)return 81;
    held=1;h->address=size;h->pMetadata=ctx;return 0;
}
static void drop(void *ctx,NvU64 size,POOLALLOC_HANDLE *h){
    assert(held&&h->address==size&&h->pMetadata==ctx);held=0;
}
#define PORT_ALLOC(a,b) (failNode?NULL:&node)
#define PORT_FREE(a,b) assert((b)==&node)
#define listCount(x) (*(x))
#define FLD_TEST_DRF(a,b,c,d,x) (x)
#define allocPartialList(...) abort()
#define allocFreeList(p,h) assert((p)->freeList==1)
#define listPrependExisting(l,n) do{if(!(n)){invalid++;return 81;}++*(l);}while(0)
'''+fn(lib,'NV_STATUS\npoolAllocate\n')+r'''
int main(void){
    for(int i=0;i<NUM_POOLS;i++)for(failCb=0;failCb<2;failCb++)
    for(failNode=0;failNode<2;failNode++){
        POOLALLOC p={.flags=1,.upstreamPageSize=poolAllocSizes[i],.callBackInfo={alloc,drop,&node}};
        POOLALLOC_HANDLE h={0};held=0;
        int rc=poolAllocate(&p,&h);
        assert(rc==(failCb||failNode?81:0));
        if(rc)failed+=!!held;
        else assert(held&&p.freeList==1&&node.pParent==&node);
    }
    printf("auto-populate=%d null insertions=%d lost parent refs=%d\n",4*NUM_POOLS,invalid,failed);
    return !!(invalid||failed);
}
'''
run(c)
