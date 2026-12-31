"""Re-use the setup fixture for repeated attempts with the same output slot."""
from pool_fixture import *
from pool_setup import c
c=c[:c.index('int main(void)')]
# Null destroy is a diagnostic contract violation; count it and test the guard.
c=c.replace('#define NV_ASSERT assert', '''
static int diagnostics;
#define NV_ASSERT(x) do{if(!(x)) diagnostics++;}while(0)''')
c+=r'''
int main(void){
    Heap heap={0};
    CTX_BUF_POOL_INFO *out=NULL;
    assert(!ctxBufPoolInit(NULL,&heap,&out) && out);
    int total=n;
    ctxBufPoolDestroy(&out);
    assert(total==68 && !live && !out && !diagnostics);
    for(int i=1;i<=total;i++){
        for(int j=0;j<3;j++){
            n=destroyed=0;
            fail=j==2?0:i;
            int rc=ctxBufPoolInit(NULL,&heap,&out);
            if(fail){
                assert((rc==81 || rc==64) && !out && !live && n==i);
            }else{
                assert(!rc && out && n==total);
                ctxBufPoolDestroy(&out);
                assert(!out && !live && diagnostics==i-1);
                ctxBufPoolDestroy(&out);
                assert(diagnostics==i && !live && !out);
            }
        }
    }
    assert(!duplicate);
    puts("68 x (failure, failure, success, destroy); 68 NULL destroy diagnostics, guard returned");
}
'''
run(c)
