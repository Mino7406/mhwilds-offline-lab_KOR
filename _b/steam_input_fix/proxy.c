// winmm.dll 대리 DLL (Steam Input 매니페스트 고정)
//
// 문제: 게임은 패드 입력을 Steam Input 으로만 받는데, 스팀은 버튼 정의(액션 매니페스트)를
//       본편(2246340) 설치 폴더에서만 찾는다. 본편이 안 깔린 PC 에서는 패드가 아예 안 먹는다.
// 해결: 게임이 스팀 API 를 초기화하면 바로 SetInputActionManifestFilePath 로
//       게임 폴더(베타)의 actionManifest\steam_input_manifest.vdf 를 지정한다.
//
// 왜 winmm 인가: steam_api64.dll 을 대리 DLL 로 바꾸면 게임이 켜지자마자 튕긴다
// (포워딩·점프 코드 둘 다, 2026-12-18 확인). 그래서 steam_api64.dll 은 건드리지 않고,
// 게임이 가져오는 winmm.dll(KnownDLLs 아님) 자리에 들어가 진짜 스팀 API 를 그대로 부른다.
// winmm 내보내기는 stubs.c(gen_stubs.py 가 만듦)의 점프 코드로 System32\winmm.dll 에 넘긴다.
#include <windows.h>
#include <stdarg.h>
#include <stdio.h>

#include "stubs.c"

typedef int (__cdecl *PFN_GetUser)(void);
typedef void *(__cdecl *PFN_FindIface)(int hUser, const char *ver);
typedef unsigned char (__cdecl *PFN_SetManifest)(void *self, const char *path);

static HMODULE g_real;
static char g_dir[MAX_PATH];
static char g_manifest[MAX_PATH];

static void LogLine(const char *fmt, ...) {
    char path[MAX_PATH];
    _snprintf(path, sizeof(path), "%ssteam_input_fix.log", g_dir);
    FILE *f = fopen(path, "a");
    if (!f) return;
    SYSTEMTIME t; GetLocalTime(&t);
    fprintf(f, "[%04d-%02d-%02d %02d:%02d:%02d.%03d] ", t.wYear, t.wMonth, t.wDay, t.wHour, t.wMinute, t.wSecond, t.wMilliseconds);
    va_list ap; va_start(ap, fmt); vfprintf(f, fmt, ap); va_end(ap);
    fputc('\n', f);
    fclose(f);
}

// 게임이 SteamAPI_Init 을 마칠 때까지 기다렸다가 매니페스트를 지정한다 (최대 3분)
static DWORD WINAPI Worker(LPVOID p) {
    (void)p;
    if (GetFileAttributesA(g_manifest) == INVALID_FILE_ATTRIBUTES) {
        LogLine("manifest not found: %s", g_manifest);
        return 0;
    }
    DWORD start = GetTickCount();
    while (GetTickCount() - start < 180000) {
        HMODULE sa = GetModuleHandleA("steam_api64.dll");
        if (sa) {
            PFN_GetUser getUser = (PFN_GetUser)GetProcAddress(sa, "SteamAPI_GetHSteamUser");
            PFN_FindIface find = (PFN_FindIface)GetProcAddress(sa, "SteamInternal_FindOrCreateUserInterface");
            PFN_SetManifest set = (PFN_SetManifest)GetProcAddress(sa, "SteamAPI_ISteamInput_SetInputActionManifestFilePath");
            if (!getUser || !find || !set) { LogLine("steam_api64 exports missing"); return 0; }
            int user = getUser();
            if (user) {
                void *input = find(user, "SteamInput006");
                if (!input) { LogLine("SteamInput006 not available"); return 0; }
                unsigned char ok = set(input, g_manifest);
                LogLine("SetInputActionManifestFilePath -> %d (%lu ms after load)", ok, GetTickCount() - start);
                return 0;
            }
        }
        Sleep(1);
    }
    LogLine("timed out waiting for SteamAPI_Init");
    return 0;
}

BOOL WINAPI DllMain(HINSTANCE h, DWORD reason, LPVOID r) {
    (void)r;
    if (reason == DLL_PROCESS_ATTACH) {
        DisableThreadLibraryCalls(h);
        DWORD n = GetModuleFileNameA(h, g_dir, MAX_PATH);
        while (n > 0 && g_dir[n - 1] != '\\' && g_dir[n - 1] != '/') n--;
        g_dir[n] = 0;
        _snprintf(g_manifest, sizeof(g_manifest), "%sactionManifest\\steam_input_manifest.vdf", g_dir);

        char sys[MAX_PATH];
        UINT k = GetSystemDirectoryA(sys, MAX_PATH);
        _snprintf(sys + k, MAX_PATH - k, "\\winmm.dll");
        g_real = LoadLibraryA(sys);
        if (!g_real) return FALSE;
        int missing = 0;
        for (int i = 0; i < STUB_COUNT; i++) {
            LPCSTR key = g_stubNames[i].name ? g_stubNames[i].name : (LPCSTR)(ULONG_PTR)g_stubNames[i].ordinal;
            g_stubTbl[i] = (void *)GetProcAddress(g_real, key);
            if (!g_stubTbl[i]) missing++;
        }
        LogLine("loaded (manifest: %s, winmm missing: %d)", g_manifest, missing);
        HANDLE t = CreateThread(NULL, 0, Worker, NULL, 0, NULL);
        if (t) CloseHandle(t);
    }
    return TRUE;
}
