#pragma once

#include "rf4_mod/v1/config_schema.hpp"

#include <filesystem>
#include <string_view>

namespace rf4::mod::v1 {
inline constexpr std::uint32_t kConfigFileVersion = 1;
inline constexpr std::uintmax_t kMaxConfigFileBytes = 65536;
enum class ConfigFileCode : std::uint8_t {
    Ok, RequiresStopped, InvalidPath, NotFound, TooLarge,
    IoError, InvalidJson, UnsupportedVersion, SchemaRejected, StoreRejected
};
[[nodiscard]] std::string_view to_string(ConfigFileCode code) noexcept;
struct ConfigFileResult final {
    ConfigFileCode code{ConfigFileCode::Ok};
    SchemaCode schema{SchemaCode::Ok};
    ConfigCode store{ConfigCode::Ok};
};

// A bounded JSON V1 adapter. Only processes explicitly supplied local paths.
// Load validates the full file and per-module schema BEFORE a CAS store.replace;
// invalid input never modifies the prior config snapshot. The on-disk revision
// is informational, not an authorization token: the caller must supply CAS.
// Caller serializes I/O and must own a trusted, private config directory.
class ConfigFileService final {
public:
    [[nodiscard]] static ConfigFileResult load(
        const std::filesystem::path& path, ConfigStore& store,
        const ConfigSchemaRegistry& schema, FrameworkState state,
        std::uint64_t expected_revision);
    [[nodiscard]] static ConfigFileResult save(
        const std::filesystem::path& path, const ConfigStore& store,
        const ConfigSchemaRegistry& schema, FrameworkState state);
    static constexpr bool kHotReload = false;
    static constexpr bool kRemoteInput = false;
};
} // namespace rf4::mod::v1
