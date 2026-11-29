#pragma once

#include <array>
#include <cstdint>
#include <optional>
#include <string>

namespace rf4::overload::v1 {

inline constexpr std::uint32_t kRuntimeContractVersion = 1;

// Matches the meaning of M3-D-2B contracts.py, not an RF4 memory layout.
// No pointers, addresses, process handles, hooks or game-specific offsets.
enum class EvidenceOrigin : std::uint8_t {
    Unknown,
    Synthetic,
    Historical,
    LiveUnverified,
};

enum class OverloadMode : std::uint8_t {
    Normal,
    FrictionA,
    FrictionB,
    LockB,
    LockC,
};

enum class CPhase : std::uint8_t {
    Idle,
    Charging,
    Burst,
    Decay,
    Cooldown,
};

struct RuntimeIdentity final {
    std::string fish_key;
    std::string fishing_set_key;
    std::string reel_key;
    double timestamp_s{-1.0};
    bool identity_unique{false};
    bool active_fight{false};
    bool focused{false};
    bool source_trusted{false};
};

struct LoadTelemetry final {
    double timestamp_s{-1.0};
    std::optional<double> load01;
    std::optional<double> heat01;
    std::optional<bool> slipping;
    std::optional<bool> locked;
    bool trusted{false};
    EvidenceOrigin origin{EvidenceOrigin::Unknown};
};

struct NativeCallEvidence final {
    std::string sample_id;
    double timestamp_s{-1.0};
    std::string source_module;
    std::uint64_t return_rva{0};
    bool module_base_verified{false};
    std::string dll_sha256;
    // 128-bit XMM snapshot is an offline data payload, NOT a writable register.
    std::array<std::uint8_t, 16> xmm1_16{};
    bool xmm1_present{false};
    std::string fish_key;
    std::string fishing_set_key;
    std::string reel_key;
    bool source_trusted{false};
    EvidenceOrigin origin{EvidenceOrigin::Unknown};
};

struct RuntimeFrame final {
    std::uint32_t schema_version{kRuntimeContractVersion};
    std::string sample_id;
    double timestamp_s{-1.0};
    RuntimeIdentity identity;
    LoadTelemetry load;
    NativeCallEvidence call;
};

// Stable outputs for M3-D-3B to populate. No field means native write permission.
struct ModeCommand final {
    OverloadMode mode{OverloadMode::Normal};
    CPhase phase{CPhase::Idle};
    double requested_multiplier{1.0};
    double raw_multiplier_target{1.0};
    double charge01{0.0};
};

struct WearQuote final {
    double stress01{0.0};
    double abstract_wear_delta{0.0};
    std::optional<double> abstract_reel_total;
};

struct ExecutionFeedback final {
    double requested_multiplier{1.0};
    std::optional<double> observed_effective_multiplier;
    std::optional<double> observed_native_fatigue_delta;
    bool write_performed{false};
    EvidenceOrigin evidence_origin{EvidenceOrigin::Unknown};
};

struct ExecutionProposal final {
    double requested_multiplier{1.0};
    std::optional<float> original_u;
    std::optional<float> hypothetical_u;
    std::optional<std::array<std::uint8_t, 16>> hypothetical_xmm1_16;
    bool verified_u_to_delta_f_mapping{false};
    bool native_write_performed{false};
};

}  // namespace rf4::overload::v1
