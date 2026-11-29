#pragma once
#include "rf4_overload/v1/config.hpp"
#include "rf4_overload/v1/module_contracts.hpp"

namespace rf4::overload::v1 {
[[nodiscard]] double smoothstep(double intensity01) noexcept;
class MultiplierCurveEngine final {
public:
    explicit MultiplierCurveEngine(const CoreConfig& config) noexcept : config_(config) {}
    [[nodiscard]] double target(const ModeSelection& mode) const noexcept;
private:
    const CoreConfig& config_;
};
class GainSmoother final {
public:
    explicit GainSmoother(const CoreConfig& config) noexcept : config_(config) {}
    void reset() noexcept { state_ = {}; }
    [[nodiscard]] double step(double target, OverloadMode mode, double dt) noexcept;
    [[nodiscard]] double value() const noexcept { return state_.requested_multiplier; }
private:
    const CoreConfig& config_;
    GainState state_{};
};
} // namespace rf4::overload::v1
