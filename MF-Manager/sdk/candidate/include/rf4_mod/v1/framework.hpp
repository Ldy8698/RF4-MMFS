#pragma once

#include <cstddef>
#include <cstdint>
#include <memory>
#include <functional>
#include <optional>
#include <string>
#include <string_view>
#include <vector>

namespace rf4::mod::v1 {

inline constexpr std::uint32_t kFrameworkApiVersion = 1;
inline constexpr std::size_t kMaxModules = 32;

// Manifest capabilities are a declared contract, NOT an OS or DLL sandbox.
// This phase only authorizes the three non-mutating, offline capabilities.
enum class Capability : std::uint32_t {
    SyntheticInput = 1u << 0,
    OfflineCompute = 1u << 1,
    Diagnostics = 1u << 2,
    LiveRead = 1u << 8,
    NativeWrite = 1u << 9,
    DurabilityWrite = 1u << 10,
};
[[nodiscard]] constexpr std::uint32_t cap(Capability c) noexcept {
    return static_cast<std::uint32_t>(c);
}
inline constexpr std::uint32_t kAllowedOfflineCapabilities =
    cap(Capability::SyntheticInput) | cap(Capability::OfflineCompute) |
    cap(Capability::Diagnostics);

struct ModuleManifest final {
    std::uint32_t api_version{kFrameworkApiVersion};
    std::string id;
    std::uint32_t requested_capabilities{0};
    std::vector<std::string> dependencies;
};

// Static, in-process registration only. Deliberately no LoadLibrary / dlopen,
// DLL entry points, Frida callbacks, game pointers or native writing APIs.
// on_start/on_tick may throw; the host catches and fails closed.
class IModule {
public:
    virtual ~IModule() = default;
    [[nodiscard]] virtual bool on_start() = 0;
    virtual void on_stop() = 0;
    [[nodiscard]] virtual bool on_tick(double now_s) = 0;
};

enum class FrameworkState : std::uint8_t { Stopped, Running, Faulted, Paused };
enum class FrameworkCode : std::uint8_t {
    Ok, RequiresStopped, NoModules, InvalidManifest, DuplicateModule,
    ModuleLimitReached, CapabilityDenied, MissingDependency,
    DependencyCycle, StartFailure, TickFailure, InvalidTickTime,
    TimeRegression, NotRunning, Faulted, RequiresRunning, RequiresPaused, UnknownModule, DependencyRunning, ResourceUnconfirmed
};
[[nodiscard]] std::string_view to_string(FrameworkCode c) noexcept;
[[nodiscard]] std::string_view to_string(FrameworkState s) noexcept;

struct FrameworkStats final {
    std::uint64_t ticks{0};
    std::uint64_t module_tick_calls{0};
    std::uint64_t faults{0};
};

// Caller must serialize all operations. This is not a multi-threaded loader.
// No module can promote observed data or claim write permission via a manifest.
enum class ModuleState { Registered, Running, Stopped, Failed, Blocked };
class FrameworkHost final {
public:
    FrameworkHost() = default;
    FrameworkHost(const FrameworkHost&) = delete;
    FrameworkHost& operator=(const FrameworkHost&) = delete;
    ~FrameworkHost() { stop(); }

    [[nodiscard]] FrameworkCode register_module(ModuleManifest m,
                                                  std::unique_ptr<IModule> module);
    [[nodiscard]] FrameworkCode start();
    [[nodiscard]] FrameworkCode tick(double now_s);
    // Pause stops modules and drops in-flight state. Resume is a FRESH start,
    // not a continuation of gameplay state; all inputs must be re-primed.
    [[nodiscard]] FrameworkCode pause() noexcept;
    [[nodiscard]] FrameworkCode resume();
    void stop() noexcept;
    [[nodiscard]] FrameworkCode start_module(std::string_view id);
    [[nodiscard]] FrameworkCode stop_module(std::string_view id);
    void fault_module(std::string_view id) { const auto i=find(id); if(i) isolate(*i); }
    [[nodiscard]] ModuleState module_state(std::string_view id) const;
    // Host-owned cleanup: subscriptions, queued source events, logical leases.
    void resource_cleanup(std::function<bool(std::string_view)> fn) { cleanup_=std::move(fn); }
    [[nodiscard]] bool resources_confirmed() const noexcept { return resources_confirmed_; }


    [[nodiscard]] FrameworkState state() const noexcept { return state_; }
    [[nodiscard]] FrameworkCode last_fault() const noexcept { return last_fault_; }
    [[nodiscard]] const std::string& last_fault_module() const noexcept { return last_fault_module_; }
    [[nodiscard]] const FrameworkStats& stats() const noexcept { return stats_; }
    [[nodiscard]] std::size_t module_count() const noexcept { return entries_.size(); }
    [[nodiscard]] const std::vector<std::string>& start_order() const noexcept { return start_order_names_; }
    static constexpr bool kLiveGameInputEnabled = false;
    static constexpr bool kNativeWriteEnabled = false;
    static constexpr bool kDurabilityWriteEnabled = false;
    static constexpr bool kDynamicDllLoadingEnabled = false;

private:
    struct Entry {
        ModuleManifest manifest;
        std::unique_ptr<IModule> module;
        ModuleState state{ModuleState::Registered};
    };
    [[nodiscard]] std::optional<std::size_t> find(std::string_view id) const noexcept;
    [[nodiscard]] FrameworkCode resolve_order();
    void fail(FrameworkCode reason, std::string_view id) noexcept;
    void rollback() noexcept;

    std::vector<Entry> entries_;
    std::vector<std::size_t> resolved_;
    std::vector<std::size_t> started_;
    std::vector<std::string> start_order_names_;
    FrameworkState state_{FrameworkState::Stopped};
    FrameworkCode last_fault_{FrameworkCode::Ok};
    std::string last_fault_module_;
    std::optional<double> previous_tick_s_;
    FrameworkStats stats_{};
    std::function<bool(std::string_view)> cleanup_;
    bool resources_confirmed_{true};
    void cleanup_entry(std::size_t i) noexcept;
    bool depends_on(std::size_t entry, std::size_t target) const;
    void isolate(std::size_t i) noexcept;

};

} // namespace rf4::mod::v1
