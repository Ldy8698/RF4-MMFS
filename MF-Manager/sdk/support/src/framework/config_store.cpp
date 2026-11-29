#include "rf4_mod/v1/config_store.hpp"

#include <algorithm>
#include <cmath>
#include <utility>
#include <tuple>

namespace rf4::mod::v1 {
namespace {
bool valid_name(std::string_view s) noexcept {
    if (s.empty() || s.size() > 64) return false;
    for (const unsigned char c : s) {
        if (!((c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') ||
              c == '_' || c == '.' || c == '-')) return false;
    }
    return true;
}
bool valid_value(const ConfigValue& value) {
    if (const auto* x = std::get_if<double>(&value)) return std::isfinite(*x);
    if (const auto* s = std::get_if<std::string>(&value))
        return s->size() <= 256 && s->find('\0') == std::string::npos;
    return true;
}
}
std::string_view to_string(ConfigCode c) noexcept {
    switch (c) {
    case ConfigCode::Ok: return "OK";
    case ConfigCode::RequiresStopped: return "REQUIRES_STOPPED";
    case ConfigCode::InvalidContract: return "INVALID_CONTRACT";
    case ConfigCode::TooManyEntries: return "TOO_MANY_ENTRIES";
    case ConfigCode::InvalidName: return "INVALID_NAME";
    case ConfigCode::DuplicateEntry: return "DUPLICATE_ENTRY";
    case ConfigCode::InvalidValue: return "INVALID_VALUE";
    case ConfigCode::RevisionMismatch: return "REVISION_MISMATCH";
    }
    return "UNKNOWN_CONFIG_CODE";
}
ConfigCode ConfigStore::replace(std::uint32_t contract_version,
                                std::vector<ConfigEntry> next,
                                FrameworkState framework_state,
                                std::uint64_t expected_revision) {
    if (framework_state != FrameworkState::Stopped) return ConfigCode::RequiresStopped;
    if (contract_version != kConfigContractVersion) return ConfigCode::InvalidContract;
    if (expected_revision != revision_) return ConfigCode::RevisionMismatch;
    if (next.size() > kMaxConfigEntries) return ConfigCode::TooManyEntries;
    for (const auto& e : next) {
        if (!valid_name(e.module_id) || !valid_name(e.key)) return ConfigCode::InvalidName;
        if (!valid_value(e.value)) return ConfigCode::InvalidValue;
    }
    std::sort(next.begin(), next.end(), [](const auto& a, const auto& b) {
        return std::tie(a.module_id, a.key) < std::tie(b.module_id, b.key);
    });
    for (std::size_t i = 1; i < next.size(); ++i) {
        if (next[i-1].module_id == next[i].module_id && next[i-1].key == next[i].key)
            return ConfigCode::DuplicateEntry;
    }
    if (next != entries_) {
        entries_ = std::move(next);
        ++revision_;
    }
    return ConfigCode::Ok;
}
std::optional<ConfigValue> ConfigStore::get(std::string_view module,
                                            std::string_view key) const {
    for (const auto& e : entries_) {
        if (e.module_id == module && e.key == key) return e.value;
    }
    return std::nullopt;
}
} // namespace rf4::mod::v1
