#pragma once

#include "rf4_mod/v1/client_read_adapter.hpp"

#include <cstdint>
#include <filesystem>
#include <optional>
#include <string>
#include <string_view>
#include <vector>

namespace rf4::mod::v1 {
// MF-1E hashes a user-specified ON-DISK file, not an in-process module.
// Matching bytes to a pinned catalog entry does NOT establish runtime provenance.
inline constexpr std::uint32_t kFingerprintContractVersion = 1;
inline constexpr std::size_t kMaxApprovedBuilds = 32;

enum class FingerprintCode : std::uint8_t {
    Ok, MissingFile, NotRegularFile, EmptyOrOversized, IoError,
    InvalidPe, UnsupportedMachine, ChangedDuringRead
};
[[nodiscard]] std::string_view to_string(FingerprintCode value) noexcept;

struct DiskImageFingerprint final {
    std::uint32_t contract_version{kFingerprintContractVersion};
    std::string sha256;
    std::uint64_t file_bytes{0};
    std::uint64_t pe_image_bytes{0};
    std::uint32_t pe_timestamp{0};
    std::uint16_t pe_machine{0};
    std::optional<std::string> file_version; // Windows VERSIONINFO, when available
    bool disk_file_checked{false};
    bool runtime_module_attested{false}; // ALWAYS false
};

struct FingerprintResult final {
    FingerprintCode code{FingerprintCode::IoError};
    std::optional<DiskImageFingerprint> fingerprint;
};

// SHA-256 of any ordinary file, including empty files (for known-answer tests).
// Zero process access and zero file modification.
[[nodiscard]] std::optional<std::string> sha256_file(const std::filesystem::path& file);
[[nodiscard]] FingerprintResult fingerprint_pe_file(const std::filesystem::path& file);

struct ApprovedClientBuild final {
    ClientBuildProfile profile;
    std::uint64_t disk_file_bytes{0}; // exact, optional if zero
    std::uint32_t pe_timestamp{0};     // exact, optional if zero
    std::optional<std::string> file_version; // exact if specified
};

enum class CatalogCode : std::uint8_t {
    Ok, InvalidEntry, DuplicateDigest, LimitReached, Sealed, NotSealed,
    InvalidFingerprint, NoMatch
};
[[nodiscard]] std::string_view to_string(CatalogCode code) noexcept;
struct CatalogMatch final {
    CatalogCode code{CatalogCode::NoMatch};
    std::optional<ClientBuildProfile> profile;
    bool disk_file_matched{false};
    bool runtime_attested{false}; // ALWAYS false
};

// Explicit allowlist, never learns a build from the file it is asked to check.
// Register trusted pinned values out of band; unlisted hashes are rejected.
class ClientBuildCatalog final {
public:
    [[nodiscard]] CatalogCode add(ApprovedClientBuild entry);
    [[nodiscard]] CatalogCode seal() noexcept;
    [[nodiscard]] CatalogMatch match(const DiskImageFingerprint& input) const;
    [[nodiscard]] std::size_t count() const noexcept { return entries_.size(); }
    [[nodiscard]] bool sealed() const noexcept { return sealed_; }
private:
    std::vector<ApprovedClientBuild> entries_;
    bool sealed_{false};
};
} // namespace rf4::mod::v1
