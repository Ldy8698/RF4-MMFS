#pragma once
#include "rf4_mod/v1/mf1h4a_event_adapter.hpp"
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <string_view>

namespace rf4::mod::v1 {
// Passive reader of the *existing HUD production JSONL log*, in follow mode.
// Does not create a Frida session, scan a process, discover objects, or
// authenticate game runtime. Caller MUST supply provenance separately.
// Replay/file input cannot be promoted to a trusted live gameplay feed.
class Mf1h4bHudLogSource final : public IMf1h4aEventSource {
public:
    explicit Mf1h4bHudLogSource(std::filesystem::path path);
    [[nodiscard]] Mf1h4aEventReadResult read_event() override;
    [[nodiscard]] bool faulted() const noexcept { return fault_; }
    [[nodiscard]] std::uint64_t offset() const noexcept { return offset_; }
    [[nodiscard]] std::string_view reason() const noexcept { return reason_; }
    static constexpr bool kStartsAgent=false, kAttestsRuntime=false,
                          kDiscoversReel=false, kGameplayEnabled=false,
                          kWritesMemory=false;
private:
    [[nodiscard]] Mf1h4aEventReadResult fail(std::string_view reason) noexcept;
    std::filesystem::path path_;
    std::ifstream in_;
    std::uint64_t offset_{0};
    bool fault_{false};
    std::string_view reason_{"OK"};
};
} // namespace rf4::mod::v1
