#pragma once

#include "rf4_mod/v1/runtime_module_probe.hpp"

#include <cstddef>
#include <cstdint>
#include <optional>
#include <string>
#include <string_view>

namespace rf4::mod::v1 {

// MF-1H: a tightly bounded, externally configured READ-ONLY candidate sampler.
// This is not an in-memory PE attestor, an injection framework or a gameplay feed.
// Absolutely no RF4-specific offsets are guessed or bundled.
inline constexpr std::uint32_t kMf1hSamplerAbiVersion = 1;

struct Mf1hPinnedLayout final {
    std::string build_id;
    std::string disk_sha256;
    std::string layout_id;
    // All three root slots must be independently established for a specific DLL.
    std::uint64_t widget_slot_rva{0};
    std::uint64_t selected_set_slot_rva{0};
    std::uint64_t selected_fish_slot_rva{0};
    // All links are offsets from independently identified object addresses.
    std::uint32_t widget_set_offset{0};
    std::uint32_t widget_reel_offset{0};
    std::uint32_t widget_fish_offset{0};
    std::uint32_t set_reel_offset{0};
    std::uint32_t fish_state_offset{0};
    std::uint32_t active_fish_state{0};
};

struct Mf1hGraphObservation final {
    std::uint64_t widget{0};
    std::uint64_t selected_set{0};
    std::uint64_t widget_set{0};
    std::uint64_t selected_fish{0};
    std::uint64_t widget_fish{0};
    std::uint64_t reel_via_set{0};
    std::uint64_t reel_via_widget{0};
    std::uint32_t fish_state{0};
};

// Real Windows implementation uses OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION |
// PROCESS_VM_READ) + ReadProcessMemory. Never requests process write/injection rights.
// It verifies PID creation FILETIME when opening and before every read; closes
// its OWN HANDLE on stop. It does not claim external injector/Frida detach.
class IMf1hMemoryReader {
public:
    virtual ~IMf1hMemoryReader() = default;
    [[nodiscard]] virtual bool open_checked(std::uint32_t pid,
                                            std::uint64_t creation_ticks) = 0;
    [[nodiscard]] virtual bool read_exact(std::uint64_t address, void* dst,
                                          std::size_t bytes) = 0;
    virtual void close() noexcept = 0;
    [[nodiscard]] virtual bool is_open() const noexcept = 0;
};

class Mf1hWindowsMemoryReader final : public IMf1hMemoryReader {
public:
    Mf1hWindowsMemoryReader() = default;
    ~Mf1hWindowsMemoryReader() override { close(); }
    Mf1hWindowsMemoryReader(const Mf1hWindowsMemoryReader&) = delete;
    Mf1hWindowsMemoryReader& operator=(const Mf1hWindowsMemoryReader&) = delete;
    [[nodiscard]] bool open_checked(std::uint32_t pid,
                                    std::uint64_t creation_ticks) override;
    [[nodiscard]] bool read_exact(std::uint64_t address, void* dst,
                                  std::size_t bytes) override;
    void close() noexcept override;
    [[nodiscard]] bool is_open() const noexcept override { return process_ != nullptr; }
    static constexpr bool kNativeWrites = false;
    static constexpr bool kInjection = false;
private:
    void* process_{nullptr};
    std::uint64_t creation_ticks_{0};
};

enum class Mf1hCode : std::uint8_t {
    Ok, InvalidPinnedProbe, LayoutNotPinned, UnsupportedOrAccessDenied,
    NotRunning, ChangedProcessIdentity, MemoryReadFailed, UnstableRoots,
    InvalidObjectGraph, Priming, NoActiveFish
};
[[nodiscard]] std::string_view to_string(Mf1hCode code) noexcept;

// Never connects to ReadProviderSession or A/B/C core. Even on a matching
// graph, results remain RuntimeReadCode::UnverifiedFrame / LiveUnverified.
class Mf1hLiveSampler final : public IRuntimeReadOnlySampler {
public:
    Mf1hLiveSampler(IRuntimeModuleEnumerator& enumerator,
                    IMf1hMemoryReader& memory, RuntimeProbeResult pinned,
                    Mf1hPinnedLayout layout) noexcept;
    ~Mf1hLiveSampler() override { request_stop(); }
    [[nodiscard]] RuntimeReadOnlySourceDeclaration declaration() const override;
    [[nodiscard]] bool begin_observation(const RuntimeModuleIdentity& expected) override;
    [[nodiscard]] RuntimeReadResult poll_candidate() override;
    void request_stop() override;
    [[nodiscard]] CaptureStopStatus check_stopped() override;
    [[nodiscard]] Mf1hCode last_code() const noexcept { return last_code_; }
    static constexpr bool kGameplayFeed = false;
    static constexpr bool kNativeWrites = false;
    static constexpr bool kRuntimeMemoryAttested = false;
private:
    [[nodiscard]] bool layout_pinned() const noexcept;
    [[nodiscard]] bool probe_pinned() const noexcept;
    [[nodiscard]] bool observe_roots(std::uint64_t& widget,
                                     std::uint64_t& set,
                                     std::uint64_t& fish);
    [[nodiscard]] bool read_pointer(std::uint64_t addr, std::uint64_t& value);
    [[nodiscard]] bool read_state(std::uint64_t addr, std::uint32_t& value);
    [[nodiscard]] bool observe_graph(Mf1hGraphObservation& graph);
    [[nodiscard]] static bool same_identity(const RuntimeModuleIdentity& a,
                                            const RuntimeModuleIdentity& b) noexcept;
    [[nodiscard]] static bool same_graph(const Mf1hGraphObservation& a,
                                         const Mf1hGraphObservation& b) noexcept;
    void fault(Mf1hCode code) noexcept;
    IRuntimeModuleEnumerator& enumerator_;
    IMf1hMemoryReader& memory_;
    RuntimeProbeResult pinned_;
    Mf1hPinnedLayout layout_;
    std::optional<Mf1hGraphObservation> previous_;
    std::uint64_t sequence_{0};
    bool running_{false};
    Mf1hCode last_code_{Mf1hCode::NotRunning};
};

} // namespace rf4::mod::v1
