// offline_lab_iconframe : REFramework plugin part (reframework\plugins). The map and minimap icon of an arch-tempered (LEGENDARY_ID KING) monster
// gets the red frame. Works in the memory of the running beta exe; no game file is changed.
//
// app.cGUIMapEmBossIconDrawUpdater.setupBossIcon (exe+0x720aaf0) picks the frame. Monsters with _IsChampion have their own frames. For the others:
//   cmp edi,33 (EM0160_00_0); jne purple; mov edx,2e0a (red); cmp ebp,2 (KING); je draw; jmp purple
// The first compare (3 bytes at exe+0x720b02b, inside one aligned qword) becomes cmp edi,edi; nop. The jne is never taken, only KING decides.
// All KING monsters of the released quests are champions or EM0160, so nothing changes there. No code is added, nothing runs more often.
//
// Results: 1 changed now, 2 was already changed, 0 bytes differ (nothing written), -1 could not write, -2 not the beta exe (nothing read or written)
#include <windows.h>
#include <stdint.h>
#include <string.h>

#define BETA_IMAGE_SIZE 0x16c19000
#define FN 0x720aaf0
#define FN_SIZE 0x891
#define SITE 0x720b02b
#define SITE_SIZE 3
static const unsigned char k_old[3] = {0x83,0xff,0x33}, k_new[3] = {0x39,0xff,0x90};
static int g_result = -2;

static uint64_t icon_fnv(const unsigned char* p) {   // FNV-1a of the function, the bytes this plugin writes count as 0
    uint64_t h = 0xcbf29ce484222325ull;
    for (size_t i = 0; i < FN_SIZE; i++) h = (h ^ (i - (SITE - FN) < SITE_SIZE ? 0 : p[i])) * 0x100000001b3ull;
    return h;
}
#include "hash.h"

__declspec(dllexport) int iconframe_apply(unsigned char* base) {
    IMAGE_NT_HEADERS* nt = (IMAGE_NT_HEADERS*)(base + ((IMAGE_DOS_HEADER*)base)->e_lfanew);
    if (nt->OptionalHeader.SizeOfImage != BETA_IMAGE_SIZE) return -2;
    unsigned char* site = base + SITE; DWORD old, tmp;
    if (icon_fnv(base + FN) != H_FN) return 0;
    if (!memcmp(site, k_new, 3)) return 2;
    if (memcmp(site, k_old, 3)) return 0;
    if (!VirtualProtect(site, 3, PAGE_EXECUTE_READWRITE, &old)) return -1;
    volatile LONG64* q = (volatile LONG64*)(site - 3); LONG64 v = *q;     // exe+0x720b028
    memcpy((unsigned char*)&v + 3, k_new, 3);
    InterlockedExchange64(q, v);
    VirtualProtect(site, 3, old, &tmp);
    FlushInstructionCache(GetCurrentProcess(), site, 3);
    return 1;
}

static const char* text(int r) {
    return r == 1 ? "changed" : r == 2 ? "already changed" : r == 0 ? "NOT changed: game code differs, nothing written"
         : r == -1 ? "NOT changed: could not write" : "NOT changed: not the beta exe, nothing written";
}

typedef struct { void* module; const void* version; void* const* functions; } InitParam;
__declspec(dllexport) unsigned char reframework_plugin_initialize(const InitParam* p) {
    if (p && p->functions && p->functions[11])
        ((void (*)(const char*, ...))p->functions[g_result > 0 ? 11 : 9])("[OfflineLabIconFrame] result=%d %s", g_result, text(g_result));
    return 1;
}

BOOL WINAPI DllMain(HINSTANCE h, DWORD why, LPVOID r) {
    (void)r;
    if (why == DLL_PROCESS_ATTACH) {
        DisableThreadLibraryCalls(h);
        g_result = iconframe_apply((unsigned char*)GetModuleHandleW(0));
    }
    return TRUE;
}
