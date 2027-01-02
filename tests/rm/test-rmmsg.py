"""Check generated pressure rules against the Release RM message filter."""
from pathlib import Path
import re
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(root / "tools"))
import rmmsg

rm = root / "src/nvidia"
source = (rm / "src/kernel/diagnostics/nvlog_printf.c").read_text()


def function(marker):
    start = source.index(marker)
    return source[start:source.index("\n}", start) + 2] + "\n"


code = r"""
#include <assert.h>
#include <string.h>
typedef unsigned NvU32;
typedef int NvBool;
typedef struct {int (*getProperty)(void *,int);} OBJSYS;
static int disabled(void *p,int k){return 0;}
static OBJSYS sys={disabled};
#define SYS_GET_INSTANCE() (&sys)
#define PDB_PROP_SYS_DEBUGGER_DISABLED 0
#define NVBIT(i) (1U<<(i))
#define NV_TRUE 1
#define NV_FALSE 0
"""
for header in ("inc/kernel/core/printf.h", "inc/libraries/utils/nvprintf_level.h",
               "../common/sdk/nvidia/inc/ctrl/ctrl0000/ctrl0000system.h"):
    code += "".join(line for line in (rm / header).read_text().splitlines(True)
                    if re.match(r"^#define (NVRM_MSG_\w+|LEVEL_\w+|NV0000_CTRL_SYSTEM_DEBUG_RMMSG_SIZE)\s", line))
code += function("static const char *nv_strnstr\n")
code += "char RmMsg[NV0000_CTRL_SYSTEM_DEBUG_RMMSG_SIZE];\n"
code += function("NvU32\nnvDbgRmMsgCheck\n") + function("static NvBool\nnvDbg_PrintMsg\n")
code += r"""
static void check(const char *file, int n, int expect) {
    NvBool force = 0;
    NvU32 prefix = 0;
    assert(nvDbg_PrintMsg(file,n,"fn",LEVEL_WARNING,"",&force,&prefix)==expect);
    assert(force==expect);
    assert(!nvDbg_PrintMsg(file,n+1,"fn",LEVEL_WARNING,"",&force,&prefix));
    assert(nvDbg_PrintMsg(file,n+1,"fn",LEVEL_ERROR,"",&force,&prefix));
}
int main(void) {
"""
with tempfile.TemporaryDirectory() as tmp:
    for cc, region in ((cc, r) for cc in ("gcc", "clang") for r in (False, True)):
        assert not rmmsg.sites(cc, False, region)
        sites = rmmsg.sites(cc, True, region)
        assert len(sites) == 20 + region
        assert {k for k in sites if k.startswith("PMA ")} == {
            "PMA contiguous reserve", "PMA search", "PMA retry", "PMA eviction", "PMA sample"
        } | ({"PMA range"} if region else set())
        test = code
        for group, expected in (("", 0), ("pma", 5 + region), ("all", 20 + region)):
            rules = rmmsg.rules(sites, group) if group else ""
            if group:
                cmd = [sys.executable, "-B", root / "tools/rmmsg.py", "--cc", cc]
                if group == "all":
                    cmd.extend(["--group", "all"])
                if region:
                    cmd.append("--region")
                assert subprocess.check_output(cmd, text=True).strip() == rules
            test += f'_Static_assert(sizeof("{rules}") <= sizeof(RmMsg),"size"); strcpy(RmMsg,"{rules}");\n'
            hits = 0
            for label, (file, line) in sites.items():
                hit = group == "all" or (group == "pma" and label.startswith("PMA "))
                hits += hit
                test += f'check("{file}",{line},{int(hit)});\n'
            assert hits == expected
        exe = Path(tmp) / cc
        subprocess.run([cc, "-std=c17", "-no-pie", "-fsanitize=address,undefined",
                        "-fno-sanitize-recover=all", "-x", "c", "-", "-o", exe],
                       input=test + "}\n", text=True, check=True)
        subprocess.run([exe], check=True)
        print(cc, f"Release: default 0, PMA {5+region}, all {20+region}")
