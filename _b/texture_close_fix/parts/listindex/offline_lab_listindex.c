// offline_lab_listindex : REFramework plugin part (reframework\plugins). The large monster guide keeps the chosen line in memory only, not in the save.
//
// Why: the kit adds three lines to the guide. The beta writes the number of the chosen line into the save and reads it back whenever the guide
// opens. When the kit is removed the list is shorter, and the list view (14cacde50) and the big view (14ce58cd0) read a line that is not there (null + 0x2c).
//   write  14994b82c  E9 -> C3  setSelectedEnemyListIndex no longer goes on to cEnemyReportParam_MR.setListIndex; the number in memory is set before
//   read   14994b638  7E -> EB  init (every time the guide opens) no longer takes the numbers from the save; view, sort and page are still read
// Both or none. While the game runs the guide remembers the line as before; after a restart it starts at the first line, as the retail game always does.
//
// Results: 1 changed now, 2 was already changed, 0 bytes differ (nothing written), -1 could not write, -2 not the beta exe (nothing read or written)
// The whole code around both bytes is compared before the first write (bytes.h).
#include <windows.h>
#include <string.h>
#include "bytes.h"

#define BETA_IMAGE_SIZE 0x16c19000
static int g_result = -2;

static const struct { unsigned rva, n; const unsigned char* code; unsigned at; unsigned char old_, new_; } k_place[2] = {
    {k_write_rva, sizeof k_write, k_write, 0x994b82c, 0xe9, 0xc3},
    {k_read_rva, sizeof k_read, k_read, 0x994b638, 0x7e, 0xeb},
};

static int put(unsigned char* p, unsigned char v) {
    DWORD old, tmp;
    if (!VirtualProtect(p, 1, PAGE_EXECUTE_READWRITE, &old)) return 0;
    *p = v;
    VirtualProtect(p, 1, old, &tmp);
    FlushInstructionCache(GetCurrentProcess(), p, 1);
    return 1;
}

__declspec(dllexport) int listindex_apply(unsigned char* base) {
    IMAGE_NT_HEADERS* nt = (IMAGE_NT_HEADERS*)(base + ((IMAGE_DOS_HEADER*)base)->e_lfanew);
    if (nt->OptionalHeader.SizeOfImage != BETA_IMAGE_SIZE) return -2;
    int i, is_old = 0, is_new = 0;
    for (i = 0; i < 2; i++) {
        unsigned k = k_place[i].at - k_place[i].rva;
        const unsigned char* p = base + k_place[i].rva;
        if (k_place[i].code[k] != k_place[i].old_ || memcmp(p, k_place[i].code, k) || memcmp(p + k + 1, k_place[i].code + k + 1, k_place[i].n - k - 1)) return 0;
        is_old += p[k] == k_place[i].old_;
        is_new += p[k] == k_place[i].new_;
    }
    if (is_new == 2) return 2;
    if (is_old != 2) return 0;
    if (!put(base + k_place[0].at, k_place[0].new_)) return -1;
    if (!put(base + k_place[1].at, k_place[1].new_)) { put(base + k_place[0].at, k_place[0].old_); return -1; }
    return 1;
}

static const char* text(int r) {
    return r == 1 ? "changed" : r == 2 ? "already changed" : r == 0 ? "NOT changed: game code differs, nothing written"
         : r == -1 ? "NOT changed: could not write" : "NOT changed: not the beta exe, nothing written";
}

// REFramework calls this once after start-up; one line goes to re2_framework_log.txt. functions[9..11] are log_error, log_warn, log_info
// (plugin version 1.17), as in offline_lab_f62.c. Must return true.
typedef struct { void* module; const void* version; void* const* functions; } InitParam;
__declspec(dllexport) unsigned char reframework_plugin_initialize(const InitParam* p) {
    if (p && p->functions && p->functions[11])
        ((void (*)(const char*, ...))p->functions[g_result > 0 ? 11 : 9])("[OfflineLabListIndex] result=%d %s", g_result, text(g_result));
    return 1;
}

BOOL WINAPI DllMain(HINSTANCE h, DWORD why, LPVOID r) {
    (void)r;
    if (why == DLL_PROCESS_ATTACH) {
        DisableThreadLibraryCalls(h);
        g_result = listindex_apply((unsigned char*)GetModuleHandleW(0));
    }
    return TRUE;
}
