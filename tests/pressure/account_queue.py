"""Verify the flags passed to alloc_workqueue with old and new headers."""
from pathlib import Path
import subprocess

source = Path("kernel-open/nvidia/nv.c").read_text()
end = source.index("    if (nv_account_mm_wq == NULL)")
call = source[source.rindex("\n\n", 0, end):end]
for modern in (True, False):
    preamble = """
        enum { WQ_MEM_RECLAIM = 8 };
        #define alloc_workqueue(name, flags, limit) (flags)
    """
    if modern:
        preamble += """
            enum { WQ_PERCPU = 256 };
            #define NV_WQ_PERCPU_PRESENT 1
        """
    subprocess.run(["cc", "-x", "c", "-fsyntax-only", "-"], check=True,
                   input=preamble + "enum {\n" + call.replace(";", "") + "\n};\n" +
                   f'_Static_assert(nv_account_mm_wq == {264 if modern else 8}, "queue flags");',
                   text=True)
