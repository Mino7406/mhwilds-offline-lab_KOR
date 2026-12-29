// offline_lab_heroproof : REFramework plugin part (reframework\plugins). "Proof of a Hero" (104008) follows the rules of the retail quest 109005.
// Works in the memory of the running beta exe; no game file is changed.
//
// The game ties four rules to mission numbers that mean other quests in the kit:
//   exe+0x43d094   cEnemyStockAttackHit.applyPreCalcAttack: damage that a monster that is not fighting does is cut (109005)
//   exe+0x90cf5b   cEnemyApplyDamageEntity.isLimit: a monster may die from the attack of a boss (109005)
//   exe+0xdb34c80  SpeechConditions.cCheckQuestUnique.doEvaluate, exe+0xdb34d60 isUnique: speech for "Proof of a Hero" (109005)
//   exe+0xdc24350  MissionUtil.isGoEmEraseShortQuest: dead monsters and cut tails go away early (109000 to 109005)
// The kit's 109000 to 109005 were made from 650003, 640010, 650001, 630011, 650000 and 650004, which follow none of them, and "Proof of a Hero" is 104008.
// So the numbers in the code change: 579 becomes 108, and the range 574..579 becomes 108 alone. Seven numbers, no new code.
//
// Results: 1 changed now, 2 was already changed, 0 bytes differ (nothing written), -1 could not write, -2 not the beta exe (nothing read or written)
#include <windows.h>
#include <stdint.h>
#include <string.h>

#define BETA_IMAGE_SIZE 0x16c19000
static int g_result = -2;
#include "hash.h"
static const uint32_t heroproof_fn[4][2] = {{0x43cc00, 0xba5}, {0x90ca00, 0x79f}, {0xdb34c80, 0x100}, {0xdc24350, 0x4b}};

__declspec(dllexport) int heroproof_apply(unsigned char* base) {
    IMAGE_NT_HEADERS* nt = (IMAGE_NT_HEADERS*)(base + ((IMAGE_DOS_HEADER*)base)->e_lfanew);
    if (nt->OptionalHeader.SizeOfImage != BETA_IMAGE_SIZE) return -2;
    DWORD old[4], tmp; int was = 0, is = 0, open = 0; uint64_t h = 0xcbf29ce484222325ull;
    for (int f = 0; f < 4; f++) for (uint32_t i = heroproof_fn[f][0]; i < heroproof_fn[f][0] + heroproof_fn[f][1]; i++) {
        int mine = 0; for (int k = 0; k < 7; k++) mine |= i - heroproof_sites[k].at < heroproof_sites[k].len;
        h = (h ^ (mine ? 0 : base[i])) * 0x100000001b3ull;
    }
    if (h != H_FN) return 0;
    for (int k = 0; k < 7; k++) {
        was += !memcmp(base + heroproof_sites[k].at, &heroproof_sites[k].o, heroproof_sites[k].len);
        is += !memcmp(base + heroproof_sites[k].at, &heroproof_sites[k].n, heroproof_sites[k].len);
    }
    if (is == 7) return 2;
    if (was != 7) return 0;
    while (open < 4 && VirtualProtect(base + heroproof_fn[open][0], heroproof_fn[open][1], PAGE_EXECUTE_READWRITE, &old[open])) open++;
    if (open == 4) for (int k = 0; k < 7; k++) memcpy(base + heroproof_sites[k].at, &heroproof_sites[k].n, heroproof_sites[k].len);   // all or nothing
    for (int f = 0; f < open; f++) {
        VirtualProtect(base + heroproof_fn[f][0], heroproof_fn[f][1], old[f], &tmp);
        FlushInstructionCache(GetCurrentProcess(), base + heroproof_fn[f][0], heroproof_fn[f][1]);
    }
    return open == 4 ? 1 : -1;
}

static const char* text(int r) {
    return r == 1 ? "changed" : r == 2 ? "already changed" : r == 0 ? "NOT changed: game code differs, nothing written"
         : r == -1 ? "NOT changed: could not write" : "NOT changed: not the beta exe, nothing written";
}

typedef struct { void* module; const void* version; void* const* functions; } InitParam;
__declspec(dllexport) unsigned char reframework_plugin_initialize(const InitParam* p) {
    if (p && p->functions && p->functions[11])
        ((void (*)(const char*, ...))p->functions[g_result > 0 ? 11 : 9])("[OfflineLabHeroProof] result=%d %s", g_result, text(g_result));
    return 1;
}

BOOL WINAPI DllMain(HINSTANCE h, DWORD why, LPVOID r) {
    (void)r;
    if (why == DLL_PROCESS_ATTACH) {
        DisableThreadLibraryCalls(h);
        g_result = heroproof_apply((unsigned char*)GetModuleHandleW(0));
    }
    return TRUE;
}
