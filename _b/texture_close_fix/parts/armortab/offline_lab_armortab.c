// offline_lab_armortab : REFramework plugin part (reframework\plugins). "Select armor by series" always has its tabs and shows the rank of the pressed one.
// Works in the memory of the running beta exe; no game file is changed.
//
// app.GUI080001SeriesTab has the tabs low, high and master rank (CategoryList 0, 1, 3). In the beta changeCategory (exe+0x8e2fc70) throws its argument
// away and always takes master rank (low rank while the first story mission is the next one), and its two callers do not hand it a rank at all.
// Retail takes the rank of the tab, and hides the tabs until mission 52 (006010) is cleared. Players of the kit can own high and master rank armor without
// that mission, so here every save is treated like one that has it. The game itself switches the tabs of ranks without armor off.
//
// The question for mission 52, call checkMissionClearFlag -> mov eax,1 (5 bytes each):
//   exe+0x8e2fa83  init: the tabs are visible
//   exe+0x8e2f364  activateCallback: the screen opens with its tabs
//   exe+0x995b030  app.EquipUtil.getCurrentArmorStoryLv, only when no armor is worn. activateCallback is the one caller of it
//   exe+0xbc1184e  app.EquipUtil_Otomo.getCurrentArmorStoryLv, the same for the palico
// The rank:
//   exe+0x8e2f757  end of activateCallback (its tab is chosen already): the chosen number, ebx, goes to r8d. The two bytes this needs are gained by a
//                  short jump to the filler behind the function, where the jump to changeCategory now is.
//   exe+0x8e2fc54  end of callbackSelect (a tab is pressed): the chosen number, eax, goes to r8d. Three filler bytes behind the function are used.
//   exe+0x8e2fc7c  changeCategory: the 23 bytes that made up the rank take it from CategoryList, or 0 for a number outside of the list like retail.
// Hunter and palico use the same class. No new function, only code of the game that runs when that screen is made or used.
//
// Results: 1 changed now, 2 was already changed, 0 bytes differ (nothing written), -1 could not write, -2 not the beta exe (nothing read or written)
#include <windows.h>
#include <stdint.h>
#include <string.h>

#define BETA_IMAGE_SIZE 0x16c19000
static int g_result = -2;

typedef struct { uint32_t at, len; unsigned char o[40], n[40]; } armortab_site;
static const armortab_site armortab_sites[7] = {
    {0x8e2f364, 5, {0xe8,0xa7,0x6b,0x78,0xfc}, {0xb8,0x01,0x00,0x00,0x00}},
    {0x8e2f757, 40,
     {0x48,0x89,0xf9, 0x48,0x89,0xf2, 0x48,0x83,0xc4,0x28, 0x5b,0x5d,0x5f,0x5e,0x41,0x5c,0x41,0x5d,0x41,0x5e,0x41,0x5f, 0xe9,0xfe,0x04,0x00,0x00,
      0x44,0x89,0xcb,0xe9,0x1e,0xff,0xff,0xff, 0xcc,0xcc,0xcc,0xcc,0xcc},
     {0x41,0x89,0xd8, 0x48,0x89,0xf9, 0x48,0x89,0xf2, 0x48,0x83,0xc4,0x28, 0x5b,0x5d,0x5f,0x5e,0x41,0x5c,0x41,0x5d,0x41,0x5e,0x41,0x5f, 0xeb,0x08,     // mov r8d,ebx; ...; jmp +8
      0x44,0x89,0xcb,0xe9,0x1e,0xff,0xff,0xff, 0xe9,0xf1,0x04,0x00,0x00}},                                                                      // (8 bytes stay); jmp changeCategory
    {0x8e2fa83, 5, {0xe8,0x88,0x64,0x78,0xfc}, {0xb8,0x01,0x00,0x00,0x00}},
    {0x8e2fc54, 20,
     {0x48,0x89,0xf9, 0x48,0x89,0xf2, 0x48,0x83,0xc4,0x28, 0x5f,0x5e, 0xe9,0x0b,0x00,0x00,0x00, 0xcc,0xcc,0xcc},
     {0x41,0x89,0xc0, 0x48,0x89,0xf9, 0x48,0x89,0xf2, 0x48,0x83,0xc4,0x28, 0x5f,0x5e, 0xe9,0x08,0x00,0x00,0x00}},                                 // mov r8d,eax; ...
    {0x8e2fc7c, 23,
     {0x48,0x8b,0x15,0x2d,0xf3,0x03,0x0d, 0xe8,0xc8,0x63,0x78,0xfc, 0x31,0xc9, 0x83,0xf8,0x02, 0x0f,0x95,0xc1, 0x8d,0x04,0x49},
     {0x48,0x8b,0x57,0x68, 0x31,0xc0, 0x44,0x3b,0x42,0x18, 0x73,0x09, 0x48,0x8b,0x52,0x10, 0x42,0x8b,0x44,0x82,0x20, 0x66,0x90}},                   // mov rdx,[rdi+68]; xor eax,eax; cmp r8d,[rdx+18]; jae +9; mov rdx,[rdx+10]; mov eax,[rdx+r8*4+20]; nop
    {0x995b030, 5, {0xe8,0xdb,0xae,0xc5,0xfb}, {0xb8,0x01,0x00,0x00,0x00}},
    {0xbc1184e, 5, {0xe8,0xbd,0x46,0x9a,0xf9}, {0xb8,0x01,0x00,0x00,0x00}}};
static const uint32_t armortab_fn[3][2] = {{0x8e2f330, 0x9a0}, {0x995ae60, 0x1e0}, {0xbc117a0, 0xc4}};   // activateCallback to changeCategory; the two getCurrentArmorStoryLv

static uint64_t armortab_fnv(const unsigned char* base) {   // FNV-1a of the functions, the bytes this plugin writes count as 0
    uint64_t h = 0xcbf29ce484222325ull;
    for (int f = 0; f < 3; f++) for (uint32_t i = armortab_fn[f][0]; i < armortab_fn[f][0] + armortab_fn[f][1]; i++) {
        int mine = 0; for (int k = 0; k < 7; k++) mine |= i - armortab_sites[k].at < armortab_sites[k].len;
        h = (h ^ (mine ? 0 : base[i])) * 0x100000001b3ull;
    }
    return h;
}
#include "hash.h"

__declspec(dllexport) int armortab_apply(unsigned char* base) {
    IMAGE_NT_HEADERS* nt = (IMAGE_NT_HEADERS*)(base + ((IMAGE_DOS_HEADER*)base)->e_lfanew);
    if (nt->OptionalHeader.SizeOfImage != BETA_IMAGE_SIZE) return -2;
    DWORD old[3], tmp; int was = 0, is = 0, open = 0;
    if (armortab_fnv(base) != H_FN) return 0;
    for (int k = 0; k < 7; k++) {
        const armortab_site* s = &armortab_sites[k];
        was += !memcmp(base + s->at, s->o, s->len); is += !memcmp(base + s->at, s->n, s->len);
    }
    if (is == 7) return 2;
    if (was != 7) return 0;
    while (open < 3 && VirtualProtect(base + armortab_fn[open][0], armortab_fn[open][1], PAGE_EXECUTE_READWRITE, &old[open])) open++;
    if (open == 3) for (int k = 0; k < 7; k++) memcpy(base + armortab_sites[k].at, armortab_sites[k].n, armortab_sites[k].len);   // all or nothing
    for (int f = 0; f < open; f++) {
        VirtualProtect(base + armortab_fn[f][0], armortab_fn[f][1], old[f], &tmp);
        FlushInstructionCache(GetCurrentProcess(), base + armortab_fn[f][0], armortab_fn[f][1]);
    }
    return open == 3 ? 1 : -1;
}

static const char* text(int r) {
    return r == 1 ? "changed" : r == 2 ? "already changed" : r == 0 ? "NOT changed: game code differs, nothing written"
         : r == -1 ? "NOT changed: could not write" : "NOT changed: not the beta exe, nothing written";
}

typedef struct { void* module; const void* version; void* const* functions; } InitParam;
__declspec(dllexport) unsigned char reframework_plugin_initialize(const InitParam* p) {
    if (p && p->functions && p->functions[11])
        ((void (*)(const char*, ...))p->functions[g_result > 0 ? 11 : 9])("[OfflineLabArmorTab] result=%d %s", g_result, text(g_result));
    return 1;
}

BOOL WINAPI DllMain(HINSTANCE h, DWORD why, LPVOID r) {
    (void)r;
    if (why == DLL_PROCESS_ATTACH) {
        DisableThreadLibraryCalls(h);
        g_result = armortab_apply((unsigned char*)GetModuleHandleW(0));
    }
    return TRUE;
}
