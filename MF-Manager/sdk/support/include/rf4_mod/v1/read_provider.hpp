#pragma once

#include "rf4_mod/v1/client_read_adapter.hpp"
#include "rf4_mod/v1/framework.hpp"

#include <cstddef>
#include <cstdint>
#include <deque>
#include <string>
#include <string_view>

namespace rf4::mod::v1 {
inline constexpr std::uint32_t kReadProviderAbiVersion=1;

enum class ProviderKind : std::uint8_t { OfflineFixture, HistoricalArchive, LiveUnverified };
struct ProviderDescriptor final {
    std::uint32_t abi_version{kReadProviderAbiVersion};
    std::string provider_id;
    ProviderKind kind{ProviderKind::OfflineFixture};
    bool accesses_game_process{false};
    bool writes_game_memory{false};
};
enum class ProviderReadCode : std::uint8_t { Frame, NoData, Fault };
struct ProviderRead final {
    ProviderReadCode code{ProviderReadCode::NoData};
    ClientSnapshot snapshot;
};

// Abstract INPUT boundary only. Does not authorize game process access.
// No production live provider is implemented by MF-1E.
class IReadOnlySnapshotProvider {
public:
    virtual ~IReadOnlySnapshotProvider()=default;
    [[nodiscard]] virtual ProviderDescriptor descriptor() const=0;
    [[nodiscard]] virtual bool start()=0;
    virtual void stop() noexcept=0;
    [[nodiscard]] virtual ProviderRead poll()=0;
};

class FixtureQueueProvider final : public IReadOnlySnapshotProvider {
public:
    static constexpr std::size_t kMaxQueued=64;
    explicit FixtureQueueProvider(std::string id="mf1e.fixture") : id_(std::move(id)) {}
    [[nodiscard]] ProviderDescriptor descriptor() const override;
    [[nodiscard]] bool start() override;
    void stop() noexcept override;
    [[nodiscard]] ProviderRead poll() override;
    [[nodiscard]] bool enqueue(ClientSnapshot frame);
    [[nodiscard]] std::size_t queued() const noexcept { return frames_.size(); }
private:
    std::string id_;
    bool running_{false};
    std::deque<ClientSnapshot> frames_;
};

enum class ProviderSessionCode : std::uint8_t {
    Ok, NoData, Primed, Quarantined, RequiresStopped, NotRunning,
    InvalidDescriptor, UnsafeProviderDenied, ProviderStartFailed,
    ProviderFault, AdapterFault, DiagnosticFault, InvalidClock, Faulted
};
[[nodiscard]] std::string_view to_string(ProviderSessionCode code) noexcept;
enum class ProviderSessionState : std::uint8_t { Stopped, Running, Faulted };
struct ProviderSessionStats final {
    std::uint64_t polled{0};
    std::uint64_t accepted{0};
    std::uint64_t primed{0};
    std::uint64_t quarantined{0};
    std::uint64_t diagnostics{0};
    std::uint64_t faults{0};
};

class ReadProviderSession final {
public:
    ReadProviderSession(IReadOnlySnapshotProvider& provider, DataBus& bus,
                        ClientBuildProfile expected, double max_gap_s=1.5);
    [[nodiscard]] ProviderSessionCode start();
    void stop() noexcept;
    // Bounded work per tick: at most 8 provider polls. Synthetic diagnostics only.
    // The framework DataBus dispatch remains the caller's responsibility.
    [[nodiscard]] ProviderSessionCode tick(double now_s);
    [[nodiscard]] ProviderSessionState state() const noexcept { return state_; }
    [[nodiscard]] ProviderSessionCode last_fault() const noexcept { return fault_; }
    [[nodiscard]] const ProviderSessionStats& stats() const noexcept { return stats_; }
    [[nodiscard]] const ReadAdapterStats& adapter_stats() const noexcept { return adapter_.stats(); }
    static constexpr bool kGameProcessAccess=false;
    static constexpr bool kNativeWrite=false;
    static constexpr bool kRuntimeImageAttestation=false;
private:
    void fail(ProviderSessionCode code) noexcept;
    IReadOnlySnapshotProvider& provider_;
    DataBus& bus_;
    OfflineClientReadAdapter adapter_;
    ProviderSessionState state_{ProviderSessionState::Stopped};
    ProviderSessionCode fault_{ProviderSessionCode::Ok};
    ProviderSessionStats stats_{};
    double last_clock_s_{-1};
};

// Can be registered as a *static* IModule in FrameworkHost.
// Framework pause/stop invokes on_stop, discarding provider queues and identity.
class ReadProviderModule final : public IModule {
public:
    ReadProviderModule(IReadOnlySnapshotProvider& provider, DataBus& bus,
                       ClientBuildProfile expected, double max_gap_s=1.5);
    [[nodiscard]] bool on_start() override;
    void on_stop() override;
    [[nodiscard]] bool on_tick(double now_s) override;
    [[nodiscard]] ReadProviderSession& session() noexcept { return session_; }
private:
    ReadProviderSession session_;
};
} // namespace rf4::mod::v1
