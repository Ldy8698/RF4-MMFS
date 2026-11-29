#pragma once
#include "rf4_mod/v1/mf1h2_linked_sampler.hpp"
#include <cstdint>
#include <optional>
#include <string>
#include <string_view>
#include <vector>

namespace rf4::mod::v1 {
// Only a C++ adapter contract. Real HUD discovery/transport is not supplied.
struct Mf1h3FishClaim {
    std::uint64_t fish{0}, fishing_set_from_fish{0};
    std::uint32_t state{0};
};
struct Mf1h3HudPacket {
    Mf1h2Origin origin{Mf1h2Origin::Unknown};
    std::string source_id, session_id;
    std::uint64_t sequence{0};
    RuntimeModuleIdentity claimed_module{};
    std::string build_id, dll_sha256, layout_id;
    std::uint64_t widget{0}, selected_set{0}, reel_via_resolver{0};
    std::vector<Mf1h3FishClaim> fish_candidates;
};
enum class Mf1h3ReadCode : std::uint8_t { Frame, NoData, Fault };
struct Mf1h3ReadResult {
    Mf1h3ReadCode code{Mf1h3ReadCode::NoData};
    std::optional<Mf1h3HudPacket> packet;
};
class IMf1h3HudObserver {
public:
    virtual ~IMf1h3HudObserver() = default;
    [[nodiscard]] virtual Mf1h3ReadResult capture() = 0;
};
struct Mf1h3Pin {
    RuntimeModuleIdentity expected_module{};
    std::string source_id, build_id, dll_sha256, layout_id, evidence_reference;
    std::uint32_t active_state{0};
};
enum class Mf1h3Status : std::uint8_t {
    Ready, NotConfigured, NoData, SourceFault, MissingPacket, NonLive,
    WrongBuildOrProcess, BadRoots, NoFish, AmbiguousFish, DuplicateSequence,
    OldSession, CandidateLimit
};
[[nodiscard]] std::string_view to_string(Mf1h3Status) noexcept;
class Mf1h3HudSourceBridge final : public IMf1h2RootFeed {
public:
    Mf1h3HudSourceBridge(IMf1h3HudObserver&, Mf1h3Pin) noexcept;
    [[nodiscard]] Mf1h2RootsResult next() override;
    [[nodiscard]] Mf1h3Status last_status() const noexcept { return status_; }
    [[nodiscard]] bool terminal() const noexcept { return terminal_; }
    static constexpr bool kGameplayEnabled=false, kAuthenticatesRuntime=false;
    static constexpr bool kDiscoversObjects=false, kWritesMemory=false;
private:
    [[nodiscard]] bool configured() const noexcept;
    [[nodiscard]] bool metadata_matches(const Mf1h3HudPacket&) const noexcept;
    [[nodiscard]] Mf1h2RootsResult fail(Mf1h3Status) noexcept;
    IMf1h3HudObserver& source_;
    Mf1h3Pin pin_;
    Mf1h3Status status_{Mf1h3Status::NotConfigured};
    std::string current_session_;
    std::vector<std::string> seen_sessions_;
    std::uint64_t last_sequence_{0};
    bool terminal_{false};
};
} // namespace rf4::mod::v1
