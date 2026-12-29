// offline_lab_hubmeal : REFramework plugin part (reframework\plugins). The canteen of the grand hub can be used, like in retail.
// Works in the memory of the running beta exe; no game file is changed.
//
// 1. The chair. app.Gm256.doStartEnd (exe+0x79e99c0) is the same in both games up to here: in the beta it then asks for the number 0x657, GM256_000_00, and
//    turns that chair off (changeStateApp TO_DISABLE). Retail has no such lines. exe+0x79e9a07 jne -> jmp leaves them out: the canteen chair goes the way the
//    chairs GM256_001_00 and GM256_002_00 always went.
// 2. The scene. app.FacilityDining.executeLobby (exe+0xa2f03a0) asks the option EVENT_SKIP; at 0 it gives the effect of the meal and closes the menu without
//    the scene. The kit can be installed without the files of the scene, so the question becomes "option on, and is the scene there": 2040 (evc2040). The table that is asked is filled from the installed lists when the game starts.
// 3. The wait. app.FacilityDining.update (exe+0x2b6ea0) makes the screen dark and waits until the scene can be played, without an end. When the scene of
//    executeLobby is not ready after 30 seconds (a frame counts 250 ms at most), the waiting action is taken away and the game's own executeLobby is called
//    again with the answer "no scene": effect of the meal, menu closed, screen bright. The menu that closes unloads the scene, as always. Meals of camps and
//    villages wait like before. Until then nothing is changed: exe+0x2b6faa asks the same two questions as the game's own code, and only runs while a meal waits.
//    The load that is given up must not ask for "ready" any more (LoadWorkTimeline+0x29): the flag that holds it back is gone when the scene is unloaded,
//    and the request would take the place of the unload.
// 4. Scene 2041. It is the scene of dish 10, which the kit neither carries nor offers. While the story flag 1125 (0x380) is off the game also asks for its files
//    (requestLoadMealEventLobby, exe+0xa2ef250) and waits for them at every meal (isDemoPlayable, exe+0x2b7180). Both places where "flag off" and "number not
//    in the table" meet, exe+0xa2ef4df and exe+0x2b72a0, now go the way the game goes with the flag on. With the flag on they are never reached. Dish 10 itself
//    always gets its effect without the scene, because the files of the scene are not loaded any more.
// All or none: a chair without the others could start a scene that is not there or wait for ever.
// It needs the meal's menu in the kit: without it the chair would open a menu whose files are missing.
//
// Results: 1 changed now, 2 was already changed, 0 bytes differ (nothing written), -1 could not write, -2 not the beta exe (nothing read or written)
#include <windows.h>
#include <stdint.h>
#include <string.h>

#define BETA_IMAGE_SIZE 0x16c19000
#define H_FN 0xf8d31a903fec2d28ull  // FNV-1a of the five functions, the bytes this plugin writes count as 0
enum { HM_CHAIR = 0x79e9a07,         // 75 3a jne +0x3a -> eb 3a jmp +0x3a
       HM_ASK = 0xa2f041e, HM_ASK_SIZE = 21,   // mov rcx,rdi; mov edx,191; call getOptionValue; test eax,eax; je exe+0xa2f04b5
       HM_WAIT = 0x2b6faa, HM_WAIT_SIZE = 32,     // cmp qword [rsi+20],0; je exe+0x2b6ef3; mov rcx,rdi; mov edx,1; call isMenuEnableFlow; test al,al; jne exe+0x2b6ef3
       HM_READY = 0x2b72a0, HM_LOAD = 0xa2ef4df, HM_MR = 7,   // mov rdx,[DemoMediator] (then: is 2041 loaded); mov rax,[rsi+80] (then: load 2041)
       HM_LIMIT = 30000, HM_FRAME = 250 };
static const uint32_t hubmeal_fn[5][2] = {{0x79e99c0, 0x8b}, {0xa2f03a0, 0x1b1}, {0x2b6ea0, 0x2d1}, {0x2b7180, 0x166}, {0xa2ef250, 0x3c8}};   // doStartEnd, executeLobby, update, isDemoPlayable, requestLoadMealEventLobby
static const unsigned char hubmeal_ask[HM_ASK_SIZE] = {0x48,0x89,0xf9,0xba,0x91,0x01,0x00,0x00,0xe8,0x25,0x7e,0xff,0xfa,0x85,0xc0,0x0f,0x84,0x82,0x00,0x00,0x00};
static const unsigned char hubmeal_old[HM_WAIT_SIZE] = {0x48,0x83,0x7e,0x20,0x00,0x0f,0x84,0x3e,0xff,0xff,0xff,0x48,0x89,0xf9,0xba,0x01,0x00,0x00,0x00,0xe8,0xde,0x2d,0xf5,0xff,0x84,0xc0,0x0f,0x85,0x29,0xff,0xff,0xff};
static const unsigned char hubmeal_mr[2][2][HM_MR] = {   // before, after
    {{0x48,0x8b,0x15,0x11,0xa9,0xba,0x15}, {0xb1,0x01,0xeb,0x18,0x90,0x90,0x90}},      // mov cl,1; jmp exe+0x2b72bc
    {{0x48,0x8b,0x86,0x80,0x00,0x00,0x00}, {0xe9,0x0f,0x01,0x00,0x00,0x90,0x90}}};    // jmp exe+0xa2ef5f3
static int g_result = -2;
static unsigned char* hubmeal_base;
static void *hubmeal_skip, *hubmeal_act; static ULONGLONG hubmeal_last; static unsigned hubmeal_ms;   // the call that must answer "no scene"; the wait that is counted
static void (*hubmeal_log)(const char*, ...);

void hubmeal_stub(void);            // rdi context, rbx what the scene is given: +0x18 the dish
__asm__(
".intel_syntax noprefix\n"
".text\n.p2align 4\n.globl hubmeal_stub\nhubmeal_stub:\n"
"  mov rcx, rdi\n"
"  mov edx, [rbx+0x18]\n"
"  jmp hubmeal_answer\n"
".att_syntax prefix\n");

__attribute__((used)) int hubmeal_answer(void* ctx, int dish) {
    if (ctx == hubmeal_skip || dish == 10) return 0;
    int on = ((int (*)(void*, int))(hubmeal_base + 0x52e8250))(ctx, 0x191);        // app.OptionUtil.getOptionValue(EVENT_SKIP)
    unsigned char* mgr = *(unsigned char**)(hubmeal_base + 0x15f29ed8);            // ace.EventResourceManager
    if (!on || !mgr || !*(void**)(mgr + 0x68)) return 0;
    return ((void* (*)(void*, void*, int))(hubmeal_base + 0x5f4ce40))(ctx, mgr, 2040) ? on : 0;   // getDynamicResourceData
}

#define HM_P(o, off) (*(unsigned char* volatile*)((unsigned char*)(o) + (off)))
static void hubmeal_watch(void* ctx, unsigned char* self) {
    unsigned char *b = hubmeal_base, *act = HM_P(self, 0x58), *what = 0, *med = HM_P(b, 0x15e61bb8);   // _MealEventAction, app.DemoMediator
    if (act && *(int*)(act + 0x10) == 1) what = HM_P(act, 0x18);
    if (!what || HM_P(HM_P(what, 0), 0) != HM_P(b, 0x15dd5090) || HM_P(what, 0x10) != self) { hubmeal_act = 0; return; }   // only what executeLobby made
    ULONGLONG now = GetTickCount64(), d = now - hubmeal_last; hubmeal_last = now;
    if (act != hubmeal_act) { hubmeal_act = act; hubmeal_ms = 0; return; }
    if ((hubmeal_ms += d < HM_FRAME ? (unsigned)d : HM_FRAME) < HM_LIMIT) return;
    int dish = *(int*)(what + 0x18), item = *(int*)(self + 0x98); hubmeal_act = 0;
    for (int i = 0; med && i < 2; i++) {                                                 // _LobbyEventParam, _LobbyEventParam_MR
        unsigned char *par = HM_P(self, 0x78 + 8 * i), *work = par ? ((void* (*)(void*, void*, void*))(b + 0x5f26aa0))(ctx, med, par) : 0;   // getLoadWork
        if (work && !*(int*)(work + 0x1c)) work[0x29] = 0;                               // still loading
    }
    if (*(int*)(self + 8) < 0) HM_P(self, 0x58) = 0;                                     // like the game takes an action away
    else if ((act = InterlockedExchangePointer((void* volatile*)(self + 0x58), 0))) ((void (*)(void*))(b + 0x53986e0))(act);
    hubmeal_skip = ctx; ((void (*)(void*, void*, int, int))(b + 0xa2f03a0))(ctx, self, dish, item); hubmeal_skip = 0;
    if (hubmeal_log) hubmeal_log("[OfflineLabHubMeal] the scene was not ready after %d s, meal without it", HM_LIMIT / 1000);
}
__attribute__((used)) int hubmeal_wait(void* ctx, unsigned char* self) {                 // 1: go on to requestStop, like the code it replaces
    hubmeal_watch(ctx, self);
    return HM_P(self, 0x20) && !((unsigned char (*)(void*, int))(hubmeal_base + 0x209da0))(ctx, 1);
}

__declspec(dllexport) int hubmeal_apply(unsigned char* base) {
    IMAGE_NT_HEADERS* nt = (IMAGE_NT_HEADERS*)(base + ((IMAGE_DOS_HEADER*)base)->e_lfanew);
    if (nt->OptionalHeader.SizeOfImage != BETA_IMAGE_SIZE) return -2;
    unsigned char *chair = base + HM_CHAIR, *ask = base + HM_ASK, *wait = base + HM_WAIT, *mr[2] = {base + HM_READY, base + HM_LOAD}; void *to = (void*)hubmeal_stub, *tw = (void*)hubmeal_wait; DWORD o1, o2, o3, o4[2], tmp; HMODULE h; uint64_t v = 0xcbf29ce484222325ull;
    unsigned char n[HM_ASK_SIZE] = {0x48,0xb8,0,0,0,0,0,0,0,0,0xff,0xd0,0x85,0xc0,0x0f,0x84,0x83,0,0,0,0x90};   // mov rax,stub; call rax; test eax,eax; je exe+0xa2f04b5; nop
    unsigned char w[HM_WAIT_SIZE] = {0x48,0x89,0xf9,0x48,0x89,0xf2,0x48,0xb8,0,0,0,0,0,0,0,0,0xff,0xd0,0x84,0xc0,0x0f,0x84,0x2f,0xff,0xff,0xff,0x90,0x90,0x90,0x90,0x90,0x90};   // mov rcx,rdi; mov rdx,rsi; mov rax,hubmeal_wait; call rax; test al,al; je exe+0x2b6ef3
    for (int f = 0; f < 5; f++) for (uint32_t i = hubmeal_fn[f][0]; i < hubmeal_fn[f][0] + hubmeal_fn[f][1]; i++)
        v = (v ^ (i == HM_CHAIR || i - HM_ASK < HM_ASK_SIZE || i - HM_WAIT < HM_WAIT_SIZE || i - HM_READY < HM_MR || i - HM_LOAD < HM_MR ? 0 : base[i])) * 0x100000001b3ull;
    if (v != H_FN) return 0;
    if (*chair == 0xeb && !memcmp(ask, n, 2) && !memcmp(ask + 10, n + 10, HM_ASK_SIZE - 10)
        && !memcmp(wait, w, 8) && !memcmp(wait + 16, w + 16, HM_WAIT_SIZE - 16) && !memcmp(mr[0], hubmeal_mr[0][1], HM_MR) && !memcmp(mr[1], hubmeal_mr[1][1], HM_MR)) return 2;
    if (*chair != 0x75 || memcmp(ask, hubmeal_ask, HM_ASK_SIZE) || memcmp(wait, hubmeal_old, HM_WAIT_SIZE)
        || memcmp(mr[0], hubmeal_mr[0][0], HM_MR) || memcmp(mr[1], hubmeal_mr[1][0], HM_MR)) return 0;
    if (!GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS | GET_MODULE_HANDLE_EX_FLAG_PIN, to, &h) || !VirtualProtect(ask, HM_ASK_SIZE, PAGE_EXECUTE_READWRITE, &o1)) return -1;
    if (!VirtualProtect(chair, 1, PAGE_EXECUTE_READWRITE, &o2)) { VirtualProtect(ask, HM_ASK_SIZE, o1, &tmp); return -1; }
    if (!VirtualProtect(wait, HM_WAIT_SIZE, PAGE_EXECUTE_READWRITE, &o3)) { VirtualProtect(chair, 1, o2, &tmp); VirtualProtect(ask, HM_ASK_SIZE, o1, &tmp); return -1; }
    for (int i = 0; i < 2; i++) if (!VirtualProtect(mr[i], HM_MR, PAGE_EXECUTE_READWRITE, &o4[i])) {
        if (i) VirtualProtect(mr[0], HM_MR, o4[0], &tmp);
        VirtualProtect(wait, HM_WAIT_SIZE, o3, &tmp); VirtualProtect(chair, 1, o2, &tmp); VirtualProtect(ask, HM_ASK_SIZE, o1, &tmp); return -1; }
    hubmeal_base = base; memcpy(n + 2, &to, 8); memcpy(ask, n, HM_ASK_SIZE); memcpy(w + 8, &tw, 8); memcpy(wait, w, HM_WAIT_SIZE); *chair = 0xeb;
    for (int i = 1; i >= 0; i--) { memcpy(mr[i], hubmeal_mr[i][1], HM_MR); VirtualProtect(mr[i], HM_MR, o4[i], &tmp); FlushInstructionCache(GetCurrentProcess(), mr[i], HM_MR); }
    VirtualProtect(wait, HM_WAIT_SIZE, o3, &tmp); VirtualProtect(chair, 1, o2, &tmp); VirtualProtect(ask, HM_ASK_SIZE, o1, &tmp);
    FlushInstructionCache(GetCurrentProcess(), ask, HM_ASK_SIZE); FlushInstructionCache(GetCurrentProcess(), chair, 1);
    FlushInstructionCache(GetCurrentProcess(), wait, HM_WAIT_SIZE);
    return 1;
}

static const char* text(int r) {
    return r == 1 ? "changed" : r == 2 ? "already changed" : r == 0 ? "NOT changed: game code differs, nothing written"
         : r == -1 ? "NOT changed: could not write" : "NOT changed: not the beta exe, nothing written";
}

typedef struct { void* module; const void* version; void* const* functions; } InitParam;
__declspec(dllexport) unsigned char reframework_plugin_initialize(const InitParam* p) {
    if (p && p->functions) hubmeal_log = (void (*)(const char*, ...))p->functions[9];
    if (p && p->functions && p->functions[11])
        ((void (*)(const char*, ...))p->functions[g_result > 0 ? 11 : 9])("[OfflineLabHubMeal] result=%d %s", g_result, text(g_result));
    return 1;
}

BOOL WINAPI DllMain(HINSTANCE h, DWORD why, LPVOID r) {
    (void)r;
    if (why == DLL_PROCESS_ATTACH) {
        DisableThreadLibraryCalls(h);
        g_result = hubmeal_apply((unsigned char*)GetModuleHandleW(0));
    }
    return TRUE;
}
