#pragma once
#include "rf4_overload/v1/config.hpp"
#include "rf4_overload/v1/module_contracts.hpp"

namespace rf4::overload::v1 {
[[nodiscard]] double clamp01(double v) noexcept;

class OverdriveCycle final {
public:
    explicit OverdriveCycle(const CoreConfig& config) noexcept : config_(config) {}
    void reset() noexcept { state_ = {}; }
    void step(bool high_lock, double dt) noexcept;
    [[nodiscard]] double charge01() const noexcept;
    [[nodiscard]] double burst01() const noexcept;
    [[nodiscard]] const OverdriveState& state() const noexcept { return state_; }
private:
    void enter_cooldown() noexcept;
    const CoreConfig& config_;
    OverdriveState state_{};
};

class ModeSupervisor final {
public:
    explicit ModeSupervisor(const CoreConfig& config) noexcept : config_(config) {}
    [[nodiscard]] ModeSelection choose(const PressureMetrics& p,
                                       const OverdriveCycle& cycle) const noexcept;
private:
    const CoreConfig& config_;
};
} // namespace rf4::overload::v1
