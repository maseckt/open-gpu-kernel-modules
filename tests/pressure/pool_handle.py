from pool_fixture import *
c=prefix+r'''
typedef int POOLALLOC,POOLALLOC_HANDLE,PoolPageHandleList;
typedef struct {int *pValue;} PoolPageHandleListIter;
typedef struct RM_POOL_ALLOC_MEMDESC {NvU64 ActualSize;int *pPageHandleList;} MEMORY_DESCRIPTOR;
static int live,locks,fail,refs,insert,freed;
static int entries[8];
static int *append(int *n){if(++insert==fail)return NULL;return entries+(*n)++;}
static void *allocate(size_t size){live++;return calloc(1,size);}
static void drop(void *p){if(p){live--;free(p);}}
#define portMemAllocNonPaged allocate
#define portMemFree drop
#define listInit(l,a) (*(l)=0)
#define listAppendNew append
#define listRemove(l,p) (--*(l))
#define listHead(x) entries
#define listIterAll(l) ((PoolPageHandleListIter){entries+*(l)})
#define listIterNext(i) ((i)->pValue>entries ? (--(i)->pValue,1):0)
#define listClear(l) (*(l)=0)
#define portSyncMutexAcquire(x) assert(!locks++)
#define portSyncMutexRelease(x) assert(!--locks)
#define poolGetListLength(...)
#define NvU64_LO32(x) ((unsigned)(x))
#define memdescGetContiguity(...) 0
#define poolAllocateContig(...) 64
#define poolAllocate(p,h) 0
#define poolFree(p,h) freed++
#define memdescDescribe(...)
#define memdescFillPages(...)
#define rmMemPoolAddRef(x) refs++
'''+info+fn(pool,'NV_STATUS\nrmMemPoolAllocate\n').replace('pPageHandle->address','0')+r'''
int main(void){
    unsigned wrong=0,n=0;
    for(int top=0;top<NUM_POOLS;top++)for(int pages=1;pages<=4;pages++)for(fail=1;fail<=pages;fail++){
        RM_POOL_ALLOC_MEM_RESERVE_INFO p={.topmostPoolIndex=top};
        MEMORY_DESCRIPTOR m={.ActualSize=pages*poolAllocSizes[top]};
        insert=refs=freed=live=0;
        int rc=rmMemPoolAllocate(&p,&m);
        wrong+=rc!=81||live||refs||freed!=fail-1||locks||m.pPageHandleList!=NULL;
        n++;
    }
    printf("handle allocation OOM wrong status/ownership=%u/%u\n",wrong,n);
    return !!wrong;
}
'''
run(c,('-ftrivial-auto-var-init=pattern',))
