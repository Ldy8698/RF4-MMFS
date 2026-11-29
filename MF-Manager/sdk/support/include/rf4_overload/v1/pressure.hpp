#pragma once
#include "rf4_overload/v1/config.hpp"
#include "rf4_overload/v1/module_contracts.hpp"

namespace rf4::overload::v1 {
class PressureIntegrator final {
public:
    explicit PressureIntegrator(const CoreConfig& config) noexcept : config_(config) {}
    void reset() noexcept { state_ = {}; }
    [[nodiscard]] PressureMetrics step(double load01, double heat01,
                                       bool slipping, bool locked, double dt) noexcept;
    [[nodiscard]] const PressureState& state() const noexcept { return state_; }
private:
    const CoreConfig& config_;
    PressureState state_{};
};
} // namespace rf4::overload::v1
