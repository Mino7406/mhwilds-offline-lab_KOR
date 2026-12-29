// offline_lab_emhealth : REFramework plugin part (reframework\plugins). In the six new quests a monster that is hit only by monsters loses health
// like in the retail game. Works in the memory of the running beta exe; no game file is changed.
//
// app.cEnemyApplyDamageEntity.subHealth, the hit came only from monsters:
//   retail : the health does not go below _MinHealthRateByEm 40 % of the maximum, 10 % when the reward rank is 9 or 10 (_MinHealthRateByEmHighRank);
//            a monster that is already lower loses nothing
//   beta   : all damage from monsters since the monster appeared may not be more than _DamageMaxRate 40 % of the maximum, the health may go to 1
// Only while the running quest is 110018, 110019, 107002, 630007, 107001 or 104008. In every other quest and outside of quests the beta's own code runs on unchanged.
// One jump of 5 bytes at exe+0x90d942 (inside one aligned qword) to a small page next to the exe, from there to emhealth_stub.
//
// Results: 1 changed now, 2 was already changed, 0 bytes differ (nothing written), -1 could not write, -2 not the beta exe (nothing read or written)
#include <windows.h>
#include <stdint.h>
#include <string.h>

#define BETA_IMAGE_SIZE 0x16c19000
#define FN 0x90d760                 // subHealth
#define FN_SIZE 0x27e
#define SITE 0x90d942               // mov rax,[rdi+0xa0], first instruction after the maximum health is in xmm0
#define QUEST 0x90cf15              // isLimit: how the game itself asks for the running quest
#define QUEST_SIZE 0x46             // up to the place parts/heroproof writes to
#define RATE 0x550d450              // cEnemyContext.get_DifficultyRate
#define RATE_SIZE 0x4a
static const unsigned char k_old[5] = {0x48,0x8b,0x87,0xa0,0x00};
static int g_result = -2;

__attribute__((used)) static void *g_slot, *g_plain, *g_floor, *g_back, *g_rate;
__attribute__((used)) static const double g_low = 40.0 / 100.0, g_high = 10.0 / 100.0;
void emhealth_stub(void);
// rdi entity, rsi thread context, xmm0 maximum health, xmm6 damage, ebx health before (float bits), bpl isLimit
__asm__(
".intel_syntax noprefix\n"
".text\n.p2align 4\n.globl emhealth_stub\nemhealth_stub:\n"
"  mov rax, [rip+g_slot]\n  mov rax, [rax]\n  test rax, rax\n  jz 9f\n"          // app.MissionManager
"  mov rax, [rax+0x180]\n  test rax, rax\n  jz 9f\n"                              // _QuestDirector
"  cmp qword ptr [rax+0x50], 0\n  je 9f\n"                                        // _CurFlow: no quest is running
"  mov rax, [rax+0x30]\n  test rax, rax\n  jz 9f\n"                               // _QuestData
"  mov eax, [rax+0x38]\n"                                                         // _MissionId (app.MissionIDList.ID)
"  cmp eax, 448\n  je 1f\n  cmp eax, 449\n  je 1f\n"                              // MISSION_110018, MISSION_110019
"  cmp eax, 582\n  je 1f\n"                                                      // MISSION_107001 (custom, Omega 10 stars)
"  cmp eax, 108\n  je 1f\n"                                                      // MISSION_104008 (Proof of a Hero)
"  cmp eax, 583\n  je 1f\n  cmp eax, 554\n  jne 9f\n"                             // MISSION_107002, MISSION_630007
"1:\n  mov rax, [rdi+0xc0]\n  mov rax, [rax+0x68]\n  mov rdx, [rax+0x40]\n"       // cEnemyContext
"  cmp byte ptr [rdx+0x3d8], 0\n  je 2f\n"                                        // NotDecHealthRate of 1 % or more takes the place of the floor
"  mov eax, 0x3f800000\n  vmovd xmm1, eax\n  vmovss xmm2, dword ptr [rdx+0x3dc]\n  vucomiss xmm2, xmm1\n  jb 2f\n"
"  jmp qword ptr [rip+g_plain]\n"
"2:\n  vmovaps xmm7, xmm0\n  mov rax, [rdx+0x368]\n  test rax, rax\n  jnz 3f\n"   // _DifficultyRate, there since the health was set up
"  mov rcx, rsi\n  call qword ptr [rip+g_rate]\n"
"3:\n  mov rax, [rax+0x10]\n  test rax, rax\n  jz 4f\n  mov eax, [rax+0x10]\n"    // _RewardRank, EM_REWARD_RANK_Fixed
"  cmp eax, 0x77ce2f00\n  je 5f\n  cmp eax, 0x367c8780\n  je 5f\n"                // REWARD_RANK_09, REWARD_RANK_10
"4:\n  vmovsd xmm1, qword ptr [rip+g_low]\n  jmp 6f\n"
"5:\n  vmovsd xmm1, qword ptr [rip+g_high]\n"
"6:\n  vcvtss2sd xmm0, xmm7, xmm7\n  vmulsd xmm0, xmm1, xmm0\n  vcvtsd2ss xmm0, xmm0, xmm0\n"
"  vmovd xmm1, ebx\n  vminss xmm0, xmm0, xmm1\n"
"  mov rax, [rdi+0xc0]\n  mov rax, [rax+0x68]\n  mov rax, [rax+0x40]\n"
"  jmp qword ptr [rip+g_floor]\n"                                                 // health = max(floor, before - damage) if isLimit
"9:\n  mov rax, [rdi+0xa0]\n  jmp qword ptr [rip+g_back]\n"
".att_syntax prefix\n");

static uint64_t fnv(const unsigned char* p, size_t n, size_t skip) {   // skip: offset of the 5 bytes this plugin writes
    uint64_t h = 0xcbf29ce484222325ull;
    for (size_t i = 0; i < n; i++) h = (h ^ (i - skip < 5 ? 0 : p[i])) * 0x100000001b3ull;
    return h;
}
#include "hash.h"

static unsigned char* near_page(unsigned char* site) {                 // free page that a 32-bit jump reaches
    for (uintptr_t d = 0x10000; d < 0x7ff00000; d += 0x10000)
        for (int s = 0; s < 2; s++) {
            uintptr_t a = ((uintptr_t)site & ~(uintptr_t)0xffff) + (s ? d : (uintptr_t)0 - d); MEMORY_BASIC_INFORMATION m;
            if (!VirtualQuery((void*)a, &m, sizeof m) || m.State != MEM_FREE) continue;
            void* p = VirtualAlloc((void*)a, 0x1000, MEM_RESERVE | MEM_COMMIT, PAGE_READWRITE);
            if (p) return p;
        }
    return 0;
}

__declspec(dllexport) int emhealth_apply(unsigned char* base) {
    IMAGE_NT_HEADERS* nt = (IMAGE_NT_HEADERS*)(base + ((IMAGE_DOS_HEADER*)base)->e_lfanew);
    if (nt->OptionalHeader.SizeOfImage != BETA_IMAGE_SIZE) return -2;
    unsigned char* site = base + SITE;
    if (fnv(base + FN, FN_SIZE, SITE - FN) != H_FN || fnv(base + QUEST, QUEST_SIZE, ~(size_t)0 / 2) != H_QUEST || fnv(base + RATE, RATE_SIZE, ~(size_t)0 / 2) != H_RATE) return 0;
    if (site[0] == 0xe9 && site[5] == 0 && site[6] == 0) {
        unsigned char* t = site + 5 + *(int32_t*)(site + 1); MEMORY_BASIC_INFORMATION m; static const unsigned char j[6] = {0xff,0x25,0,0,0,0};
        return VirtualQuery(t, &m, sizeof m) && m.State == MEM_COMMIT && !memcmp(t, j, 6) ? 2 : 0;
    }
    if (memcmp(site, k_old, 5)) return 0;
    g_slot = base + QUEST + 7 + *(int32_t*)(base + QUEST + 3);
    g_plain = base + 0x90d7fe; g_floor = base + 0x90d81e; g_back = base + 0x90d949; g_rate = base + RATE;
    unsigned char* t = near_page(site); DWORD old, tmp; HMODULE h;
    if (!t) return -1;
    static const unsigned char j[6] = {0xff,0x25,0,0,0,0}; void* to = (void*)emhealth_stub;
    memcpy(t, j, 6); memcpy(t + 6, &to, 8);
    if (!VirtualProtect(t, 0x1000, PAGE_EXECUTE_READ, &tmp) || !GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS | GET_MODULE_HANDLE_EX_FLAG_PIN, to, &h)
        || !VirtualProtect(site, 7, PAGE_EXECUTE_READWRITE, &old)) { VirtualFree(t, 0, MEM_RELEASE); return -1; }
    volatile LONG64* q = (volatile LONG64*)(site - 2); LONG64 v = *q; int32_t rel = (int32_t)(t - (site + 5));
    ((unsigned char*)&v)[2] = 0xe9; memcpy((unsigned char*)&v + 3, &rel, 4);
    InterlockedExchange64(q, v);
    VirtualProtect(site, 7, old, &tmp);
    FlushInstructionCache(GetCurrentProcess(), site, 7);
    return 1;
}

static const char* text(int r) {
    return r == 1 ? "changed" : r == 2 ? "already changed" : r == 0 ? "NOT changed: game code differs, nothing written"
         : r == -1 ? "NOT changed: could not write" : "NOT changed: not the beta exe, nothing written";
}

typedef struct { void* module; const void* version; void* const* functions; } InitParam;
__declspec(dllexport) unsigned char reframework_plugin_initialize(const InitParam* p) {
    if (p && p->functions && p->functions[11])
        ((void (*)(const char*, ...))p->functions[g_result > 0 ? 11 : 9])("[OfflineLabEmHealth] result=%d %s", g_result, text(g_result));
    return 1;
}

BOOL WINAPI DllMain(HINSTANCE h, DWORD why, LPVOID r) {
    (void)r;
    if (why == DLL_PROCESS_ATTACH) {
        DisableThreadLibraryCalls(h);
        g_result = emhealth_apply((unsigned char*)GetModuleHandleW(0));
    }
    return TRUE;
}
