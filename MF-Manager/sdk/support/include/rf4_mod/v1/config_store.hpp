#pragma once

#include "rf4_mod/v1/framework.hpp"

#include <cstdint>
#include <optional>
#include <string>
#include <string_view>
#include <variant>
#include <vector>

namespace rf4::mod::v1 {

inline constexpr std::uint32_t kConfigContractVersion = 1;
inline constexpr std::size_t kMaxConfigEntries = 128;
using ConfigValue = std::variant<bool, std::int64_t, double, std::string>;

struct ConfigEntry final {
    std::string module_id;
    std::string key;
    ConfigValue value;
    bool operator==(const ConfigEntry&) const = default;
};

enum class ConfigCode : std::uint8_t {
    Ok, RequiresStopped, InvalidContract, TooManyEntries,
    InvalidName, DuplicateEntry, InvalidValue, RevisionMismatch
};
[[nodiscard]] std::string_view to_string(ConfigCode code) noexcept;

// Replaces the entire immutable runtime snapshot in one transaction. No JSON
// parsing, filesystem access, secret storage, or implicit live hot reload.
class ConfigStore final {
public:
    [[nodiscard]] ConfigCode replace(std::uint32_t contract_version,
                                     std::vector<ConfigEntry> next,
                                     FrameworkState framework_state,
                                     std::uint64_t expected_revision);
    [[nodiscard]] const std::vector<ConfigEntry>& entries() const noexcept { return entries_; }
    [[nodiscard]] std::optional<ConfigValue> get(std::string_view module,
                                                  std::string_view key) const;
    [[nodiscard]] std::uint64_t revision() const noexcept { return revision_; }
    [[nodiscard]] std::size_t size() const noexcept { return entries_.size(); }
private:
    std::vector<ConfigEntry> entries_;
    std::uint64_t revision_{0};
};
} // namespace rf4::mod::v1
