#pragma once

#include "rf4_mod/v1/config_store.hpp"
#include "rf4_mod/v1/data_bus.hpp"
#include "rf4_mod/v1/framework.hpp"

#include <cstdint>
#include <string>
#include <vector>

namespace rf4::mod::v1 {
inline constexpr std::uint32_t kDiagnosticsContractVersion = 1;

struct RuntimeDiagnostics final {
    std::uint32_t contract_version{kDiagnosticsContractVersion};
    FrameworkState framework_state{FrameworkState::Stopped};
    FrameworkCode framework_fault{FrameworkCode::Ok};
    std::string faulted_module;
    FrameworkStats framework_stats{};
    std::vector<std::string> registered_start_order;
    std::uint64_t config_revision{0};
    std::size_t config_entries{0};
    BusState bus_state{BusState::Stopped};
    BusCode bus_fault{BusCode::Ok};
    BusStats bus_stats{};
    std::size_t bus_pending{0};
    bool live_read_authorized{false};
    bool native_write_authorized{false};
    bool durability_write_authorized{false};
};

[[nodiscard]] RuntimeDiagnostics inspect(const FrameworkHost& framework,
                                          const ConfigStore& config,
                                          const DataBus& bus);
} // namespace rf4::mod::v1
