#pragma once

#include "rf4_overload/v1/config.hpp"
#include "rf4_overload/v1/contracts.hpp"
#include "rf4_overload/v1/validation.hpp"

#include <optional>

namespace rf4::overload::v1 {

// Architecturally impossible to write native data through this API.
// Deliberately exposes no process handle, pointer or callback to a writer.
struct CoreResult final {
    bool model_permitted{false};
    ValidationCode reason{ValidationCode::AlgorithmNotPorted};
    std::optional<ModeCommand> mode;
    std::optional<WearQuote> wear;
    std::optional<ExecutionProposal> execution_proposal;
    ExecutionFeedback feedback{};
    bool native_write_performed{false};
    bool durability_write_performed{false};
};

class OfflineNativeCore final {
public:
    explicit OfflineNativeCore(ProvenancePolicy provenance,
                               CoreConfig config = {});

    // M3-D-3A: validates input, then always refuses algorithm execution.
    // M3-D-3B will add a separate stateful coordinator using these contracts.
    [[nodiscard]] CoreResult evaluate(const RuntimeFrame& frame) const noexcept;
    [[nodiscard]] ConfigError config_error() const noexcept;

    static constexpr bool kNativeWriteSupported = false;
    static constexpr bool kDurabilityWriteSupported = false;
    static constexpr bool kLiveInputSupported = false;

private:
    CoreConfig config_;
    ContractValidator validator_;
};

}  // namespace rf4::overload::v1
