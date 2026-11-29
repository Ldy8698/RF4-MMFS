#pragma once

#include "rf4_mod/v1/client_read_adapter.hpp"

#include <cstddef>
#include <cstdint>
#include <optional>
#include <string>
#include <string_view>

namespace rf4::mod::v1 {

// MF-1F is a CONTROL PLANE for simulated / archive capture, NOT a game reader.
// External process access, injection, hooks and writes are intentionally absent.
inline constexpr std::uint32_t kCaptureControlAbiVersion = 1;

enum class CaptureEndpointKind : std::uint8_t {
    SyntheticFixture, HistoricalArchive, UnverifiedProcess
};
struct CaptureEndpointDescriptor final {
    std::uint32_t abi_version{kCaptureControlAbiVersion};
    std::string endpoint_id;
    CaptureEndpointKind kind{CaptureEndpointKind::SyntheticFixture};
    bool accesses_game_process{false};
    bool writes_game_memory{false};
    bool claims_runtime_attestation{false};
};

struct CaptureEnvelope final {
    std::uint64_t generation{0};
    ClientSnapshot snapshot;
};
enum class CapturePollCode : std::uint8_t { Frame, NoData, Failure };
struct CapturePollResult final {
    CapturePollCode code{CapturePollCode::NoData};
    CaptureEnvelope envelope;
};
enum class CaptureStopStatus : std::uint8_t { Pending, Confirmed, Failed };

// The stop request and the stop confirmation MUST be different operations.
// An endpoint is NOT considered detached just because request_stop returned.
class ICaptureEndpoint {
public:
    virtual ~ICaptureEndpoint() = default;
    [[nodiscard]] virtual CaptureEndpointDescriptor descriptor() const = 0;
    [[nodiscard]] virtual bool begin(std::uint64_t generation) = 0;
    [[nodiscard]] virtual CapturePollResult poll() = 0;
    virtual void request_stop() = 0;
    [[nodiscard]] virtual CaptureStopStatus check_stopped() = 0;
};

enum class CaptureControlState : std::uint8_t {
    Stopped, Running, Stopping, FaultedClean, CleanupUnconfirmed
};
enum class CaptureControlCode : std::uint8_t {
    Ok, NoData, HistoricalQuarantined, NotRunning, AlreadyRunning,
    InvalidDescriptor, UnsafeEndpoint, InvalidClock, StartFailed,
    EndpointFailure, SessionMismatch, SequenceRegression, TimestampInvalid,
    SilenceTimeout, LiveSourceDenied, StopRequested, AwaitingStopAck,
    StopConfirmed, StopAckFailed, StopAckTimeout, FaultedRequiresReset,
    CleanupUnconfirmed
};
[[nodiscard]] std::string_view to_string(CaptureControlCode code) noexcept;
[[nodiscard]] std::string_view to_string(CaptureControlState state) noexcept;

struct CaptureControlStats final {
    std::uint64_t polled{0};
    std::uint64_t synthetic_frames{0};
    std::uint64_t historical_quarantined{0};
    std::uint64_t faults{0};
    std::uint64_t clean_stops{0};
    std::uint64_t unconfirmed_stops{0};
};
struct CaptureControlResult final {
    CaptureControlCode code{CaptureControlCode::NotRunning};
    // Only offline synthetic observations are ever forwarded. Never live data.
    std::optional<ClientSnapshot> synthetic;
};
struct CaptureControlOptions final {
    double silence_timeout_s{1.5};
    double stop_ack_timeout_s{2.0};
    double maximum_frame_age_s{1.0};
};

// Single-threaded. The caller provides an explicitly monotonic clock.
// No background threads or hidden detach. On cleanup timeout, the instance is
// terminal; an operator must resolve the external cleanup uncertainty first.
class CaptureLifecycleSupervisor final {
public:
    explicit CaptureLifecycleSupervisor(ICaptureEndpoint& endpoint,
                                        CaptureControlOptions options = {});
    [[nodiscard]] CaptureControlCode start(double now_s);
    [[nodiscard]] CaptureControlResult service(double now_s);
    [[nodiscard]] CaptureControlCode request_stop(double now_s);
    // Allowed only after a stop was positively acknowledged following a fault.
    [[nodiscard]] CaptureControlCode reset_fault() noexcept;

    [[nodiscard]] CaptureControlState state() const noexcept { return state_; }
    [[nodiscard]] CaptureControlCode fault_reason() const noexcept { return fault_; }
    [[nodiscard]] const CaptureControlStats& stats() const noexcept { return stats_; }
    [[nodiscard]] std::uint64_t generation() const noexcept { return generation_; }
    [[nodiscard]] bool confirmed_clean_stop() const noexcept {
        return state_ == CaptureControlState::Stopped ||
               state_ == CaptureControlState::FaultedClean;
    }
    static constexpr bool kGameProcessAccess = false;
    static constexpr bool kNativeWrite = false;
    static constexpr bool kRuntimeAttestation = false;
private:
    [[nodiscard]] CaptureControlCode begin_shutdown(double now_s, CaptureControlCode cause);
    [[nodiscard]] CaptureControlCode progress_shutdown(double now_s);
    [[nodiscard]] bool valid_clock(double now_s) const noexcept;

    ICaptureEndpoint& endpoint_;
    CaptureControlOptions options_;
    CaptureControlState state_{CaptureControlState::Stopped};
    CaptureControlCode fault_{CaptureControlCode::Ok};
    CaptureControlStats stats_{};
    CaptureEndpointKind endpoint_kind_{CaptureEndpointKind::SyntheticFixture};
    std::uint64_t generation_{0};
    std::uint64_t last_sequence_{0};
    double start_s_{0};
    double last_clock_s_{-1};
    double last_observation_s_{0};
    double stop_requested_s_{0};
};

} // namespace rf4::mod::v1
