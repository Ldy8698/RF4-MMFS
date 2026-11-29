#pragma once

#include "rf4_mod/v1/config_store.hpp"
#include "rf4_mod/v1/config_file.hpp"
#include "rf4_mod/v1/data_bus.hpp"
#include "rf4_mod/v1/framework.hpp"

#include <cstdint>
#include <vector>

namespace rf4::mod::v1 {

enum class RuntimeState : std::uint8_t { Stopped, Running, Paused, Faulted };
enum class RuntimeCode : std::uint8_t {
    Ok, RequiresStopped, RequiresRunning, RequiresPaused,
    FrameworkStartFailed, FrameworkTickFailed, FrameworkPauseFailed,
    FrameworkResumeFailed, BusStartFailed, BusDispatchFailed
};
[[nodiscard]] std::string_view to_string(RuntimeState s) noexcept;
[[nodiscard]] std::string_view to_string(RuntimeCode c) noexcept;

// One offline-only lifecycle owner for MF-1A host and MF-1B diagnostics bus.
// All calls single-threaded; callers must not concurrently operate on the
// component references. Does not grant access to live game data or native writes.
class RuntimeCoordinator final {
public:
    RuntimeCoordinator(FrameworkHost& host, DataBus& bus, ConfigStore& configs) noexcept
        : host_(host), bus_(bus), configs_(configs) {}
    RuntimeCoordinator(const RuntimeCoordinator&) = delete;
    RuntimeCoordinator& operator=(const RuntimeCoordinator&) = delete;
    [[nodiscard]] RuntimeCode start();
    [[nodiscard]] RuntimeCode tick(double now_s);
    [[nodiscard]] RuntimeCode pause() noexcept;
    [[nodiscard]] RuntimeCode resume();
    void stop() noexcept;
    [[nodiscard]] ConfigCode configure(std::uint32_t version,
                                       std::vector<ConfigEntry> entries,
                                       std::uint64_t expected_revision);
    // File I/O is coordinated with the REAL host/bus state, rather than trusting
    // a caller-supplied FrameworkState. Never reload while running or paused.
    [[nodiscard]] ConfigFileResult load_file(const std::filesystem::path& path,
        const ConfigSchemaRegistry& schema, std::uint64_t expected_revision);
    [[nodiscard]] ConfigFileResult save_file(const std::filesystem::path& path,
        const ConfigSchemaRegistry& schema) const;
    [[nodiscard]] RuntimeState state() const noexcept { return state_; }
    [[nodiscard]] RuntimeCode last_fault() const noexcept { return last_fault_; }
    static constexpr bool kLiveEnabled = false;
    static constexpr bool kNativeWriteEnabled = false;
private:
    FrameworkHost& host_;
    DataBus& bus_;
    ConfigStore& configs_;
    RuntimeState state_{RuntimeState::Stopped};
    RuntimeCode last_fault_{RuntimeCode::Ok};
};
} // namespace rf4::mod::v1
