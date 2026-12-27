// offline_lab_f62.dll : REFramework plugin (reframework\plugins). Fixes F62 in the memory of the running beta exe; no game file is changed.
//
// The game keeps every open IDStorageFile in a table (exe+0x15feaca8). Open (exe+0x52c940) leaves exactly one reference, owned by the table.
// Close (exe+0xe6b2850) does Close + Release (exe+0xe6b28f0), and the table erase (exe+0xe6b2ca0) does Release again on freed memory.
// The game's own shutdown path (exe+0x8ad905) does Close + one Release, which is the correct order.
// Without mods only re_chunk_000.pak.sub_000.pak goes this way; REFramework's LooseTextureLoader sends every loose .tex through it.
// Fix: the first Release (3 bytes, ff 50 10) becomes a 3-byte nop, so the table erase does the only one. A second part (below) stops the
// second close call of a stream from closing a file that another thread has opened at the same address.
//
// Results: 1 fixed now, 2 was already fixed, 0 bytes differ (nothing written), -1 could not write, -2 not the beta exe (nothing read or written)
// Build: ../../build.ps1
#include <windows.h>
#include <stdint.h>
#include <string.h>

#define BETA_IMAGE_SIZE 0x16c19000
#define CLOSE_RVA 0xe6b28df
#define ERASE_RVA 0xe6b2ce5
#define CALL_OFF 17

static const unsigned char k_close[] = {0x48,0x8b,0x4e,0x28, 0x48,0x8b,0x01, 0xff,0x50,0x18, 0x48,0x8b,0x4e,0x28, 0x48,0x8b,0x01, 0xff,0x50,0x10,
                                        0x48,0x8d,0x0d,0xae,0x83,0x93,0x07, 0x48,0x89,0xf2, 0xe8,0x9e,0x03,0x00,0x00};
static const unsigned char k_erase[] = {0x48,0xc7,0x47,0x28,0,0,0,0, 0x48,0x8b,0x01, 0xff,0x50,0x10};
static int g_result = -2;

#ifndef F62_FIRST_ONLY
// Second part. The stream destructor (exe+0x61f3a0) calls close twice for one object and close leaves the old pointer in it. When another
// thread opens a file at the same address in between, the second call closes that other file. Fix: close takes the pointer out of the object.
//   exe+0xe6b287a  48 8b 06  mov rax,[rsi] | 48 85 c0  test rax,rax | 74 1a  je exit   ->   31 c0 90  xor eax,eax; nop | 48 87 06  xchg [rsi],rax | 66 90  nop
// The instruction boundaries stay the same (3, 3, 2 bytes): a thread stopped at exe+0xe6b287d or 0xe6b2880 during the change goes on with the
// pointer it already has in rax (the xchg then swaps two equal values).
// The null test is not needed: the table search that follows finds nothing for 0 and leaves by the same exit.
#define TAKE_RVA 0xe6b2878
static const unsigned char k_take_old[16] = {0x7d,0x01, 0x48,0x8b,0x06, 0x48,0x85,0xc0, 0x74,0x1a, 0x48,0x8b,0x0d,0x1f,0x84,0x93};
static const unsigned char k_take_new[16] = {0x7d,0x01, 0x31,0xc0,0x90, 0x48,0x87,0x06, 0x66,0x90, 0x48,0x8b,0x0d,0x1f,0x84,0x93};
#endif

__declspec(dllexport) int f62_apply(unsigned char* base) {
    IMAGE_NT_HEADERS* nt = (IMAGE_NT_HEADERS*)(base + ((IMAGE_DOS_HEADER*)base)->e_lfanew);
    if (nt->OptionalHeader.SizeOfImage != BETA_IMAGE_SIZE) return -2;
    unsigned char *c = base + CLOSE_RVA, *call = c + CALL_OFF, want[sizeof k_close];
    memcpy(want, k_close, sizeof want);
    want[CALL_OFF] = 0x0f; want[CALL_OFF + 1] = 0x1f; want[CALL_OFF + 2] = 0x00;
    if (memcmp(base + ERASE_RVA, k_erase, sizeof k_erase)) return 0;
#ifndef F62_FIRST_ONLY
    unsigned char* take = base + TAKE_RVA;                          // two aligned qwords
    if (!memcmp(c, want, sizeof want) && !memcmp(take, k_take_new, 16)) return 2;
    if (memcmp(take, k_take_old, 16)) return 0;
#endif
    if (!memcmp(c, want, sizeof want)) return 2;
    if (memcmp(c, k_close, sizeof k_close)) return 0;
    if (((uintptr_t)call & 7) > 5) return 0;                        // the 3 bytes must sit in one aligned qword (they do: exe+0xe6b28f0)
    DWORD old;
    if (!VirtualProtect(call, 3, PAGE_EXECUTE_READWRITE, &old)) return -1;
    volatile LONG64* q = (volatile LONG64*)((uintptr_t)call & ~(uintptr_t)7);
    int sh = (int)((uintptr_t)call & 7) * 8;
#ifndef F62_FIRST_ONLY
    // the second qword first: with only that one written the code still does what it did, so every state in between is valid
    LONG64 lo, hi; DWORD old2; memcpy(&lo, k_take_new, 8); memcpy(&hi, k_take_new + 8, 8);
    if (!VirtualProtect(take, 16, PAGE_EXECUTE_READWRITE, &old2)) { VirtualProtect(call, 3, old, &old); return -1; }
    InterlockedExchange64((volatile LONG64*)(take + 8), hi);
    InterlockedExchange64((volatile LONG64*)take, lo);
    FlushInstructionCache(GetCurrentProcess(), take, 16);
#endif
    InterlockedExchange64(q, (*q & ~(0xffffffLL << sh)) | (0x001f0fLL << sh));
    VirtualProtect(call, 3, old, &old);
    FlushInstructionCache(GetCurrentProcess(), call, 3);
    return memcmp(c, want, sizeof want) ? -1 : 1;
}

static const char* text(int r) {
    return r == 1 ? "fixed" : r == 2 ? "already fixed" : r == 0 ? "NOT fixed: game code differs, nothing written"
         : r == -1 ? "NOT fixed: could not write" : "NOT fixed: not the beta exe, nothing written";
}

// REFramework calls this once after start-up. One line goes to re2_framework_log.txt; no path or name is written.
// Must return true, or REFramework unloads the DLL and lists an error.
// functions[9..11] are log_error, log_warn, log_info in include/reframework/API.h (plugin version 1.17).
typedef struct { void* module; const void* version; void* const* functions; } InitParam;
__declspec(dllexport) unsigned char reframework_plugin_initialize(const InitParam* p) {
    if (p && p->functions && p->functions[11])
        ((void (*)(const char*, ...))p->functions[g_result > 0 ? 11 : 9])("[OfflineLabF62] result=%d %s", g_result, text(g_result));
    return 1;
}

BOOL WINAPI DllMain(HINSTANCE h, DWORD why, LPVOID r) {
    (void)r;
    if (why == DLL_PROCESS_ATTACH) {
        DisableThreadLibraryCalls(h);
        g_result = f62_apply((unsigned char*)GetModuleHandleW(0));
    }
    return TRUE;
}
