// Standalone unit test for the calculation and its synchronous refresh path.
// No game, loaded module, installed plugin or running Lua VM is needed.
#define CIV6_PLUGIN_GAMECORE
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include "HookAPI.h"
#include <cassert>
#include <algorithm>
#include <array>

static HookAPI fixture{};
inline const HookAPI* api = &fixture;
#include "../native/Appeal.h"

struct Tile { int index, base, appeal; };
static Tile first{0, -3, -3}, second{617, 5, 5}, neighbor{1, 3, 3};
static Tile* argument;
static int requested, source = 1;
static bool accepted;
static int refreshes;

static bool Apply(Tile* tile, int amount) {
    argument = tile;
    requested = amount;
    accepted = false;
    const int count = Appeal::SetAppealContribution(&fixture);
    return count == 1 && accepted;
}

int main() {
    assert(!Appeal::Init()); // SDK unavailable
    fixture.LuaGetTop = [](void*) { return 3; };
    fixture.LuaIsNumber = [](void*, int i) { return int(i == 1 || i == 3); };
    fixture.LuaToInteger = [](void*, int i) { return i == 1 ? source : requested; };
    fixture.LuaPushBoolean = [](void*, bool value) { accepted = value; };
    Appeal::plotAt = [](void*, int i, bool) -> void* { return i == 2 ? argument : nullptr; };
    Appeal::plotIndex = [](const void* p) { return static_cast<const Tile*>(p)->index; };
    Appeal::rules = []() -> void* { return &fixture; };
    Appeal::original = [](void*, const void* p) { return static_cast<const Tile*>(p)->base; };
    Appeal::updateOnly = [](void* rule, void* p) {
        static_cast<Tile*>(p)->appeal = Appeal::CalculateAppeal(rule, p);
        ++refreshes;
    };

    assert(!Apply(nullptr, 1) && !Apply(&first, -1) && !Apply(&first, 7));
    assert(refreshes == 0);
    assert(Apply(&first, 6) && first.appeal == 3);
    assert(Apply(&first, 6) && first.appeal == 3);
    assert(Apply(&second, 2) && second.appeal == 7);
    assert(Appeal::CalculateAppeal(&fixture, &neighbor) == 3);
    first.base = 4;
    assert(Appeal::CalculateAppeal(&fixture, &first) == 10);
    assert(Apply(&first, 1) && first.appeal == 5);
    assert(Apply(&first, 0) && first.appeal == 4);
    assert(Appeal::CalculateAppeal(&fixture, &second) == 7);
    Appeal::Reset();
    Tile reused{second.index, -2, -2};
    assert(Appeal::CalculateAppeal(&fixture, &reused) == -2);
    assert(Apply(&reused, 2) && reused.appeal == 0);
    assert(refreshes == 6);
    source = 2;
    assert(Apply(&reused, 3) && reused.appeal == 3);
    source = 1;
    assert(Apply(&reused, 0) && reused.appeal == 1);
    source = 2;
    assert(Apply(&reused, 0) && reused.appeal == -2);
}
