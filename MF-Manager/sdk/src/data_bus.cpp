#include "rf4_mod/v1/data_bus.hpp"

#include <algorithm>
#include <cmath>
#include <limits>
#include <utility>

namespace rf4::mod::v1 {
namespace {
bool valid_id(std::string_view s) noexcept {
    if (s.empty() || s.size() > 64) return false;
    for (unsigned char c : s) {
        if (!((c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') ||
            c == '_' || c == '.' || c == '-')) return false;
    }
    return true;
}
}
std::string_view to_string(BusCode c) noexcept {
    switch (c) {
    case BusCode::Ok: return "OK";
    case BusCode::RequiresStopped: return "REQUIRES_STOPPED";
    case BusCode::NotRunning: return "NOT_RUNNING";
    case BusCode::Faulted: return "FAULTED";
    case BusCode::InvalidId: return "INVALID_ID";
    case BusCode::InvalidEnvelope: return "INVALID_ENVELOPE";
    case BusCode::SourceLimitReached: return "SOURCE_LIMIT_REACHED";
    case BusCode::SubscriberLimitReached: return "SUBSCRIBER_LIMIT_REACHED";
    case BusCode::SourceExists: return "SOURCE_EXISTS";
    case BusCode::UnknownSource: return "UNKNOWN_SOURCE";
    case BusCode::NonSyntheticDenied: return "NON_SYNTHETIC_DENIED";
    case BusCode::SequenceRegression: return "SEQUENCE_REGRESSION";
    case BusCode::TimeRegression: return "TIME_REGRESSION";
    case BusCode::QueueFull: return "QUEUE_FULL";
    case BusCode::DeliveryFailure: return "DELIVERY_FAILURE";
    case BusCode::ReentrantDispatch: return "REENTRANT_DISPATCH";
    case BusCode::UnknownSubscription: return "UNKNOWN_SUBSCRIPTION";
    }
    return "UNKNOWN_BUS_CODE";
}
std::string_view to_string(BusState s) noexcept {
    switch (s) {
    case BusState::Stopped: return "STOPPED";
    case BusState::Running: return "RUNNING_SYNTHETIC_ONLY";
    case BusState::Faulted: return "FAULTED";
    }
    return "UNKNOWN_BUS_STATE";
}
BusCode DataBus::register_source(std::string id, DataOrigin admitted) {
    if (state_ != BusState::Stopped) return BusCode::RequiresStopped;
    if (!valid_id(id)) return BusCode::InvalidId;
    if (std::any_of(sources_.begin(), sources_.end(), [&](const auto& x){ return x.id == id; }))
        return BusCode::SourceExists;
    if (sources_.size() >= kMaxDataSources) return BusCode::SourceLimitReached;
    if(admitted!=DataOrigin::Synthetic && admitted!=DataOrigin::LiveUnverified) return BusCode::NonSyntheticDenied;
    sources_.push_back({std::move(id), admitted, {}, {}});
    return BusCode::Ok;
}
BusCode DataBus::subscribe(std::string topic, Callback cb) {
    if (state_ != BusState::Stopped) return BusCode::RequiresStopped;
    if (!valid_id(topic) || !cb) return BusCode::InvalidId;
    if (subscription_count() >= kMaxDataSubscribers) return BusCode::SubscriberLimitReached;
    subscriptions_.push_back({std::move(topic), std::move(cb), {}, 0, true});
    return BusCode::Ok;
}
DataBus::SubscriptionResult DataBus::subscribe_owned(std::string owner,
                                                      std::string topic, Callback cb) {
    if (state_ == BusState::Faulted) return {BusCode::Faulted, 0};
    if (dispatching_) return {BusCode::ReentrantDispatch, 0};
    if (!valid_id(owner) || !valid_id(topic) || !cb) return {BusCode::InvalidId, 0};
    if (subscription_count() >= kMaxDataSubscribers ||
        next_subscription_token_ == 0 ||
        next_subscription_token_ == std::numeric_limits<SubscriptionToken>::max())
        return {BusCode::SubscriberLimitReached, 0};
    const auto token = next_subscription_token_;
    subscriptions_.push_back({std::move(topic), std::move(cb), std::move(owner), token, true});
    ++next_subscription_token_;
    return {BusCode::Ok, token};
}
void DataBus::prune() noexcept {
    if (!dispatching_) {
        subscriptions_.erase(std::remove_if(subscriptions_.begin(), subscriptions_.end(),
            [](const auto& s) { return !s.active; }), subscriptions_.end());
    }
}
BusCode DataBus::unsubscribe(SubscriptionToken token) noexcept {
    if (!token) return BusCode::UnknownSubscription;
    for (auto& s : subscriptions_) {
        if (s.token == token && s.active) {
            s.active = false;
            prune();
            return BusCode::Ok;
        }
    }
    return BusCode::UnknownSubscription;
}
std::size_t DataBus::unsubscribe_owner(std::string_view owner) noexcept {
    std::size_t removed = 0;
    for (auto& s : subscriptions_) {
        if (s.active && !s.owner.empty() && s.owner == owner) {
            s.active = false; ++removed;
        }
    }
    prune();
    return removed;
}
std::size_t DataBus::subscription_count() const noexcept {
    return static_cast<std::size_t>(std::count_if(subscriptions_.begin(), subscriptions_.end(),
        [](const auto& s) { return s.active; }));
}

std::size_t DataBus::discard_source(std::string_view source) noexcept {
    const auto before=queue_.size();
    queue_.erase(std::remove_if(queue_.begin(),queue_.end(),[&](const auto& q){return q.envelope.source_id==source;}),queue_.end());
    return before-queue_.size();
}
BusCode DataBus::start() {
    if (state_ != BusState::Stopped) return BusCode::RequiresStopped;
    queue_.clear();
    stats_ = {};
    failed_owners_.clear();
    last_fault_ = BusCode::Ok;
    for (auto& source : sources_) { source.sequence.reset(); source.time.reset(); }
    state_ = BusState::Running;
    return BusCode::Ok;
}
void DataBus::stop() noexcept {
    queue_.clear();
    state_ = BusState::Stopped;
    dispatching_ = false;
}
void DataBus::fault(BusCode reason) noexcept {
    last_fault_ = reason;
    state_ = BusState::Faulted;
    queue_.clear();
    ++stats_.dispatch_failures;
}
BusCode DataBus::publish(DataEnvelope e) {
    if (state_ != BusState::Running)
        return state_ == BusState::Faulted ? BusCode::Faulted : BusCode::NotRunning;
    if (dispatching_) { ++stats_.rejected; return BusCode::ReentrantDispatch; }
    if (e.contract_version != kDataContractVersion || !valid_id(e.source_id) ||
        !valid_id(e.topic) || !std::isfinite(e.timestamp_s) || e.timestamp_s < 0.0 ||
        !std::isfinite(e.scalar)) {
        ++stats_.rejected;
        return BusCode::InvalidEnvelope;
    }
    auto it = std::find_if(sources_.begin(), sources_.end(),
        [&](const auto& x){ return x.id == e.source_id; });
    if (it == sources_.end()) { ++stats_.rejected; return BusCode::UnknownSource; }
    if(e.origin!=it->admitted || (e.origin==DataOrigin::LiveUnverified &&
       (!e.provenance || e.provenance->session.empty() || !e.provenance->pid ||
        e.provenance->dll_sha256.size()!=64 || e.provenance->creation_ticks.empty()))) {
        ++stats_.rejected;return BusCode::NonSyntheticDenied;
    }
    if (it->sequence && e.sequence <= *it->sequence) {
        ++stats_.rejected; return BusCode::SequenceRegression;
    }
    if (it->time && e.timestamp_s < *it->time) {
        ++stats_.rejected; return BusCode::TimeRegression;
    }
    if (queue_.size() >= kMaxDataQueue) { fault(BusCode::QueueFull); return BusCode::QueueFull; }
    queue_.push_back({std::move(e),next_subscription_token_});
    it->sequence = queue_.back().envelope.sequence;
    it->time = queue_.back().envelope.timestamp_s;
    ++stats_.published;
    stats_.high_watermark = std::max(stats_.high_watermark, queue_.size());
    return BusCode::Ok;
}
BusCode DataBus::dispatch() {
    if (state_ != BusState::Running)
        return state_ == BusState::Faulted ? BusCode::Faulted : BusCode::NotRunning;
    if (dispatching_) return BusCode::ReentrantDispatch;
    dispatching_ = true;
    while (!queue_.empty()) {
        auto item = std::move(queue_.front());
        queue_.pop_front();
        for (const auto& sub : subscriptions_) {
            if (!sub.active || sub.topic != item.envelope.topic || (sub.token && sub.token>=item.ceiling)) continue;
            try { sub.cb(item.envelope); }
            catch (...) {
                if(sub.owner.empty()) {
                    dispatching_=false;fault(BusCode::DeliveryFailure);return BusCode::DeliveryFailure;
                }
                const auto owner=sub.owner;
                if(std::find(failed_owners_.begin(),failed_owners_.end(),owner)==failed_owners_.end())
                    failed_owners_.push_back(owner);
                (void)unsubscribe_owner(owner);
                ++stats_.dispatch_failures;
                continue;
            }
            ++stats_.delivered;
        }
    }
    dispatching_ = false;
    prune();
    return BusCode::Ok;
}
} // namespace rf4::mod::v1
