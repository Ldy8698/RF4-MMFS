#pragma once
#include "rf4_mod/v1/mf1h4c_reel_candidate.hpp"
#include <cstddef>
#include <cstdint>
#include <filesystem>
#include <optional>
#include <string>

namespace rf4::mod::v1 {
// MF-1H-4E-2: consume existing logs only. This is a diagnostic evidence
// replay, NOT live source promotion, runtime attestation, or gameplay input.
struct Mf1h4e2SmfEvidence {
    std::uint64_t fish{0}, selected_set{0}, host_ms{0};
    double s{0}, m{0}, f{0};
};
// A typed, future-facing diagnostic bridge. LiveUnverified is an untrusted
// source classification; even a correlated result is NEVER runtime attestation.
struct Mf1h4e2CandidateResult {
    Mf1h4cStatus status{Mf1h4cStatus::AwaitingReel};
    std::optional<Mf1h4cDiagnostic> roots;
    std::optional<Mf1h4e2SmfEvidence> smf;
    bool candidate_only{true}, runtime_attested{false}, gameplay_enabled{false};
};
class Mf1h4e2DiagnosticPipeline final {
public:
    void ingest_reel(const Mf1h4cReelEvent& e) {joiner_.ingest_reel(e);}
    [[nodiscard]] Mf1h4e2CandidateResult correlate(
        const Mf1h3HudPacket& hud, std::uint64_t hud_ms,
        const std::optional<Mf1h4cProcessClaim>& hud_claim,
        const std::optional<Mf1h4e2SmfEvidence>& smf = std::nullopt);
    void source_fault() noexcept {joiner_.source_fault();}
    [[nodiscard]] bool terminal() const noexcept {return joiner_.terminal();}
    [[nodiscard]] Mf1h4cStatus status() const noexcept {return joiner_.status();}
    static constexpr bool kAttestsRuntime=false,kWritesMemory=false,kGameplayEnabled=false;
private:
    Mf1h4cCandidateJoin joiner_;
};
struct Mf1h4e2Report {
    std::uint64_t reel_events{0}, reel_ready{0}, reel_widget_ready{0};
    std::uint64_t reel_candidates{0}, reel_revoked{0};
    std::uint64_t unique_links{0}, widget_switches{0};
    std::uint64_t hud_frames{0}, hud_smf_frames{0}, historical_join_denied{0};
    std::uint64_t reel_pid{0};
    std::string reel_session, reel_creation_ticks;
    std::string reel_end{"NOT_READ"}, hud_end{"NOT_PROVIDED"};
    std::optional<Mf1h4e2SmfEvidence> last_hud_smf;
    bool replay_invalid{false};
    bool candidate_only{true}, live_join_attested{false};
    bool gameplay_enabled{false}, writes_memory{false};
    bool os_detach_attested{false}, worker_exit_attested{false};
};
class Mf1h4e2OfflineReplay final {
public:
    // The HUD argument is optional. When provided it is ALWAYS classified
    // Historical regardless of externally claimed identity or timestamps.
    [[nodiscard]] static Mf1h4e2Report run(
        const std::filesystem::path& reel_jsonl,
        const std::optional<std::filesystem::path>& hud_jsonl = std::nullopt);
    static constexpr bool kStartsFrida=false, kReadsProcess=false;
    static constexpr bool kWritesMemory=false, kGameplayEnabled=false;
    static constexpr bool kAttestsRuntime=false, kPromotesHistorical=false;
};
} // namespace rf4::mod::v1
