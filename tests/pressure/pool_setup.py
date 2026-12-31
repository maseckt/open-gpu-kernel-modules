from pool_fixture import *
c=prefix+r'''
typedef int POOLALLOC;
typedef struct {void *pPmaObject;} Heap;
typedef struct {RM_POOL_ALLOC_MEM_RESERVE_INFO *pMemPool[POOL_CONFIG_MAX_SUPPORTED];} CTX_BUF_POOL_INFO;
static int fail,n,live,duplicate,destroyed;
static void *old[16];
static void *allocate(size_t size){
    if(++n==fail)return NULL;
    live++;return calloc(1,size);
}
static void drop(void *p){assert(p&&live>0);live--;free(p);}
#define portMemAllocNonPaged allocate
#define portMemFree drop
#define poolInitialize(...) allocate(4)
#define poolDestroy drop
#define poolGetListLength(p,f,a,b) (*(f)=*(a)=*(b)=0)
#define rmMemPoolGetRef(x) 0
#define portSyncMutexSize 4
#define portSyncMutexInitialize(x) (++n==fail?64:0)
#define portSyncMutexDestroy(x)
#define RMCFG_FEATURE_PLATFORM_WINDOWS 0
#define RMCFG_FEATURE_PLATFORM_MODS 0
#define FLD_SET_DRF(...) 0
#define ctxBufPoolIsSupported(g) 1
#define gpuIsCCFeatureEnabled(g) 0
#define gpuIsTdispFeatureEnabled(g) 0
#define rmMemPoolAllocateProtectedMemory(...) abort()
'''+info+fn(pool,'void\nrmMemPoolDestroy\n')+r'''
/* Detect stale ownership before executing a second destructor. */
static void destroy(RM_POOL_ALLOC_MEM_RESERVE_INFO *p){
    for(int i=0;i<destroyed;i++)if(old[i]==p){duplicate++;return;}
    old[destroyed++]=p;rmMemPoolDestroy(p);
}
#define rmMemPoolDestroy destroy
'''+fn(pool,'NV_STATUS\nrmMemPoolSetup\n')+fn(ctx,'void\nctxBufPoolDestroy\n')+fn(ctx,'NV_STATUS\nctxBufPoolInit\n')+r'''
int main(void){
    int total=0;
    for(fail=0;fail<=total;fail++){
        CTX_BUF_POOL_INFO *out=NULL;
        Heap heap={0};n=destroyed=0;
        int rc=ctxBufPoolInit(NULL,&heap,&out);
        if(!fail){assert(!rc&&out);total=n;ctxBufPoolDestroy(&out);}
        else assert((rc==81||rc==64)&&!out);
        assert(!live&&!out);
    }
    printf("init failures=%d duplicate destroy attempts=%d\n",total,duplicate);
    return !!duplicate;
}
'''
if __name__ == '__main__':
    run(c)
