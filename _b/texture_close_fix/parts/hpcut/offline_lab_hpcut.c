// offline_lab_hpcut : REFramework plugin part (reframework\plugins). The custom quest 107001 (Omega 10 stars) cuts the hunter's maximum health
// like 630007 does. Works in the memory of the running beta exe; no game file is changed.
//
// app.MissionUtil.is1030PlayingDifficultyHighQuest (exe+0xad5f40) answers yes only while mission 554 (630007) runs. Its one caller is
// HunterBadConditions.cEx01.applyDamage, which takes the hard or the normal row of the health cut by it.
// The compare and the return after it (15 bytes at exe+0xad5f79) become a jump to hpcut_stub, which compares with 554 and 582 (107001).
// The no path behind it (exe+0xad5f88) used that same return, so it gets its own: xor eax,eax; add rsp,28; ret. 3 of its bytes are filler
// between this function and the next one.
// Runs only when that attack hits a hunter.
//
// Results: 1 changed now, 2 was already changed, 0 bytes differ (nothing written), -1 could not write, -2 not the beta exe (nothing read or written)
#include <windows.h>
#include <stdint.h>
#include <string.h>

#define BETA_IMAGE_SIZE 0x16c19000
#define FN 0xad5f40
#define FN_SIZE 0x50                // with the 4 filler bytes at the end
#define SITE 0xad5f79               // cmp dword [rax+38],22a; sete al; add rsp,28; ret; no: xor eax,eax; jmp exe+0xad5f83; int3 (3)
#define SITE_SIZE 22
static const unsigned char k_old[SITE_SIZE] = {0x81,0x78,0x38,0x2a,0x02,0x00,0x00,0x0f,0x94,0xc0,0x48,0x83,0xc4,0x28,0xc3,0x31,0xc0,0xeb,0xf7,0xcc,0xcc,0xcc};
static int g_result = -2;

void hpcut_stub(void);              // rax QuestData, not null
__asm__(
".intel_syntax noprefix\n"
".text\n.p2align 4\n.globl hpcut_stub\nhpcut_stub:\n"
"  mov eax, [rax+0x38]\n"                                                        // _MissionId (app.MissionIDList.ID)
"  cmp eax, 554\n  je 1f\n"                                                      // MISSION_630007
"  cmp eax, 582\n"                                                               // MISSION_107001
"1:\n  sete al\n  add rsp, 0x28\n  ret\n"
".att_syntax prefix\n");

static uint64_t hpcut_fnv(const unsigned char* p) {   // FNV-1a of the function, the bytes this plugin writes count as 0
    uint64_t h = 0xcbf29ce484222325ull;
    for (size_t i = 0; i < FN_SIZE; i++) h = (h ^ (i - (SITE - FN) < SITE_SIZE ? 0 : p[i])) * 0x100000001b3ull;
    return h;
}
#include "hash.h"

__declspec(dllexport) int hpcut_apply(unsigned char* base) {
    IMAGE_NT_HEADERS* nt = (IMAGE_NT_HEADERS*)(base + ((IMAGE_DOS_HEADER*)base)->e_lfanew);
    if (nt->OptionalHeader.SizeOfImage != BETA_IMAGE_SIZE) return -2;
    unsigned char *site = base + SITE, n[SITE_SIZE] = {0x48,0xb9,0,0,0,0,0,0,0,0,0xff,0xe1,0xcc,0xcc,0xcc,0x31,0xc0,0x48,0x83,0xc4,0x28,0xc3};   // mov rcx,stub; jmp rcx; no: ...
    void* to = (void*)hpcut_stub; DWORD old, tmp; HMODULE h;
    if (hpcut_fnv(base + FN) != H_FN) return 0;
    if (!memcmp(site, n, 2) && !memcmp(site + 10, n + 10, SITE_SIZE - 10)) return 2;
    if (memcmp(site, k_old, SITE_SIZE)) return 0;
    if (!GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS | GET_MODULE_HANDLE_EX_FLAG_PIN, to, &h)
        || !VirtualProtect(site, SITE_SIZE, PAGE_EXECUTE_READWRITE, &old)) return -1;
    memcpy(n + 2, &to, 8); memcpy(site, n, SITE_SIZE);
    VirtualProtect(site, SITE_SIZE, old, &tmp);
    FlushInstructionCache(GetCurrentProcess(), site, SITE_SIZE);
    return 1;
}

static const char* text(int r) {
    return r == 1 ? "changed" : r == 2 ? "already changed" : r == 0 ? "NOT changed: game code differs, nothing written"
         : r == -1 ? "NOT changed: could not write" : "NOT changed: not the beta exe, nothing written";
}

typedef struct { void* module; const void* version; void* const* functions; } InitParam;
__declspec(dllexport) unsigned char reframework_plugin_initialize(const InitParam* p) {
    if (p && p->functions && p->functions[11])
        ((void (*)(const char*, ...))p->functions[g_result > 0 ? 11 : 9])("[OfflineLabHpCut] result=%d %s", g_result, text(g_result));
    return 1;
}

BOOL WINAPI DllMain(HINSTANCE h, DWORD why, LPVOID r) {
    (void)r;
    if (why == DLL_PROCESS_ATTACH) {
        DisableThreadLibraryCalls(h);
        g_result = hpcut_apply((unsigned char*)GetModuleHandleW(0));
    }
    return TRUE;
}
