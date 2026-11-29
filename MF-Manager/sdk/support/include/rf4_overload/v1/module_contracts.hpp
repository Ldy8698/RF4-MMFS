#pragma once

#include "rf4_overload/v1/contracts.hpp"

namespace rf4::overload::v1 {

// Stable VALUE TYPES for M3-D-3B algorithm porting; NOT implementations.
// No vtable/heap allocation is required by these module contracts.
struct PressureState final {
    double friction_s{0.0};
    double friction_high_s{0.0};
    double lock_s{0.0};
    double high_lock_s{0.0};
};

struct PressureMetrics final {
    double load01{0.0};
    double heat01{0.0};
    bool friction_active{false};
    bool friction_high{false};
    bool lock_active{false};
    bool high_lock_active{false};
    PressureState elapsed;
};

struct OverdriveState final {
    CPhase phase{CPhase::Idle};
    double charge_s{0.0};
    double phase_elapsed_s{0.0};
    double cooldown_s{0.0};
};

struct ModeSelection final {
    OverloadMode mode{OverloadMode::Normal};
    double intensity01{0.0};
    CPhase phase{CPhase::Idle};
    double charge01{0.0};
};

struct GainState final {
    double requested_multiplier{1.0};
};

struct WearState final {
    double stress01{0.0};
};

// Future implementation boundary (M3-D-3B):
// PressureState -> PressureMetrics -> OverdriveState / ModeSelection
// -> GainState and WearState, fed by same immutable RuntimeFrame.
// Reel wear ledger, frame deduplication and session ownership remain with
// the future coordinator, not the pure multiplier calculator.

}  // namespace rf4::overload::v1
