#pragma once
#include "rf4_mod/v1/mf1h4a_event_adapter.hpp"
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <optional>
#include <string>
#include <string_view>

namespace rf4::mod::v1 {
// Claims supplied by distinct collectors. Equality is useful for correlation,
// but is NOT an independent OS attestation. Legacy HUD JSONL has no process
// creation ticks and MUST NOT be silently furnished with these claims.
struct Mf1h4cProcessClaim {
    std::uint64_t pid{0};
    std::string creation_ticks, dll_sha256, collector_session;
};
enum class Mf1h4cReelKind : std::uint8_t {
    Ready, WidgetReady, Candidate, Revoked, Stopped
};
struct Mf1h4cReelEvent {
    Mf1h4cReelKind kind{Mf1h4cReelKind::Ready};
    Mf1h4cProcessClaim identity;
    std::uint64_t sequence{0}, host_ms{0}, binding_sequence{0};
    std::uint64_t widget{0}, selected_set{0}, reel{0}, model{0}, torpedo{0};
    std::string source_rva;
    bool candidate_only{false}, runtime_attested{false};
};
enum class Mf1h4cReadCode : std::uint8_t { Event, NoData, Fault };
struct Mf1h4cReelReadResult {
    Mf1h4cReadCode code{Mf1h4cReadCode::NoData};
    std::optional<Mf1h4cReelEvent> event;
};
// Passive, bounded, existing file only. No Frida/OS/process access.
class Mf1h4cReelLogSource final {
public:
    explicit Mf1h4cReelLogSource(std::filesystem::path path);
    [[nodiscard]] Mf1h4cReelReadResult read_event();
    [[nodiscard]] bool faulted() const noexcept {return fault_;}
    [[nodiscard]] std::string_view reason() const noexcept {return reason_;}
    [[nodiscard]] std::uint64_t offset() const noexcept {return offset_;}
    static constexpr bool kStartsFrida=false, kAuthenticatesRuntime=false,
                          kWritesMemory=false, kGameplayEnabled=false;
private:
    [[nodiscard]] Mf1h4cReelReadResult fail(std::string_view) noexcept;
    std::filesystem::path path_;
    std::ifstream in_;
    std::uint64_t offset_{0};
    bool fault_{false};
    std::string_view reason_{"OK"};
};
// Capture the exact HUD host monotonic timestamp from the event that produced
// the latest adapter frame without touching the frozen MF-1H-4A code.
class Mf1h4cHudTimeTap final : public IMf1h4aEventSource {
public:
    explicit Mf1h4cHudTimeTap(IMf1h4aEventSource& input):input_(input){}
    [[nodiscard]] Mf1h4aEventReadResult read_event() override {
        auto r=input_.read_event();
        last_ms_.reset();
        if(r.code==Mf1h4aEventReadCode::Event && r.event)
            last_ms_=r.event->host_monotonic_ms;
        return r;
    }
    [[nodiscard]] std::optional<std::uint64_t> last_event_ms() const noexcept {return last_ms_;}
private:
    IMf1h4aEventSource& input_;
    std::optional<std::uint64_t> last_ms_;
};
// Diagnostic-only association. It never returns a gameplay-capable root or
// mutates Mf1h3HudPacket::reel_via_resolver.
enum class Mf1h4cStatus : std::uint8_t {
    AwaitingReel, NeedWidget, NeedReel, MissingHudIdentity, HistoricalHud,
    ProcessMismatch, WidgetMismatch, SetMismatch, FishMismatch,
    ClockMismatch, StaleReel, CandidateJoined, Revoked, ReplayDenied,
    Invalid, Terminal
};
[[nodiscard]] std::string_view to_string(Mf1h4cStatus) noexcept;
struct Mf1h4cDiagnostic {
    std::uint64_t widget{0}, selected_set{0}, fish{0}, reel{0}, model{0}, torpedo{0};
    std::uint64_t hud_host_ms{0}, reel_host_ms{0};
    bool candidate_only{true}, runtime_attested{false}, gameplay_enabled{false};
};
class Mf1h4cCandidateJoin final {
public:
    void ingest_reel(const Mf1h4cReelEvent& event);
    [[nodiscard]] std::optional<Mf1h4cDiagnostic> correlate(
        const Mf1h3HudPacket& hud, std::uint64_t hud_monotonic_ms,
        const std::optional<Mf1h4cProcessClaim>& hud_claim);
    void source_fault() noexcept;
    [[nodiscard]] Mf1h4cStatus status() const noexcept {return status_;}
    [[nodiscard]] bool terminal() const noexcept {return terminal_;}
    static constexpr bool kAttestsRuntime=false, kWritesMemory=false,
                          kGameplayEnabled=false, kPromotesHistorical=false;
private:
    void clear_link() noexcept;
    std::optional<Mf1h4cProcessClaim> reel_claim_;
    std::uint64_t last_seq_{0}, last_ms_{0}, binding_seq_{0};
    std::uint64_t widget_{0},set_{0},reel_{0},model_{0},torpedo_{0},link_ms_{0};
    bool ready_{false}, terminal_{false};
    Mf1h4cStatus status_{Mf1h4cStatus::AwaitingReel};
    static constexpr std::uint64_t kFreshMs=1500;
};
} // namespace rf4::mod::v1
