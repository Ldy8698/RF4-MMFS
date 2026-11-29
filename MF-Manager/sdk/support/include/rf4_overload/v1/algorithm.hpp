#pragma once
#include "rf4_overload/v1/config.hpp"
#include "rf4_overload/v1/contracts.hpp"
#include "rf4_overload/v1/gain.hpp"
#include "rf4_overload/v1/modes.hpp"
#include "rf4_overload/v1/pressure.hpp"
#include "rf4_overload/v1/validation.hpp"
#include "rf4_overload/v1/wear.hpp"
#include <array>
#include <cstddef>
#include <deque>
#include <optional>
#include <string>
#include <string_view>
#include <unordered_set>

namespace rf4::overload::v1 {

enum class ModelStepCode : std::uint8_t {
    RejectedByContract,
    InvalidConfig,
    SessionPrimed,
    DuplicateSample,
    BadSampleInterval,
    OfflineModelOnly,
    NonFiniteModelOutput,
};
[[nodiscard]] std::string_view to_string(ModelStepCode code) noexcept;

struct AlgorithmResult final {
    bool accepted{false};
    ValidationCode validation{ValidationCode::Accepted};
    ModelStepCode step{ModelStepCode::RejectedByContract};
    std::optional<ModeCommand> mode;
    std::optional<WearQuote> wear;
    // A proposed *target factor*, not a verified u->fatigue mapping.
    std::optional<ExecutionProposal> execution_proposal;
    ExecutionFeedback feedback{};
    bool native_write_performed{false};
    bool durability_write_performed{false};
};

class OfflineAlgorithmPipeline final {
public:
    explicit OfflineAlgorithmPipeline(ProvenancePolicy provenance,
                                      CoreConfig config = {});
    // Accepts only synthetic, trusted, exact-callsite inputs, as in M3-D-3A.
    // Not thread-safe: a session owner must serialize frames.
    // Never touches the client process or maps a requested factor to native u.
    [[nodiscard]] AlgorithmResult process(const RuntimeFrame& frame);
    [[nodiscard]] double reel_wear_total(const std::string& reel_key) const noexcept;
    [[nodiscard]] double live_stress01() const noexcept { return wear_.stress01(); }
    [[nodiscard]] ConfigError config_error() const noexcept { return config_.validate(); }
    [[nodiscard]] std::size_t reel_ledger_size() const noexcept { return ledger_.size(); }

    static constexpr std::size_t kMaxSeen = 4096;
    static constexpr bool kNativeWriteSupported = false;
    static constexpr bool kDurabilityWriteSupported = false;
    static constexpr bool kLiveInputSupported = false;
private:
    void reset_live() noexcept;
    void remember_sample(const std::string& id);
    [[nodiscard]] bool was_seen(const std::string& id) const;

    CoreConfig config_;
    ContractValidator validator_;
    PressureIntegrator pressure_;
    OverdriveCycle cycle_;
    ModeSupervisor supervisor_;
    MultiplierCurveEngine curve_;
    GainSmoother smoother_;
    StressWearEngine wear_;
    WearLedger ledger_;
    std::optional<std::array<std::string, 3>> session_;
    std::optional<double> last_timestamp_s_;
    std::deque<std::string> seen_order_;
    std::unordered_set<std::string> seen_keys_;
};

} // namespace rf4::overload::v1
