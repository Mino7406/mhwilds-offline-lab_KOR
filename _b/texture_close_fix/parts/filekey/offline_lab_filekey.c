// offline_lab_filekey : REFramework plugin part (reframework\plugins), F86. A new file object of a loose texture starts without somebody else's file.
// Works in the memory of the running beta exe; no game file is changed.
//
// A loose .tex gets a file object of 0x808 bytes (key into the table of open files, then the path) from exe+0x51d8d90, which does not clear the block.
// The constructor (exe+0xe6b2e30) empties the path but leaves the key as it was, and open (exe+0x52c940) looks that key up before it opens anything.
// When the leftover equals the key of an open file, the texture is bound to that file, reads the wrong bytes, and closing it closes the other file.
// Seen in a full dump of the beta (2026-12-27, 110019, loading for ever): a loose texture had been bound to re_chunk_000.pak.sub_000.pak. It read
// that pak at offset 0x70 and then closed it. The pak's reads on their way failed with 0x80070006, and 25 textures were never loaded.
//   exe+0xe6b2e39  66 c7 41 08 00 00  mov word [rcx+8],0   ->   0f 57 c0  xorps xmm0,xmm0 | 0f 11 01  movups [rcx],xmm0
// This clears the key and the first four characters of the path. xmm0 is free: the function takes one pointer and has just started, and on its other
// way it calls into Windows. The six bytes are inside one aligned qword, so a thread sees the old or the new code. Nothing runs more often than before.
//
// Results: 1 changed now, 2 was already changed, 0 bytes differ (nothing written), -1 could not write, -2 not the beta exe (nothing read or written)
#include <windows.h>
#include <stdint.h>
#include <string.h>

#define BETA_IMAGE_SIZE 0x16c19000
#define FN 0xe6b2e30
#define FN_SIZE 0xd3
#define SITE 0xe6b2e39
#define SITE_SIZE 6
static const unsigned char k_old[6] = {0x66,0xc7,0x41,0x08,0x00,0x00}, k_new[6] = {0x0f,0x57,0xc0,0x0f,0x11,0x01};
static int g_result = -2;

static uint64_t key_fnv(const unsigned char* p) {   // FNV-1a of the function, the bytes this plugin writes count as 0
    uint64_t h = 0xcbf29ce484222325ull;
    for (size_t i = 0; i < FN_SIZE; i++) h = (h ^ (i - (SITE - FN) < SITE_SIZE ? 0 : p[i])) * 0x100000001b3ull;
    return h;
}
#include "hash.h"

__declspec(dllexport) int filekey_apply(unsigned char* base) {
    IMAGE_NT_HEADERS* nt = (IMAGE_NT_HEADERS*)(base + ((IMAGE_DOS_HEADER*)base)->e_lfanew);
    if (nt->OptionalHeader.SizeOfImage != BETA_IMAGE_SIZE) return -2;
    unsigned char* site = base + SITE; DWORD old, tmp;
    if (key_fnv(base + FN) != H_FN) return 0;
    if (!memcmp(site, k_new, 6)) return 2;
    if (memcmp(site, k_old, 6)) return 0;
    if (!VirtualProtect(site, 6, PAGE_EXECUTE_READWRITE, &old)) return -1;
    volatile LONG64* q = (volatile LONG64*)(site - 1); LONG64 v = *q;     // exe+0xe6b2e38
    memcpy((unsigned char*)&v + 1, k_new, 6);
    InterlockedExchange64(q, v);
    VirtualProtect(site, 6, old, &tmp);
    FlushInstructionCache(GetCurrentProcess(), site, 6);
    return 1;
}

static const char* text(int r) {
    return r == 1 ? "changed" : r == 2 ? "already changed" : r == 0 ? "NOT changed: game code differs, nothing written"
         : r == -1 ? "NOT changed: could not write" : "NOT changed: not the beta exe, nothing written";
}

typedef struct { void* module; const void* version; void* const* functions; } InitParam;
__declspec(dllexport) unsigned char reframework_plugin_initialize(const InitParam* p) {
    if (p && p->functions && p->functions[11])
        ((void (*)(const char*, ...))p->functions[g_result > 0 ? 11 : 9])("[OfflineLabFileKey] result=%d %s", g_result, text(g_result));
    return 1;
}

BOOL WINAPI DllMain(HINSTANCE h, DWORD why, LPVOID r) {
    (void)r;
    if (why == DLL_PROCESS_ATTACH) {
        DisableThreadLibraryCalls(h);
        g_result = filekey_apply((unsigned char*)GetModuleHandleW(0));
    }
    return TRUE;
}
