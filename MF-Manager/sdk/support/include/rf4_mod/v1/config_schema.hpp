#pragma once

#include "rf4_mod/v1/config_store.hpp"

#include <cstddef>
#include <cstdint>
#include <string>
#include <string_view>
#include <vector>

namespace rf4::mod::v1 {
inline constexpr std::uint32_t kConfigSchemaVersion = 1;
enum class ConfigType : std::uint8_t { Boolean, Integer, Floating, Text };
struct ConfigRule final {
    std::string module_id;
    std::string key;
    ConfigType type{ConfigType::Text};
    bool required{false};
    // Numerical limits for integer/floating; max_text_bytes for Text.
    double minimum{-1.0e100};
    double maximum{1.0e100};
    std::size_t max_text_bytes{256};
};
enum class SchemaCode : std::uint8_t {
    Ok, InvalidRule, DuplicateRule, RuleLimit, UnknownEntry,
    MissingRequired, TypeMismatch, OutOfRange
};
[[nodiscard]] std::string_view to_string(SchemaCode c) noexcept;
struct SchemaCheck final {
    SchemaCode code{SchemaCode::Ok};
    std::string module_id;
    std::string key;
};

// A strict, explicit allow-list for module settings. A schema is registered
// only during framework construction and is not hot-swapped during gameplay.
class ConfigSchemaRegistry final {
public:
    [[nodiscard]] SchemaCode add(ConfigRule rule);
    [[nodiscard]] SchemaCheck validate(const std::vector<ConfigEntry>& entries) const;
    [[nodiscard]] std::size_t size() const noexcept { return rules_.size(); }
private:
    std::vector<ConfigRule> rules_;
};
} // namespace rf4::mod::v1
