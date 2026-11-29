#pragma once

#include "rf4_mod/v1/mf1h_live_sampler.hpp"

#include <cstdint>
#include <optional>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

namespace rf4::mod::v1 {

// MF-1H-2. Models the evidence-supported, REVERSE Fish->FishingSet link,
// rather than assuming Widget->Fish/Widget->Reel fields or three DLL root slots.
// This module still cannot discover RF4 object roots by itself.
// Candidate observations NEVER authorize native gameplay processing.

struct Mf1h2PinnedChain final {
    std::string build_id;
    std::string disk_sha256;
    std::string layout_id;
    std::string evidence_reference; // externally reviewed artifact, NOT auto-approved
    std::uint32_t widget_set_offset{0};
    std::uint32_t fish_set_offset{0};
    std::uint32_t fish_state_offset{0};
    std::uint32_t active_fish_state{0};
};

enum class Mf1h2Origin : std::uint8_t {
    Unknown, Historical, Synthetic, LiveUnverified
};

struct Mf1h2RootObservation final {
    Mf1h2Origin origin{Mf1h2Origin::Unknown};
    std::string source_id;
    std::string session_id;
    std::uint64_t sequence{0};
    std::uint64_t widget{0};
    std::uint64_t fish{0};
    std::uint64_t fishing_set{0};
    // Reel comes from an external, as-yet-unattested FishingSet interface resolver;
    // it is NOT assumed to be a raw field in Widget or FishingSet.
    std::uint64_t reel_via_resolver{0};
    // All values are candidate addresses, not proof of unique/current selection.
};

enum class Mf1h2RootsCode : std::uint8_t { Frame, NoData, Fault };
struct Mf1h2RootsResult final {
    Mf1h2RootsCode code{Mf1h2RootsCode::NoData};
    std::optional<Mf1h2RootObservation> observation;
};

// Future adapter point for already-existing HUD client research. No Frida agent,
// native Hook, DLL scan, memory write or invented root resolver is implemented.
class IMf1h2RootFeed {
public:
    virtual ~IMf1h2RootFeed() = default;
    [[nodiscard]] virtual Mf1h2RootsResult next() = 0;
};

enum class Mf1h2Status : std::uint8_t {
    Ready, ProbeDenied, ChainNotPinned, ChangedModule, OpenDenied,
    NotRunning, RootFeedFault, MemoryReadFault, NonLiveSource,
    MissingObject, InconsistentGraph, InactiveFish, Priming, ReplayDenied
};
[[nodiscard]] std::string_view to_string(Mf1h2Status code) noexcept;

class Mf1h2LinkedSampler final : public IRuntimeReadOnlySampler {
public:
    Mf1h2LinkedSampler(IRuntimeModuleEnumerator& modules,
                       IMf1hMemoryReader& memory,
                       IMf1h2RootFeed& roots,
                       RuntimeProbeResult pinned_probe,
                       Mf1h2PinnedChain pinned_chain) noexcept;
    ~Mf1h2LinkedSampler() override { request_stop(); }
    [[nodiscard]] RuntimeReadOnlySourceDeclaration declaration() const override;
    [[nodiscard]] bool begin_observation(const RuntimeModuleIdentity& expected) override;
    [[nodiscard]] RuntimeReadResult poll_candidate() override;
    void request_stop() override;
    [[nodiscard]] CaptureStopStatus check_stopped() override;
    [[nodiscard]] Mf1h2Status last_status() const noexcept { return status_; }
    static constexpr bool kGameplayFeed=false;
    static constexpr bool kRuntimeImageAttested=false;
    static constexpr bool kNativeWrites=false;
private:
    [[nodiscard]] bool pinned() const noexcept;
    [[nodiscard]] bool same_module(const RuntimeModuleIdentity& id) const noexcept;
    [[nodiscard]] bool fresh_module() const;
    [[nodiscard]] bool exact_u64(std::uint64_t base, std::uint32_t offset,
                                 std::uint64_t& out);
    [[nodiscard]] bool exact_u32(std::uint64_t base, std::uint32_t offset,
                                 std::uint32_t& out);
    static bool same_roots(const Mf1h2RootObservation& a,
                           const Mf1h2RootObservation& b) noexcept;
    void fail(Mf1h2Status status) noexcept;
    IRuntimeModuleEnumerator& modules_;
    IMf1hMemoryReader& memory_;
    IMf1h2RootFeed& roots_;
    RuntimeProbeResult probe_;
    Mf1h2PinnedChain chain_;
    std::optional<Mf1h2RootObservation> previous_;
    std::uint64_t last_source_seq_{0};
    std::string current_source_id_;
    std::string current_session_id_;
    std::vector<std::pair<std::string,std::string>> seen_sessions_;
    std::uint64_t output_seq_{0};
    bool running_{false};
    Mf1h2Status status_{Mf1h2Status::NotRunning};
};

} // namespace rf4::mod::v1
