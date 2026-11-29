#pragma once
#include "rf4_overload/v1/config.hpp"
#include "rf4_overload/v1/module_contracts.hpp"
#include <string>
#include <unordered_map>

namespace rf4::overload::v1 {
class StressWearEngine final {
public:
    explicit StressWearEngine(const CoreConfig& config) noexcept : config_(config) {}
    void reset() noexcept { state_ = {}; }
    [[nodiscard]] double step(const PressureMetrics& pressure,
                              OverloadMode mode, double dt) noexcept;
    [[nodiscard]] double stress01() const noexcept { return state_.stress01; }
private:
    const CoreConfig& config_;
    WearState state_{};
};

// Ephemeral reel-scoped ledger, NOT a file or RF4 condition writer.
// Lifetime bounded by the owning OfflineAlgorithmPipeline object; unlike
// the dedup window, previous reels are not evicted during the offline session.
class WearLedger final {
public:
    [[nodiscard]] double add(const std::string& reel_key, double nonnegative_delta);
    [[nodiscard]] double get(const std::string& reel_key) const noexcept;
    [[nodiscard]] std::size_t size() const noexcept { return total_.size(); }
private:
    std::unordered_map<std::string, double> total_;
};
} // namespace rf4::overload::v1
