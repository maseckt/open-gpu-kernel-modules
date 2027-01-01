"""Exercise extracted display code with host models, without a GPU or driver."""
from pathlib import Path
import subprocess as sp
import sys
import tempfile

if len(sys.argv) != 3 or sys.argv[2] not in ('dp', 'flip'):
    sys.exit("Usage: python3 tests/experimental/display.py SOURCE_ROOT dp|flip")
root = Path(sys.argv[1]) / 'src'


def fun(s, marker):
    """Extract a function ending with an unindented closing brace."""
    a = s.index(marker)
    return s[a:s.index('\n}',a)+2]


def test(code):
    with tempfile.TemporaryDirectory() as d:
        for cc in ['g++','clang++']:
            sp.run([cc,'-x','c++','-std=c++17','-O1','-fsanitize=address,undefined',
                    '-fno-sanitize-recover=all','-o',d+'/run','-'],input=code,text=True,check=True)
            sp.run([d+'/run'], timeout=10, check=True)
            print(cc, sys.argv[2], "passed")


if sys.argv[2] == 'dp':
    dp = (root/'nvidia-modeset/src/dp/nvdp-connector.cpp').read_text()
    group = (root/'common/displayport/src/dp_groupimpl.cpp').read_text()
    conn = (root/'common/displayport/src/dp_connectorimpl.cpp').read_text()
    sink = (root/'nvidia-modeset/src/dp/nvdp-connector-event-sink.cpp').read_text()
    lost=fun(sink,'void ConnectorEventSink::lostDevice')
    cleanup='void ConnectorImpl::cleanupDeviceBeforeDelete'
    test(r'''

#include <algorithm>
#include <cassert>
#include <vector>
using NvU32 = unsigned;
using NvU64 = unsigned long long;
using NvBool = bool;
#define DP_ASSERT(x) ((void)0)
#define DP_PRINTF(...) ((void)0)
#define ARRAY_LEN(x) (sizeof(x) / sizeof(*x))
#define NVBIT(h) (1u << (h))
#define nvAssert assert
#define nvEmptyDpyIdList() 0
struct ListElement {
  ListElement *next = nullptr;
};
struct List {
  ListElement *first = nullptr;
  auto begin() { return first; }
  ListElement *end() { return nullptr; }
};
struct GroupImpl;
struct Device {
  GroupImpl *activeGroup = nullptr;
  GroupImpl *getOwningGroup() { return activeGroup; }
};
using DeviceImpl = Device;
namespace DisplayPort {
using Device = ::Device;
using Group = ::GroupImpl;
} // namespace DisplayPort
struct Members : std::vector<Device *> {
  bool contains(Device *d) { return std::find(begin(), end(), d) != end(); }
  void remove(Device *d) {
    auto i = std::find(begin(), end(), d);
    if (i != end())
      erase(i);
  }
  void insertFront(Device *d) { insert(begin(), d); }
};
struct LinkConfiguration {
  bool bIs128b132bChannelCoding = false;
};
struct ConnectorImpl {
  List activeGroups, inactiveGroups;
  Members dscEnabledDevices;
  Device *lastDeviceSetForVbios = nullptr;
  ConnectorImpl *main = this;
  LinkConfiguration getActiveLinkConfig() { return {}; }
  void configureAndTriggerECF(NvU64) { assert(false); }
  void cleanupDeviceBeforeDelete(Device *);
};
struct GroupImpl : ListElement {
  ConnectorImpl *parent;
  Members members;
  bool hdcpEnabled = false, attached = false;
  struct {
    int count = 2, begin = 0;
  } timeslot;
  bool isHeadAttached() { return attached; }
  void insert(Device *);
  void remove(Device *);
  void update(Device *, bool) {}
  void updateVbiosScratchRegister(Device *) {}
  bool contains(Device *d) { return members.contains(d); }
  Device *enumDevices(Device *d) {
    if (!d)
      return members.empty() ? nullptr : members.front();
    auto i = std::find(members.begin(), members.end(), d);
    return i == members.end() || ++i == members.end() ? nullptr : *i;
  }
  void destroy() { members.clear(); }
};
struct NVDpyEvoRec {
  struct {
    struct D {
      Device *device;
    } *pDpLibDevice = nullptr;
  } dp;
};
struct NVDispEvoRec {};
struct NVConnectorEvoRec {
  NVDispEvoRec *pDispEvo = nullptr;
  struct C *pDpLibConnector;
};
struct C {
  bool headInFirmware = false, isActive = true;
  GroupImpl *pGroup[2];
  int dpyIdList[2] = {1, 1};
  unsigned headMask = 3;
  NVConnectorEvoRec *pConnectorEvo;
};
using NVDPLibConnectorPtr = C *;
using NVDPLibConnectorRec = C;
#define FOR_ALL_EVO_DPYS(p, l, d) for (p = &dummy; p; p = nullptr)
NVDpyEvoRec dummy;
'''+fun(group,'void GroupImpl::insert')+fun(group,'void GroupImpl::remove')+
    fun(dp,'static void DPDetachEndOneHead(NVDPLibConnectorPtr pDpLibConnector, const NvU32 head)\n{')+
    (fun(conn,cleanup) if cleanup in conn else '')+
    '\nvoid lose(NVConnectorEvoRec*pConnectorEvo,Device*device){\n'+
    lost[lost.index('if (device->getOwningGroup())'):lost.index('if (pDpLibDevice->isPlugged)')]+
    '}\nvoid pauseGroups(C*pNVDpLibConnector){'+dp[dp.index('/* Before pausing DpLib'):dp.index('connector->pause();',dp.index('/* Before pausing DpLib'))]+r'''
}
int main() {
  ConnectorImpl con;
  GroupImpl a, b;
  a.parent = b.parent = &con;
  b.attached = true;
  con.activeGroups.first = &b;
  con.inactiveGroups.first = &a;
  C c;
  NVConnectorEvoRec evo;
  evo.pDpLibConnector = &c;
  c.pConnectorEvo = &evo;
  c.pGroup[0] = &a;
  c.pGroup[1] = &b;
  Device x, y;
  a.insert(&x);
  a.insert(&y);
  assert(!x.activeGroup);
  lose(&evo, &x);
  assert(!a.contains(&x) && a.contains(&y));
  a.hdcpEnabled = true;
  a.insert(&y);
  assert(a.members.size() == 1 && a.hdcpEnabled);
  DPDetachEndOneHead(&c, 0);
  assert(a.members.empty() && c.headMask == 2 && !c.dpyIdList[0]);
  a.hdcpEnabled = false;
  a.insert(&x);
  b.insert(&x);
  con.dscEnabledDevices.insertFront(&x);
  con.lastDeviceSetForVbios = &x;
'''+('con.cleanupDeviceBeforeDelete(&x);' if cleanup in conn else '')+r'''

assert(!x.activeGroup && !a.contains(&x) && !b.contains(&x) &&
       !con.lastDeviceSetForVbios && con.dscEnabledDevices.empty());
pauseGroups(&c);
assert(!c.pGroup[0] && !c.pGroup[1] && !c.dpyIdList[1] && !c.headMask);
pauseGroups(&c);
}''')
    for dev in ['dev','_device']:
        start = conn.index(f'sink->lostDevice({dev});')
        end = conn.index(f'delete {dev};', start)
        assert f'cleanupDeviceBeforeDelete({dev});' in conn[start:end]
    assert 'pNVDpLibConnector->pGroup[i] = NULL;' in fun(dp,'NvBool nvDPResume(')
else:
    evo=(root/'nvidia-modeset/src/nvkms-evo.c').read_text()
    test(r'''

#include <cassert>
using NvU32 = unsigned;
using NvBool = bool;
#define TRUE true
#define FALSE false
#define HEAD_MASK_QUERY(m, h) ((m) & (1u << (h)))
#define HEAD_MASK_UNSET(m, h) ((m) & ~(1u << (h)))
#define NV_EVO_LOCK_PIN_INTERNAL(x) (x)
struct H {
  bool flipLock;
  unsigned flipLockPin;
};
using NVEvoHeadControlPtr = H *;
struct G {
  H headControl[4], headControlAssy[4];
  unsigned flipLockPinSetForFrameLockHeadMask,
      flipLockEnabledForFrameLockHeadMask, flipLockPinSetForSliHeadMask,
      flipLockEnabledForSliHeadMask;
};
using NVEvoSubDevPtr = G *;
struct D {
  G gpus[2];
  unsigned numHeads = 4;
};
using NVDevEvoPtr = D *;
struct P {
  D *pDevEvo;
  unsigned displayOwner, active, kicks = 0, updates = 0;
};
using NVDispEvoPtr = P *;
struct RasterLockGroup {
  unsigned numDisps;
  P *pDispEvoOrder[2];
};
struct NVLockGroup {
  RasterLockGroup rasterLockGroup;
  bool flipLockEnabled;
};
struct NVEvoUpdateState {};
bool nvHeadIsActive(P *p, unsigned h) { return HEAD_MASK_QUERY(p->active, h); }
void EvoUpdateHeadParams(P *p, unsigned h, NVEvoUpdateState *) {
  p->updates |= 1u << h;
}
void nvEvoUpdateAndKickOff(P *p, bool sync, NVEvoUpdateState *, bool release) {
  assert(sync && release);
  p->kicks++;
}
'''+fun(evo,'static void DisableLockGroupFlipLock(NVLockGroup *pLockGroup)\n{')+r'''

int main() {
  // Four bits each: active heads, FrameLock enable and pin masks, initial
  // FlipLock.
  for (unsigned m = 0; m < 65536; m++) {
    D d{};
    P a{&d, 0, m & 15}, b{&d, 1, 15};
    NVLockGroup l{{2, {&a, &b}}, true};
    for (auto &g : d.gpus) {
      g.flipLockEnabledForSliHeadMask = g.flipLockPinSetForSliHeadMask = 15;
      g.flipLockEnabledForFrameLockHeadMask = (m >> 4) & 15;
      g.flipLockPinSetForFrameLockHeadMask = (m >> 8) & 15;
      for (unsigned h = 0; h < 4; h++)
        g.headControl[h] = {bool(m & (4096u << h)), 3};
    }
    DisableLockGroupFlipLock(&l);
    assert(!l.flipLockEnabled);
    DisableLockGroupFlipLock(&l);
    P *ps[] = {&a, &b};
    for (auto p : ps) {
      auto &g = d.gpus[p->displayOwner];
      unsigned updates = 0;
      for (unsigned h = 0; h < 4; h++) {
        bool active = (p->active >> h) & 1, old = (m >> (12 + h)) & 1;
        bool enabled = old && (!active || ((m >> (4 + h)) & 1));
        unsigned pin = active && !((m >> (8 + h)) & 1) ? 0 : 3;
        assert(g.headControl[h].flipLock == enabled &&
               g.headControl[h].flipLockPin == pin);
        if (enabled != old || pin != 3)
          updates |= 1u << h;
      }
      assert(g.flipLockEnabledForSliHeadMask == (15 ^ p->active) &&
             g.flipLockPinSetForSliHeadMask == (15 ^ p->active));
      assert(p->updates == updates && p->kicks == !!updates);
    }
  }
}''')
