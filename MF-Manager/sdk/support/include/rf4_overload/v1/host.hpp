#pragma once

#include "rf4_overload/v1/algorithm.hpp"
#include "rf4_overload/v1/config.hpp"
#include "rf4_overload/v1/contracts.hpp"
#include "rf4_overload/v1/validation.hpp"

#include <cstddef>
#include <cstdint>
#include <memory>
#include <optional>
#include <string>
#include <string_view>
#include <vector>

namespace rf4::overload::v1 {

// This is a *source declaration*, not a trust attestation. In M3-D-3D
// only synthetic frames are permitted regardless of declared capabilities.
// The boundary deliberately contains no DLL handles, pointers or callbacks.
inline constexpr std::uint32_t kHostAdapterContractVersion = 1;
struct AdapterDescriptor final {
    std::uint32_t adapter_contract_version{kHostAdapterContractVersion};
    std::uint32_t frame_schema_version{kRuntimeContractVersion};
    EvidenceOrigin origin{EvidenceOrigin::Unknown};
    std::string name;
    bool synthetic_offline_only{false};
};

struct HostOptions final {
    std::size_t queue_capacity{64};
    std::size_t max_frames_per_tick{8};
    double max_queue_lag_s{0.250};
};

enum class HostState : std::uint8_t { Stopped, Running, Faulted };
enum class HostCode : std::uint8_t {
    Ok, InvalidConfiguration, InvalidAdapter, InvalidProvenance,
    RequiresStopped, NotRunning, Faulted, InputRejected,
    QueueOverflow, InvalidTickTime, TimeRegressed, StaleQueuedFrame,
    PipelineRejected
};
[[nodiscard]] std::string_view to_string(HostCode code) noexcept;
[[nodiscard]] std::string_view to_string(HostState state) noexcept;

struct HostStats final {
    std::uint64_t frames_queued{0};
    std::uint64_t frames_processed{0};
    std::uint64_t frames_model_evaluated{0};
    std::uint64_t frames_rejected{0};
    std::uint64_t frames_duplicated{0};
    std::uint64_t frames_primed{0};
    std::uint64_t ticks{0};
    std::uint64_t faults{0};
    std::size_t peak_queue_depth{0};
};

struct HostTick final {
    HostCode code{HostCode::NotRunning};
    std::size_t processed{0};
    std::optional<AlgorithmResult> last; // diagnostic offline result, not execution approval
};

// Single-threaded *offline* host: producer submits snapshots, scheduler drains
// at a bounded rate. No writer and no process/runtime connection API exists.
// Producer and scheduler MUST be serialized by caller. Not lock-free/thread-safe.
// A safety fault discards all queued frames and destroys live model state.
// Recovery requires stop() followed by start(), with a fresh priming frame.
class OfflineModHost final {
public:
    OfflineModHost(ProvenancePolicy policy, CoreConfig config,
                   AdapterDescriptor adapter, HostOptions options = {});
    OfflineModHost(const OfflineModHost&) = delete;
    OfflineModHost& operator=(const OfflineModHost&) = delete;

    [[nodiscard]] HostCode start();
    void stop() noexcept;
    [[nodiscard]] HostCode configure(ProvenancePolicy policy, CoreConfig config,
                                     AdapterDescriptor adapter, HostOptions options);
    [[nodiscard]] HostCode submit(RuntimeFrame frame);
    [[nodiscard]] HostTick tick(double now_s);

    [[nodiscard]] HostState state() const noexcept { return state_; }
    [[nodiscard]] HostCode last_fault() const noexcept { return last_fault_; }
    [[nodiscard]] const HostStats& stats() const noexcept { return stats_; }
    [[nodiscard]] std::size_t queued() const noexcept { return size_; }
    [[nodiscard]] std::optional<AlgorithmResult> last_result() const { return last_result_; }
    [[nodiscard]] double offline_reel_wear(const std::string& key) const noexcept;

    static constexpr bool kNativeWriteSupported = false;
    static constexpr bool kDurabilityWriteSupported = false;
    static constexpr bool kLiveInputSupported = false;
    static constexpr bool kBackgroundThreadStarted = false;

private:
    [[nodiscard]] HostCode check_configuration() const noexcept;
    void fail(HostCode why) noexcept;
    void clear_queue() noexcept;

    ProvenancePolicy policy_;
    CoreConfig config_;
    AdapterDescriptor adapter_;
    HostOptions options_;
    ContractValidator validator_;
    std::unique_ptr<OfflineAlgorithmPipeline> pipeline_;
    std::vector<std::optional<RuntimeFrame>> slots_;
    std::size_t head_{0};
    std::size_t tail_{0};
    std::size_t size_{0};
    std::optional<double> last_tick_s_;
    std::optional<AlgorithmResult> last_result_;
    HostStats stats_{};
    HostState state_{HostState::Stopped};
    HostCode last_fault_{HostCode::Ok};
};

} // namespace rf4::overload::v1
