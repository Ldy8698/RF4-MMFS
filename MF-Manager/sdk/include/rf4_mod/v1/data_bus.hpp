#pragma once

#include <cstddef>
#include <cstdint>
#include <deque>
#include <functional>
#include <optional>
#include <string>
#include <string_view>
#include <vector>
#include <map>

namespace rf4::mod::v1 {
inline constexpr std::uint32_t kDataContractVersion = 1;
inline constexpr std::size_t kMaxDataSources = 32;
inline constexpr std::size_t kMaxDataSubscribers = 64;
inline constexpr std::size_t kMaxDataQueue = 256;

enum class DataOrigin : std::uint8_t { Synthetic, Historical, LiveUnverified };
struct ReadOnlyProvenance final {
    std::string environment, session, creation_ticks, dll_sha256, phase;
    std::uint64_t pid{0}, hook_rva{0}, physical_sequence{0};
    std::map<std::string,std::uint64_t> module_generations;
    std::map<std::string,std::uint64_t> object_addresses;
};
struct DataEnvelope final {
    std::uint32_t contract_version{kDataContractVersion};
    std::string source_id;
    std::string topic;
    std::uint64_t sequence{0}; // per source; strictly increasing
    double timestamp_s{0}; // per source; nondecreasing
    double scalar{0}; // purely diagnostic; not automatically a gameplay load
    DataOrigin origin{DataOrigin::Synthetic};
    std::optional<ReadOnlyProvenance> provenance;
};

enum class BusState : std::uint8_t { Stopped, Running, Faulted };
enum class BusCode : std::uint8_t {
    Ok, RequiresStopped, NotRunning, Faulted, InvalidId, InvalidEnvelope,
    SourceLimitReached, SubscriberLimitReached, SourceExists, UnknownSource,
    NonSyntheticDenied, SequenceRegression, TimeRegression, QueueFull, DeliveryFailure,
    ReentrantDispatch, UnknownSubscription
};
[[nodiscard]] std::string_view to_string(BusCode code) noexcept;
[[nodiscard]] std::string_view to_string(BusState state) noexcept;
struct BusStats final {
    std::uint64_t published{0};
    std::uint64_t delivered{0};
    std::uint64_t rejected{0};
    std::uint64_t dispatch_failures{0};
    std::size_t high_watermark{0};
};

// Diagnostic bus; explicitly registered LiveUnverified transport is read-only, not object authority. In-process publishers are NOT authenticated and
// this API must never act as a game-input provenance authority.
class DataBus final {
public:
    using Callback = std::function<void(const DataEnvelope&)>;
    [[nodiscard]] BusCode register_source(std::string id, DataOrigin admitted = DataOrigin::Synthetic);
    [[nodiscard]] BusCode subscribe(std::string topic, Callback cb);
    using SubscriptionToken = std::uint64_t;
    struct SubscriptionResult { BusCode code{BusCode::Ok}; SubscriptionToken token{0}; };
    // Named subscriptions are explicitly owned. Modules may register them in
    // on_start() while Running (but not during dispatch), and revoke them from
    // on_stop(). This is not an identity-authentication permission. The old
    // MF-1B anonymous subscribe() remains Stopped-only.
    [[nodiscard]] SubscriptionResult subscribe_owned(std::string owner,
                                                      std::string topic, Callback cb);
    [[nodiscard]] BusCode unsubscribe(SubscriptionToken token) noexcept;
    [[nodiscard]] std::size_t unsubscribe_owner(std::string_view owner) noexcept;
    [[nodiscard]] std::size_t subscription_count() const noexcept;
    [[nodiscard]] BusCode start();
    std::size_t discard_source(std::string_view source) noexcept;
    [[nodiscard]] std::vector<std::string> take_failed_owners() {auto result=std::move(failed_owners_);failed_owners_.clear();return result;}

    void stop() noexcept;
    [[nodiscard]] BusCode publish(DataEnvelope envelope);
    [[nodiscard]] BusCode dispatch();
    [[nodiscard]] BusState state() const noexcept { return state_; }
    [[nodiscard]] BusCode last_fault() const noexcept { return last_fault_; }
    [[nodiscard]] const BusStats& stats() const noexcept { return stats_; }
    [[nodiscard]] std::size_t pending() const noexcept { return queue_.size(); }
    [[nodiscard]] std::size_t source_count() const noexcept { return sources_.size(); }
    static constexpr bool kAuthenticatesSources = false;
    static constexpr bool kLiveDataEnabled = true; // explicit readonly transport admission only
    static constexpr bool kNativeWriteEnabled = false;
private:
    struct Source { std::string id; DataOrigin admitted{DataOrigin::Synthetic}; std::optional<std::uint64_t> sequence; std::optional<double> time; };
    struct Subscription {
        std::string topic;
        Callback cb;
        std::string owner;
        SubscriptionToken token{0};
        bool active{true};
    };
    void prune() noexcept;
    void fault(BusCode reason) noexcept;
    std::vector<Source> sources_;
    std::vector<Subscription> subscriptions_;
    struct Queued {DataEnvelope envelope; SubscriptionToken ceiling;};
    std::deque<Queued> queue_;
    std::vector<std::string> failed_owners_;

    BusState state_{BusState::Stopped};
    BusCode last_fault_{BusCode::Ok};
    BusStats stats_{};
    bool dispatching_{false};
    SubscriptionToken next_subscription_token_{1};
};
} // namespace rf4::mod::v1

