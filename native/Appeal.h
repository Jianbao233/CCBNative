#pragma once

#include <atomic>
#include <mutex>
#include <unordered_map>

// Each registered source supplies only its contribution, never an absolute
// Appeal value. UpdateOnly uses the game's own cache, notifications and UI.
namespace Appeal {
using PlotAt = void* (__fastcall*)(void*, int, bool);
using PlotIndex = int (__fastcall*)(const void*);
using RuleInstance = void* (__fastcall*)();
using Update = void (__fastcall*)(void*, void*);
using Calculate = int (__fastcall*)(void*, const void*);

inline PlotAt plotAt;
inline PlotIndex plotIndex;
inline RuleInstance rules;
inline Update updateOnly;
inline Calculate original;

// Plot indices are local to one map. Never keep Lua or Plot pointers.
inline std::mutex guard;
inline std::unordered_map<int, std::array<int, 16>> contributions;
inline std::atomic<bool> active{false};

inline void Reset() {
    std::lock_guard<std::mutex> lock(guard);
    contributions.clear();
    active.store(false);
}

inline int __fastcall CalculateAppeal(void* self, const void* plot) {
    const int base = original(self, plot);
    if (!active.load() || !plot) return base;
    const int index = plotIndex(plot);
    std::lock_guard<std::mutex> lock(guard);
    const auto it = contributions.find(index);
    if (it == contributions.end()) return base;
    int result = base;
    for (int amount : it->second) result += amount;
    return result;
}

inline int __fastcall SetAppealContribution(void* L) {
    bool ok = false;
    if (api->LuaGetTop(L) == 3 && api->LuaIsNumber(L, 1) && api->LuaIsNumber(L, 3)) {
        const int source = api->LuaToInteger(L, 1);
        if (source < 1 || source > 16) return 0;
        const int count = api->LuaToInteger(L, 3);
        void* plot = plotAt(L, 2, false);
        void* instance = rules();
        if (plot && instance && count >= 0 && count <= 6) {
            const int index = plotIndex(plot);
            if (index >= 0) {
                {
                    std::lock_guard<std::mutex> lock(guard);
                    auto& values = contributions[index];
                    values[source - 1] = count;
                    if (std::all_of(values.begin(), values.end(), [](int n){return !n;}))
                        contributions.erase(index);
                    active.store(!contributions.empty());
                }
                // This synchronously calls CalculateAppeal again.
                updateOnly(instance, plot);
                ok = true;
            }
        }
    }
    api->LuaPushBoolean(L, ok);
    return 1;
}

inline bool Init() {
    if (!HookAPI_RequireAll(api, &HookAPI::GetImageInfo, &HookAPI::InstallHook, &HookAPI::Log,
            &HookAPI::ResolveByName, &HookAPI::ResolveByPattern, &HookAPI::LuaGetTop,
            &HookAPI::LuaIsNumber, &HookAPI::LuaToInteger, &HookAPI::LuaPushBoolean,
            &HookAPI::LuaPushCFunctionField)) return false;
    HookImageInfo image{};
    image.structSize = sizeof(image);
    if (!api->GetImageInfo(kHookImageGameCoreXP2, &image) || !image.base || image.imageSize <= 0x361d61)
        return false;
    // KnownCore already required the complete XP2 1.0.12.74 file hash.
    // Signatures: SDK GameCore symbols and the corresponding calls in this
    // build's IMapPlot::lGetAppeal, Plot::GetAppeal and Appeal::UpdateOnly.
    // An older SDK dictionary can resolve Rules::Appeal to the previous build.
    // For that case require an independent .text match at the verified RVA.
    auto method = [&image](const char* name, uintptr_t rva, const char* pattern) -> void* {
        const auto target = reinterpret_cast<void*>(image.base + rva);
        auto resolved = api->ResolveByName(kHookImageGameCoreXP2, name);
        if (resolved != target) {
            resolved = api->ResolveByPattern(kHookImageGameCoreXP2, pattern, kSectionText, 1);
            if (resolved != target) {
                api->Log("[CCBNative] castle method mismatch: %s", name);
                return nullptr;
            }
        }
        return resolved;
    };
    plotAt = reinterpret_cast<PlotAt>(method(
        "GameCore::Lua::ScopedInstance<GameCore::Lua::IMapPlot,GameCore::Map::Plot::Instance>::GetInstance",
        0x15d60, "48 89 5C 24 08 48 89 6C 24 10 48 89 74 24 18 48 89 7C 24 20 41 54 41 56 41 57 48 83 EC 20 48 8B 71 48 45 33"));
    plotIndex = reinterpret_cast<PlotIndex>(method("GameCore::Map::Plot::Instance::GetIndex",
        0x5f2d0, "48 89 5C 24 08 57 48 83 EC 20 0F BF 59 2A 0F BF"));
    rules = reinterpret_cast<RuleInstance>(method("GameCore::Rules::Appeal::Get",
        0x3616e0, "48 8B 05 41 CB 82 00 C3"));
    // The final call at +18 is the actual uncached calculation below.
    updateOnly = reinterpret_cast<Update>(method("GameCore::Rules::Appeal::Instance::UpdateOnly",
        0x361ce0, "48 85 D2 74 7C 53 48 83 EC 30 48 8B DA 48 89 7C 24 40 E8 F9 F9 FF FF"));
    void* calculate = method("GameCore::Rules::Appeal::Instance::GetAppeal",
        0x3616f0, "48 89 5C 24 08 55 56 57 48 8B EC 48 83 EC 60 48");
    if (!plotAt || !plotIndex || !rules || !updateOnly || !calculate) return false;
    return api->InstallHook(calculate, reinterpret_cast<void*>(&CalculateAppeal),
                            reinterpret_cast<void**>(&original)) && original;
}
} // namespace Appeal
