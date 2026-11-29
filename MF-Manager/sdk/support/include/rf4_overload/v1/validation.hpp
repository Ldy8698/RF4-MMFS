#pragma once

#include "rf4_overload/v1/contracts.hpp"

#include <cstdint>
#include <string>
#include <string_view>

namespace rf4::overload::v1 {

// Game version provenance is an injected POLICY, not hardcoded into native core.
// Even matching a policy never grants RF4 memory-write permission.
struct ProvenancePolicy final {
    std::string module_name;
    std::string dll_sha256;
    std::uint64_t target_return_rva{0};
    double max_age_s{0.250};
};

enum class ValidationCode : std::uint8_t {
    Accepted,
    PolicyInvalid,
    SchemaVersionUnsupported,
    SampleIdInvalid,
    FrameTimeInvalid,
    IdentityTimeInvalid,
    IdentityStaleOrFuture,
    LoadTimeInvalid,
    LoadStaleOrFuture,
    CallTimeInvalid,
    CallStaleOrFuture,
    IdentityKeysInvalid,
    IdentityNotTrusted,
    NonSyntheticInputNotSupported,
    TelemetrySourceNotTrusted,
    CallSampleMismatch,
    CallIdentityMismatch,
    CallsiteProvenanceRejected,
    LoadUnknownOrOutOfRange,
    HeatUnknownOrOutOfRange,
    SlipOrLockUnknown,
    Xmm1Not128Bits,
    InvalidConfig,
    AlgorithmNotPorted,
};

[[nodiscard]] std::string_view to_string(ValidationCode code) noexcept;
[[nodiscard]] std::string_view to_string(EvidenceOrigin origin) noexcept;

// Pure offline synthetic validator. It cannot attest live RF4 telemetry.
class ContractValidator final {
public:
    explicit ContractValidator(ProvenancePolicy policy);
    [[nodiscard]] ValidationCode validate(const RuntimeFrame& frame) const noexcept;

private:
    ProvenancePolicy policy_;
};

}  // namespace rf4::overload::v1
