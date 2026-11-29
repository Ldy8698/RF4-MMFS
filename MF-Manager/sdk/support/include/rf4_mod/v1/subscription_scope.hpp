#pragma once
#include "rf4_mod/v1/data_bus.hpp"
#include <string>
#include <vector>

namespace rf4::mod::v1 {
// A module-owned group of diagnostic subscriptions. The DataBus MUST outlive
// this object. Register in on_start() and clear in on_stop(); runtime coordinator
// may start the bus before the modules, so scoped registration is allowed while
// Running unless dispatch is active. Safe revocation during callback dispatch.
// Pausing destroys subscriptions, and resuming must re-register them.
class SubscriptionScope final {
public:
    SubscriptionScope(DataBus& bus, std::string owner) : bus_(&bus), owner_(std::move(owner)) {}
    SubscriptionScope(const SubscriptionScope&) = delete;
    SubscriptionScope& operator=(const SubscriptionScope&) = delete;
    ~SubscriptionScope() { clear(); }
    [[nodiscard]] BusCode add(std::string topic, DataBus::Callback cb);
    void clear() noexcept;
    [[nodiscard]] std::size_t active_tokens() const noexcept { return tokens_.size(); }
private:
    DataBus* bus_;
    std::string owner_;
    std::vector<DataBus::SubscriptionToken> tokens_;
};
} // namespace rf4::mod::v1
