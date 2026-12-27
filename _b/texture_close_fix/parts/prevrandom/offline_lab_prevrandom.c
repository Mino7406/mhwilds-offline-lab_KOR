// offline_lab_prevrandom : REFramework plugin part (reframework\plugins). Makes the "do not repeat the last pick" draw of behaviour tables
// answer like the retail game, in the memory of the running beta exe; no game file is changed.
//
// Only the compiled behaviour tables of em0166, em0162, em1165 and em0161 are touched (67 draws in 37 functions, sites.h). No other monster
// uses these functions: every table is compiled into functions of its own.
//   last pick = the range lo < x <= hi of the draw before, r = random % 100
//   beta   : r = random % (100 - (hi - lo)), values from lo on are moved up by hi - lo + 1 : the last pick is taken out, the rest keeps its share
//   retail : if lo < r <= hi the answer is hi + 1 : the whole share of the last pick goes to the branch after it
// Per draw two writes of the same length as the code they replace: the divisor stays 100 (3-4 bytes) and the arithmetic after the
// random call (17-33 bytes). No jump goes into the middle of a write, no address or stack use changes.
//
// Results: 1 changed now, 2 was already changed, 0 bytes differ (nothing written), -1 could not write, -2 not the beta exe (nothing read or written)
// All places are compared before the first write.
#include <windows.h>
#include <string.h>
#include "sites.h"

#define BETA_IMAGE_SIZE 0x16c19000
#define N (sizeof k_site / sizeof k_site[0])
static int g_result = -2;

__declspec(dllexport) int prevrandom_apply(unsigned char* base) {
    IMAGE_NT_HEADERS* nt = (IMAGE_NT_HEADERS*)(base + ((IMAGE_DOS_HEADER*)base)->e_lfanew);
    if (nt->OptionalHeader.SizeOfImage != BETA_IMAGE_SIZE) return -2;
    size_t i, is_old = 0, is_new = 0;
    for (i = 0; i < N; i++) {
        is_old += !memcmp(base + k_site[i].rva, k_site[i].old_, k_site[i].n);
        is_new += !memcmp(base + k_site[i].rva, k_site[i].new_, k_site[i].n);
    }
    if (is_new == N) return 2;
    if (is_old != N) return 0;
    for (i = 0; i < N; i++) {
        unsigned char* p = base + k_site[i].rva; DWORD old, tmp;
        if (!VirtualProtect(p, k_site[i].n, PAGE_EXECUTE_READWRITE, &old)) break;
        memcpy(p, k_site[i].new_, k_site[i].n);
        VirtualProtect(p, k_site[i].n, old, &tmp);
        FlushInstructionCache(GetCurrentProcess(), p, k_site[i].n);
    }
    if (i == N) return 1;
    while (i--) {   // put back what was written
        unsigned char* p = base + k_site[i].rva; DWORD old, tmp;
        if (!VirtualProtect(p, k_site[i].n, PAGE_EXECUTE_READWRITE, &old)) continue;
        memcpy(p, k_site[i].old_, k_site[i].n);
        VirtualProtect(p, k_site[i].n, old, &tmp);
        FlushInstructionCache(GetCurrentProcess(), p, k_site[i].n);
    }
    return -1;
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
        ((void (*)(const char*, ...))p->functions[g_result > 0 ? 11 : 9])("[OfflineLabPrevRandom] result=%d %s", g_result, text(g_result));
    return 1;
}

BOOL WINAPI DllMain(HINSTANCE h, DWORD why, LPVOID r) {
    (void)r;
    if (why == DLL_PROCESS_ATTACH) {
        DisableThreadLibraryCalls(h);
        g_result = prevrandom_apply((unsigned char*)GetModuleHandleW(0));
    }
    return TRUE;
}
