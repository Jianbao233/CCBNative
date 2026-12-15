#pragma once
#include <bcrypt.h>

// XP2 1.0.12.74, gated by KnownCore in CCBNative.cpp. No operation hooks.
// The route and its path are borrowed for one synchronous call only.
namespace Trade {
struct Component {
    int16_t owner;
    int16_t kind;
    int32_t id;
    bool operator==(const Component& other) const {
        return owner == other.owner && kind == other.kind && id == other.id;
    }
};
struct Route {
    int32_t serial, started;
    Component trader, origin, destination;
};
struct Path {
    const int32_t* begin;
    const int32_t* end;
};
static_assert(sizeof(Component) == 8 && sizeof(Route) == 32 && sizeof(Path) == 16);

// MSVC passes the engine's non-trivial CityID by indirect value. Use local
// copies as in MakeTradeRoute::CheckComplete, never members of the live route.
struct Methods {
    void* (*manager)();
    const Route* (*route)(const void*, const Component*, const Component*);
    const Path* (*path)(const void*, const Component*, const Component*);
    int (*earliest)(const void*, int);
    void (*expire)(void*, const Component*, const Component*);
};
inline Methods methods{};

inline void Reset() { methods = {}; }

template<class T>
inline bool Resolve(T& fn, const char* name, uintptr_t current, ULONG length, const char (&sha)[65]) {
    // Section-restricted ResolveByRvaEx accepts the offset within .text,
    // whereas the audited symbols below are relative to the whole XP2 image.
    constexpr uintptr_t textStart = 0x1000;
    HookImageInfo image{};
    image.structSize = sizeof(image);
    if (!api->GetImageInfo(kHookImageGameCoreXP2, &image) || !image.base ||
        current < textStart || current >= image.imageSize || length > image.imageSize - current) return false;
    auto checked = api->ResolveByRvaEx(kHookImageGameCoreXP2, current - textStart, kSectionText);
    if (reinterpret_cast<uintptr_t>(checked) != image.base + current) return false;
    unsigned char digest[32]{};
    if (!checked || BCryptHash(BCRYPT_SHA256_ALG_HANDLE, nullptr, 0,
            static_cast<PUCHAR>(checked), length, digest, sizeof(digest)) < 0) return false;
    constexpr char hex[] = "0123456789abcdef";
    for (unsigned i = 0; i < sizeof(digest); ++i) {
        if (sha[i * 2] == hex[digest[i] >> 4] && sha[i * 2 + 1] == hex[digest[i] & 15]) continue;
        api->Log("[CCBNative] trade method changed: %s", name);
        return false;
    }
    // The SDK's dictionary predates this build. Do not call a remapped symbol
    // unless it actually agrees with the checked method in this XP2 build.
    if (api->ResolveByName(kHookImageGameCoreXP2, name) != checked)
        api->Log("[CCBNative] verified XP2 method differs from SDK map: %s", name);
    fn = reinterpret_cast<T>(checked);
    return true;
}

inline bool Init() {
    Reset();
    if (!api->ResolveByRvaEx) return false;
    Methods resolved{};
    if (!Resolve(resolved.manager, "GameCore::Trade::Manager::Get", 0x38ef80, 85,
                 "8a7eb3c3245304a78f132c4821534143ab2ca6b423cfc58d1ce17ef0dc0fe830") ||
        !Resolve(resolved.route, "GameCore::Trade::Manager::GetRoute", 0x172f00, 82,
                 "162c6797aa14259fa8c80f9d43aedd0acd7656eb7cc06bd3fc37a89759238352") ||
        !Resolve(resolved.path, "GameCore::Trade::Manager::GetExistingPath", 0x38f080, 82,
                 "1ed59cf32cef01bc81d0c82bdad751f824228a504f591e9a66f1f38f3b2054e1") ||
        !Resolve(resolved.earliest, "GameCore::Trade::Manager::GetEarliestEndTurnForRoute", 0x38efe0, 152,
                 "f0e33c81c2ff1744b53c4566abe14d38f5379b80536ce08b9302e4f0c9d65258") ||
        !Resolve(resolved.expire, "GameCore::Trade::Manager::ExpireRoute", 0x38e820, 853,
                 "1ca75071401a15acf984e009e8f8ec310b490687cd0c03ded1fde004109d8cb9")) return false;
    methods = resolved;
    return true;
}

inline bool Cities(void* L, int argc, Component& from, Component& to) {
    if (!api || !methods.manager || api->LuaGetTop(L) != argc) return false;
    for (int i = 1; i <= argc; ++i) if (!api->LuaIsNumber(L, i)) return false;
    int a = api->LuaToInteger(L, 1), b = api->LuaToInteger(L, 3);
    if (a < 0 || b < 0 || a >= 64 || b >= 64) return false;
    from = {static_cast<int16_t>(a), 2, api->LuaToInteger(L, 2)};
    to = {static_cast<int16_t>(b), 2, api->LuaToInteger(L, 4)};
    return from.id >= 0 && to.id >= 0 && !(from == to);
}

inline const Route* Active(const void* manager, const Component& from, const Component& to) {
    if (!manager) return nullptr;
    const Route* r = methods.route(manager, &from, &to);
    if (!r || !(r->origin == from) || !(r->destination == to) ||
        r->trader.kind != 1 || r->trader.owner != from.owner || r->trader.id < 0 ||
        r->started < 0 || r->serial < 0) return nullptr;
    return r;
}

inline int Inspect(void* L) {
    Component from{}, to{};
    if (!Cities(L, 4, from, to)) return 0;
    const auto manager = methods.manager();
    const auto route = Active(manager, from, to);
    if (!route) return 0;
    const auto path = methods.path(manager, &from, &to);
    if (!path || !path->begin || !path->end) return 0;
    const auto steps = path->end - path->begin - 1;
    if (steps <= 0 || steps > 65535) return 0;
    int earliest = methods.earliest(manager, route->started);
    if (earliest <= route->started) return 0;
    api->LuaPushInteger(L, route->serial);
    api->LuaPushInteger(L, route->started);
    api->LuaPushInteger(L, route->trader.id);
    api->LuaPushInteger(L, static_cast<int>(steps));
    api->LuaPushInteger(L, earliest);
    return 5;
}

inline int Finish(void* L) {
    Component from{}, to{};
    if (!Cities(L, 7, from, to)) return 0;
    auto manager = methods.manager();
    const auto route = Active(manager, from, to);
    if (!route || route->serial != api->LuaToInteger(L, 5) ||
        route->started != api->LuaToInteger(L, 6) ||
        route->trader.id != api->LuaToInteger(L, 7)) return 0;
    // This is the ordinary CheckComplete path. It creates trading posts and
    // returns the same trader through CleanupRemovedRoute. Never cancel it.
    methods.expire(manager, &from, &to);
    api->LuaPushBoolean(L, !Active(manager, from, to));
    return 1;
}
} // namespace Trade
