"""Exercise the actual poll switch with synthetic RPC statuses, without a GPU."""
from pathlib import Path
import subprocess, sys, tempfile

source = Path(sys.argv[1]).read_text().split('\nkgspRecvPoll_IMPL\n', 1)[1]
switch = source[source.index('        switch (rpcStatus)'):source.index('        rpcStatus = _kgspRpcSanityCheck')]
code = r'''
#include <stddef.h>
#include <stdio.h>
enum { NV_OK, NV_WARN_MORE_PROCESSING_REQUIRED, ERROR };
#define _kgspCompleteRpcHistoryEntry(...) ((void)0)
#define _kgspCheckSlowRpc(...) ((void)0)
int main(void) {
    int failures = 0;
    for (unsigned count=0; count<=5; count++)
    for (int callback=0; callback<=1; callback++)
    for (int result=0; result<=ERROR; result++) {
        unsigned want;
        int bSlowGspRpc=0, rpcStatus=result;
        int expectedFunc=callback ? 0 : 7;
        void *pConditionFunc=callback ? &callback : NULL;
        struct rpc { unsigned timeoutCount; } rpc={count}, *pRpc=&rpc;
        (void)expectedFunc; (void)pConditionFunc;
''' + switch + r'''
        if (result != NV_OK) return 2;
done:
        want = (result==NV_WARN_MORE_PROCESSING_REQUIRED && !callback) ? 0 : count;
        if (rpc.timeoutCount != want || rpcStatus != (result==ERROR ? ERROR : NV_OK))
            failures++;
    }
    printf("GSP poll switch: %d / 36 failed\n", failures);
    return failures != 0;
}
'''
with tempfile.TemporaryDirectory() as d:
    for cc in ('gcc', 'clang'):
        exe = Path(d)/cc
        subprocess.run([cc,'-std=c17','-Wall','-Werror','-fsanitize=undefined','-fno-sanitize-recover=all','-x','c','-','-o',exe], input=code.encode(), check=True)
        subprocess.run([exe],check=True)
