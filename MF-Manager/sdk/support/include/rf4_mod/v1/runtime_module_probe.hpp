#pragma once

#include "rf4_mod/v1/binary_fingerprint.hpp"
#include "rf4_mod/v1/capture_lifecycle.hpp"

#include <cstdint>
#include <filesystem>
#include <optional>
#include <string>
#include <string_view>

namespace rf4::mod::v1 {

// MF-1G: short-lived Windows Toolhelp module metadata census. Never attaches a
// debugger, maps process memory, loads a DLL, installs a hook or edits a process.
// Process/module metadata + matching an on-disk file is NOT memory attestation.
inline constexpr std::uint32_t kRuntimeProbeAbiVersion = 1;

enum class RuntimeQueryCode : std::uint8_t {
    Ok, UnsupportedPlatform, InvalidRequest, ProcessNotFound,
    MultipleProcesses, ModuleNotFound, AccessDenied, ApiError
};
[[nodiscard]] std::string_view to_string(RuntimeQueryCode value) noexcept;

struct RuntimeModuleIdentity final {
    std::uint32_t pid{0};
    std::uint64_t process_creation_ticks{0}; // Windows FILETIME (100ns since 1601)
    std::uint64_t module_base{0};
    std::uint64_t module_image_bytes{0};
    std::filesystem::path disk_path;
};
struct RuntimeQueryResult final {
    RuntimeQueryCode code{RuntimeQueryCode::ApiError};
    std::optional<RuntimeModuleIdentity> module;
};

class IRuntimeModuleEnumerator {
public:
    virtual ~IRuntimeModuleEnumerator() = default;
    [[nodiscard]] virtual RuntimeQueryResult query(std::string_view process_exe,
                                                   std::string_view module_dll) const = 0;
};

// Windows x64: process metadata + loaded module list only. Linux/other: explicit
// UNSUPPORTED_PLATFORM. All OS handles are closed before query() returns.
class ToolhelpModuleEnumerator final : public IRuntimeModuleEnumerator {
public:
    [[nodiscard]] RuntimeQueryResult query(std::string_view process_exe,
                                           std::string_view module_dll) const override;
};

enum class RuntimeProbeCode : std::uint8_t {
    ObservedDiskMatchNotAttested, InvalidRequest, EnumerationFailed,
    InvalidObservation, DiskFingerprintFailed, ModuleImageSizeMismatch,
    CatalogDenied, ChangedDuringProbe
};
[[nodiscard]] std::string_view to_string(RuntimeProbeCode value) noexcept;

struct RuntimeProbeResult final {
    RuntimeProbeCode code{RuntimeProbeCode::EnumerationFailed};
    RuntimeQueryCode query_code{RuntimeQueryCode::ApiError};
    std::optional<RuntimeModuleIdentity> module;
    std::optional<DiskImageFingerprint> disk_fingerprint;
    std::optional<ClientBuildProfile> pinned_profile;
    bool os_module_observed{false};
    bool pinned_disk_file_matched{false};
    bool runtime_memory_attested{false}; // MF-1G ALWAYS false
    bool fish_reel_identity_verified{false}; // MF-1G ALWAYS false
    bool gameplay_live_read_allowed{false}; // MF-1G ALWAYS false
    bool native_write_allowed{false}; // MF-1G ALWAYS false
};

// The catalog is supplied by the caller and MUST be sealed with independently
// pinned build information. Never auto-approve hashes learned during a probe.
// Two metadata observations bracket disk inspection to reject changes during
// the probe, but do NOT prove in-memory module bytes equal the disk file.
class RuntimeModuleProbe final {
public:
    RuntimeModuleProbe(const IRuntimeModuleEnumerator& enumerator,
                       const ClientBuildCatalog& catalog) noexcept
        : enumerator_(enumerator), catalog_(catalog) {}
    [[nodiscard]] RuntimeProbeResult inspect(std::string_view process_exe,
                                             std::string_view module_dll) const;
    static constexpr bool kMemoryReading = false;
    static constexpr bool kInjection = false;
    static constexpr bool kLiveGameplayFeed = false;
    static constexpr bool kNativeWrite = false;
private:
    const IRuntimeModuleEnumerator& enumerator_;
    const ClientBuildCatalog& catalog_;
};

// Future read-only sampler ABI only. No production Fish/Reel memory reader is
// implemented. The adapter MUST quarantine all returned candidates until a
// separate, independently verified trust + cleanup protocol exists.
struct RuntimeReadOnlySourceDeclaration final {
    std::uint32_t abi_version{kRuntimeProbeAbiVersion};
    std::string source_id;
    bool may_read_other_process{true};
    bool writes_memory{false};
    bool injects_code{false};
};
struct RuntimeCandidateFrame final {
    RuntimeModuleIdentity claimed_runtime_identity;
    ClientSnapshot unverified_snapshot;
};
enum class RuntimeReadCode : std::uint8_t { NoData, UnverifiedFrame, Failure };
struct RuntimeReadResult final {
    RuntimeReadCode code{RuntimeReadCode::NoData};
    std::optional<RuntimeCandidateFrame> candidate;
};
class IRuntimeReadOnlySampler {
public:
    virtual ~IRuntimeReadOnlySampler() = default;
    [[nodiscard]] virtual RuntimeReadOnlySourceDeclaration declaration() const = 0;
    [[nodiscard]] virtual bool begin_observation(const RuntimeModuleIdentity& expected) = 0;
    [[nodiscard]] virtual RuntimeReadResult poll_candidate() = 0;
    virtual void request_stop() = 0;
    // Provider ACK alone is not Windows/Frida detach evidence.
    [[nodiscard]] virtual CaptureStopStatus check_stopped() = 0;
};

// This is an explicit compile-time boundary, not a sandbox or a policy bypass.
// Any real process reader still needs a separate, audited runtime admission
// mechanism before data is eligible for live gameplay processing.
struct RuntimeReadAdmissionPolicy final {
    static constexpr bool kUnverifiedCandidateToGameplay = false;
    static constexpr bool kNativeWrite = false;
    static constexpr bool kMemoryDurabilityWrite = false;
};

} // namespace rf4::mod::v1
