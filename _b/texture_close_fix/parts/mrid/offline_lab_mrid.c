// offline_lab_mrid : REFramework plugin part (reframework\plugins). F105: the beta takes em0166, em1165, em5010 and em5011 for master rank monsters.
// Works in the memory of the running beta exe; no game file is changed.
//
// app.EnemyUtil.isMREmID (exe+0xa8c280) answers yes for every monster whose ID_BIT number is 159 or more. The four have 208 to 211. The retail game
// has no such question and does for them what the beta does after a no. The last 37 bytes (exe+0xa8c2ba) become:
//   mov esi,[rsp+20]; mov eax,esi; and al,fc; cmp eax,d0; je no; cmp esi,9f; setge sil; end: mov eax,esi; add rsp,30; pop rsi; ret; no: xor esi,esi; jmp end
// Every other number gets the answer it had. The room comes from the stack cookie check of this function. The jumps of the first part still fit.
//
// Results: 1 changed now, 2 was already changed, 0 bytes differ (nothing written), -1 could not write, -2 not the beta exe (nothing read or written)
#include <windows.h>
#include <string.h>
#include "bytes.h"

#define BETA_IMAGE_SIZE 0x16c19000
static int g_result = -2;

__declspec(dllexport) int mrid_apply(unsigned char* base) {
    IMAGE_NT_HEADERS* nt = (IMAGE_NT_HEADERS*)(base + ((IMAGE_DOS_HEADER*)base)->e_lfanew);
    if (nt->OptionalHeader.SizeOfImage != BETA_IMAGE_SIZE) return -2;
    unsigned char* p = base + MRID_RVA; DWORD old, tmp;
    if (memcmp(p, k_mrid_old, MRID_AT)) return 0;
    if (!memcmp(p + MRID_AT, k_mrid_new, sizeof k_mrid_new)) return 2;
    if (memcmp(p + MRID_AT, k_mrid_old + MRID_AT, sizeof k_mrid_new)) return 0;
    if (!VirtualProtect(p + MRID_AT, sizeof k_mrid_new, PAGE_EXECUTE_READWRITE, &old)) return -1;
    memcpy(p + MRID_AT, k_mrid_new, sizeof k_mrid_new);
    VirtualProtect(p + MRID_AT, sizeof k_mrid_new, old, &tmp);
    FlushInstructionCache(GetCurrentProcess(), p + MRID_AT, sizeof k_mrid_new);
    return 1;
}

static const char* text(int r) {
    return r == 1 ? "changed" : r == 2 ? "already changed" : r == 0 ? "NOT changed: game code differs, nothing written"
         : r == -1 ? "NOT changed: could not write" : "NOT changed: not the beta exe, nothing written";
}

typedef struct { void* module; const void* version; void* const* functions; } InitParam;
__declspec(dllexport) unsigned char reframework_plugin_initialize(const InitParam* p) {
    if (p && p->functions && p->functions[11])
        ((void (*)(const char*, ...))p->functions[g_result > 0 ? 11 : 9])("[OfflineLabMrId] result=%d %s", g_result, text(g_result));
    return 1;
}

BOOL WINAPI DllMain(HINSTANCE h, DWORD why, LPVOID r) {
    (void)r;
    if (why == DLL_PROCESS_ATTACH) {
        DisableThreadLibraryCalls(h);
        g_result = mrid_apply((unsigned char*)GetModuleHandleW(0));
    }
    return TRUE;
}
