#pragma once

#include "rf4_mod/v1/data_bus.hpp"

#include <cstdint>
#include <optional>
#include <string>
#include <string_view>

namespace rf4::mod::v1 {

// MF-1D only consumes OFFLINE VALUE SNAPSHOTS. It cannot inspect GameAssembly,
// validate a real binary, dereference game pointers, or attest provenance.
inline constexpr std::uint32_t kClientAdapterContractVersion = 1;
inline constexpr std::string_view kSyntheticAdapterSource = "rf4.fixture.adapter";
inline constexpr std::string_view kSyntheticAdapterTopic = "rf4.adapter.synthetic.load";

enum class SnapshotOrigin : std::uint8_t {
    SyntheticFixture, HistoricalArchive, LiveUnverified
};

struct ClientBuildProfile final {
    std::uint32_t contract_version{kClientAdapterContractVersion};
    std::string build_id;                 // symbolic, offline catalog ID
    std::string gameassembly_sha256;      // EXPECTED hash, not a checked real DLL
    std::string layout_id;                // symbolic versioned layout, no offsets
    std::uint64_t module_image_bytes{0}; // expected offline fixture metadata
};

struct ClientIdentitySnapshot final {
    std::string fish_key;
    std::string fishing_set_key;
    std::string reel_key;
    bool unique_match{false};
    bool graph_consistent{false}; // synthetic assertion, NOT verified at runtime
    bool active_fight{false};
    bool focused{false};
};

struct ClientTelemetrySnapshot final {
    std::optional<int> raw_drag_gear; // 0..29, NOT proof of lock or load
    std::optional<double> heat01;
    std::optional<bool> slipping;
    std::optional<bool> locked;
    std::optional<double> candidate_load01; // synthetic-only; not real fish force
};

struct ClientSnapshot final {
    std::uint32_t contract_version{kClientAdapterContractVersion};
    SnapshotOrigin origin{SnapshotOrigin::SyntheticFixture};
    std::string build_id;
    std::string gameassembly_sha256;
    std::string layout_id;
    std::uint64_t module_image_bytes{0};
    std::uint64_t sequence{0};
    double timestamp_s{-1};
    ClientIdentitySnapshot identity;
    ClientTelemetrySnapshot telemetry;
};

enum class ReadAdapterState : std::uint8_t { Stopped, Priming, Ready, Faulted };
enum class ReadAdapterCode : std::uint8_t {
    Ok, Primed, Reprimed, InvalidProfile, RequiresStopped, NotRunning,
    Faulted, LiveDenied, HistoricalQuarantined, VersionMismatch,
    InvalidIdentity, InvalidTelemetry, InvalidTimestamp, SequenceRegression,
    TimeRegression, StaleGap, InvalidTickTime, FutureDiagnostic,
    StaleDiagnostic, BusPublishFailed, NoPendingDiagnostic
};
[[nodiscard]] std::string_view to_string(ReadAdapterState state) noexcept;
[[nodiscard]] std::string_view to_string(ReadAdapterCode code) noexcept;

struct ReadAdapterStats final {
    std::uint64_t received{0};
    std::uint64_t ready{0};
    std::uint64_t primed{0};
    std::uint64_t identity_switches{0};
    std::uint64_t quarantined{0};
    std::uint64_t rejected{0};
    std::uint64_t faults{0};
    std::uint64_t published{0};
};

struct NormalizedClientSnapshot final {
    std::uint64_t sequence{0};
    double timestamp_s{0};
    ClientIdentitySnapshot identity;
    ClientTelemetrySnapshot telemetry;
    SnapshotOrigin origin{SnapshotOrigin::SyntheticFixture};
    bool eligible_for_live_core{false}; // ALWAYS false in MF-1D
    bool version_attested{false};       // ALWAYS false without real image validation
};

struct ReadAdapterResult final {
    ReadAdapterCode code{ReadAdapterCode::NotRunning};
    std::optional<NormalizedClientSnapshot> normalized;
};

// Pure single-threaded offline normalization. No file IO, process handles,
// hooks, background threads, native writes or DLL loading.
// A fault clears all pending observations. Recovery requires explicit stop()+start().
class OfflineClientReadAdapter final {
public:
    explicit OfflineClientReadAdapter(ClientBuildProfile profile,
                                      double max_sample_gap_s = 1.5);
    [[nodiscard]] ReadAdapterCode start();
    void stop() noexcept;
    [[nodiscard]] ReadAdapterResult ingest(const ClientSnapshot& snapshot);
    // Publishes ONLY a synthetic diagnostic scalar to a pre-registered offline bus.
    // The adapter never delivers client snapshots into the A/B/C algorithm pipeline.
    // now_s MUST use the same monotonic clock as snapshot.timestamp_s.
    // Refuses diagnostics older than 250 ms or ahead of the scheduler clock.
    [[nodiscard]] ReadAdapterCode publish_pending_diagnostic(DataBus& bus, double now_s);
    [[nodiscard]] ReadAdapterState state() const noexcept { return state_; }
    [[nodiscard]] ReadAdapterCode last_fault() const noexcept { return last_fault_; }
    [[nodiscard]] const ReadAdapterStats& stats() const noexcept { return stats_; }
    [[nodiscard]] bool has_pending_diagnostic() const noexcept { return pending_.has_value(); }
    static constexpr bool kLiveReadEnabled = false;
    static constexpr bool kNativeWriteEnabled = false;
    static constexpr bool kDurabilityWriteEnabled = false;
    static constexpr bool kAuthenticatesBuildHash = false;
    static constexpr bool kFeedsGameplayPipeline = false;
private:
    [[nodiscard]] bool valid_profile() const noexcept;
    void fail(ReadAdapterCode reason) noexcept;
    ClientBuildProfile profile_;
    double max_sample_gap_s_{1.5};
    ReadAdapterState state_{ReadAdapterState::Stopped};
    ReadAdapterCode last_fault_{ReadAdapterCode::Ok};
    ReadAdapterStats stats_{};
    std::optional<std::uint64_t> previous_sequence_;
    std::optional<double> previous_time_s_;
    std::optional<ClientIdentitySnapshot> active_identity_;
    std::optional<NormalizedClientSnapshot> pending_;
};

} // namespace rf4::mod::v1
