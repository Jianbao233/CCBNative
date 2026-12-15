// Civ6DllLoader GameCore plugin. Only the Gameplay VM receives the rule methods.
#define CIV6_PLUGIN_GAMECORE
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include "HookAPI.h"
#include <bcrypt.h>
#include <array>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <algorithm>

inline const HookAPI* api = nullptr;

// An old VM, including its coroutines, must never mutate the next map.
static unsigned generation = 0;
static bool current(void* L) {
    constexpr int slot = kHookApiLuaGlobal - 1;
    return api && L && generation && api->LuaType(L, slot) == 3 &&
           api->LuaToNumber(L, slot) == generation;
}
template<int (*F)(void*)> static int dispatch(void* L) {
    if (!current(L)) return 0;
    try { return F(L); }
    catch (...) { api->Log("[CCBNative] call rejected"); return 0; }
}
template<int (*F)(void*)> static void bindMethod(void* L, const char* field, const char* name) {
    api->LuaPushNumber(L, generation);
    api->LuaPushNamedCClosure(L, reinterpret_cast<void*>(&dispatch<F>), 1, name, 0);
    api->LuaSetField(L, -2, field);
}
#include "Appeal.h"
#include "Trade.h"

namespace {
bool appealReady, tradeReady;

// Windows Steam XP2 1.0.12.74. Reject other builds even if their symbol
// database happens to resolve functions with the same names.
bool moduleDigest(HMODULE image, unsigned char (&digest)[32]) {
    if (!image) return false;
    wchar_t path[1024]{};
    const auto n = GetModuleFileNameW(image, path, 1024);
    if (!n || n >= 1024) return false;
    HANDLE file = CreateFileW(path, GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_DELETE,
                              nullptr, OPEN_EXISTING, FILE_FLAG_SEQUENTIAL_SCAN, nullptr);
    if (file == INVALID_HANDLE_VALUE) return false;
    BCRYPT_ALG_HANDLE algo{};
    BCRYPT_HASH_HANDLE hash{};
    bool ok = BCryptOpenAlgorithmProvider(&algo, BCRYPT_SHA256_ALGORITHM, nullptr, 0) >= 0 &&
              BCryptCreateHash(algo, &hash, nullptr, 0, nullptr, 0, 0) >= 0;
    unsigned char buf[16384];
    while (ok) {
        DWORD bytes = 0;
        ok = ReadFile(file, buf, sizeof(buf), &bytes, nullptr) != FALSE;
        if (!ok || !bytes) break;
        ok = BCryptHashData(hash, buf, bytes, 0) >= 0;
    }
    ok = ok && BCryptFinishHash(hash, digest, sizeof(digest), 0) >= 0;
    if (hash) BCryptDestroyHash(hash);
    if (algo) BCryptCloseAlgorithmProvider(algo, 0);
    CloseHandle(file);
    return ok;
}

char pluginSHA[65]{}, loaderSHA[65]{};
bool identify(const void* address, char (&result)[65]) {
    HMODULE image{};
    unsigned char bytes[32]{};
    if (!address || !GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS |
            GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT, reinterpret_cast<LPCWSTR>(address), &image) ||
            !moduleDigest(image, bytes)) return false;
    constexpr char hex[] = "0123456789abcdef";
    for (unsigned i=0;i<32;++i) {
        result[2*i] = hex[bytes[i] >> 4];
        result[2*i+1] = hex[bytes[i] & 15];
    }
    return true;
}

bool KnownCore() {
    HookImageInfo info{};
    info.structSize = sizeof(info);
    if (!api->GetImageInfo(kHookImageGameCoreXP2, &info) || !info.base) return false;
    constexpr unsigned char reference[] = {
        0x4d,0xe4,0x0a,0xbf,0x7c,0x73,0x9f,0x53,0xc1,0xf3,0xf8,0x25,0x86,0x3a,0xce,0x84,
        0xdc,0x22,0x0e,0x5a,0x42,0xd8,0x76,0x20,0xe5,0x6f,0xce,0xaf,0x3f,0xbd,0x4d,0xc8
    };
    unsigned char digest[32]{};
    const bool ok = moduleDigest(reinterpret_cast<HMODULE>(info.base),digest);
    return ok && !std::memcmp(digest, reference, sizeof(reference));
}

void RegisterGameplay(void* L) {
    if (!api || !L) return;
    Appeal::Reset();
    if (++generation == 0) return;
    const int top = api->LuaGetTop(L);
    api->LuaGetField(L, kHookApiLuaGlobal, "CCBNative");
    const bool vacant = api->LuaType(L, -1) == 0;
    api->LuaPop(L, 1);
    if (!vacant) { api->Log("[CCBNative] namespace collision"); return; }
    api->LuaNewGlobalTable(L, "CCBNative", 0, 8);
    if (api->LuaGetTop(L) != top + 1) return;
    api->LuaPushFString(L, "%s", pluginSHA);
    api->LuaSetField(L,-2,"PluginSHA");
    api->LuaPushFString(L, "%s", loaderSHA);
    api->LuaSetField(L,-2,"LoaderSHA");
    if (appealReady) {
        bindMethod<Appeal::SetAppealContribution>(L, "SetAppealContribution", "CCBNative.SetAppealContribution");
        api->LuaPushInteger(L, 1);
        api->LuaSetField(L, -2, "AppealVersion");
    }
    if (tradeReady) {
        bindMethod<Trade::Inspect>(L, "GetActiveRoute", "CCBNative.GetActiveRoute");
        bindMethod<Trade::Finish>(L, "CompleteRoute", "CCBNative.CompleteRoute");
        api->LuaPushInteger(L, 1);
        api->LuaSetField(L, -2, "TradeVersion");
    }
    api->LuaPushInteger(L, 1);
    api->LuaSetField(L, -2, "Version");
    api->LuaPop(L, 1);
}
} // namespace

extern "C" __declspec(dllexport) int OnLoad(const HookContext* ctx) {
    if (!HookContext_IsCompatible(ctx) || !ctx->Query) return 0;
    api = HookAPI_Resolve(ctx);
    if (!HookAPI_RequireAll(api, &HookAPI::RegisterRequirement, &HookAPI::Log, &HookAPI::RegisterGameCoreScriptForGamePlay,
        &HookAPI::GetImageInfo, &HookAPI::GetSymbolDbState, &HookAPI::ResolveByName,
        &HookAPI::LuaGetTop, &HookAPI::LuaNewGlobalTable, &HookAPI::LuaPushNamedCClosure, &HookAPI::LuaType,
        &HookAPI::LuaToNumber, &HookAPI::LuaPushNumber, &HookAPI::LuaGetField,
        &HookAPI::LuaPushInteger, &HookAPI::LuaSetField, &HookAPI::LuaPop, &HookAPI::LuaToInteger,
        &HookAPI::LuaPushBoolean, &HookAPI::LuaIsNumber)) return 0;
    if (!api->LuaPushFString || !identify(reinterpret_cast<const void*>(OnLoad),pluginSHA) ||
        !identify(reinterpret_cast<const void*>(api->RegisterGameCoreScriptForGamePlay),loaderSHA) ||
        std::strcmp(loaderSHA,"828591a4fe4a2b5a9443fdc66bc8f163caf30395973d80f59f2674692afc438d")) return 0;
    if (!KnownCore()) {
        api->Log("[CCBNative] unsupported game core");
        return 0;
    }
    appealReady = Appeal::Init();
    tradeReady = Trade::Init();
    api->Log("[CCBNative] XP2 db=%d appeal=%d trade=%d",
             int(api->GetSymbolDbState(kHookImageGameCoreXP2)), int(appealReady), int(tradeReady));
    api->RegisterGameCoreScriptForGamePlay(RegisterGameplay);
    return 1;
}

extern "C" __declspec(dllexport) void OnUnload() {
    generation = 0;
    Trade::Reset();
    Appeal::Reset();
    tradeReady = appealReady = false;
    api = nullptr;
}
