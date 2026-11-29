#pragma once
#include "rf4_mod/v1/diagnostics.hpp"
#include "rf4_mod/v1/runtime_coordinator.hpp"
#include <cstdint>
#include <string>

namespace rf4::mod::v1 {
inline constexpr std::uint32_t kDiagnosticJsonVersion = 1;
// A point-in-time diagnostic JSON document, not a long-lived reference.
// Never includes ConfigValue contents, game object addresses, or secrets.
struct DiagnosticSnapshot final {
    RuntimeDiagnostics state;
    RuntimeState coordinator{RuntimeState::Stopped};
    RuntimeCode coordinator_fault{RuntimeCode::Ok};
    std::uint64_t sequence{0};
    std::size_t subscriptions{0};
};
[[nodiscard]] DiagnosticSnapshot capture_diagnostics(
    const FrameworkHost& framework, const ConfigStore& config,
    const DataBus& bus, const RuntimeCoordinator& coordinator,
    std::uint64_t sequence);
[[nodiscard]] std::string diagnostics_json(const DiagnosticSnapshot& snapshot);
} // namespace rf4::mod::v1
