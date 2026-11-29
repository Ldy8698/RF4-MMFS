#pragma once

#include "rf4_mod/v1/framework.hpp"
#include "rf4_overload/v1/host.hpp"

namespace rf4::mod::v1 {

// Bridges the framework to the *existing* M3-D-3D offline host.
// This is not an RF4 game adapter and does not expose any write capability.
class OfflineCoreModule final : public IModule {
public:
    OfflineCoreModule(rf4::overload::v1::ProvenancePolicy p,
                      rf4::overload::v1::CoreConfig c,
                      rf4::overload::v1::AdapterDescriptor a,
                      rf4::overload::v1::HostOptions o = {});

    [[nodiscard]] bool on_start() override;
    void on_stop() override;
    [[nodiscard]] bool on_tick(double now_s) override;
    [[nodiscard]] rf4::overload::v1::HostCode submit_synthetic(
        rf4::overload::v1::RuntimeFrame f);
    [[nodiscard]] const rf4::overload::v1::HostStats& stats() const noexcept;
    [[nodiscard]] rf4::overload::v1::HostState state() const noexcept;
    [[nodiscard]] rf4::overload::v1::HostCode last_host_code() const noexcept;
    [[nodiscard]] double abstract_wear(std::string_view reel_id) const;

    static constexpr bool kNativeWriteEnabled = false;
    static constexpr bool kLiveInputEnabled = false;

private:
    rf4::overload::v1::OfflineModHost host_;
    rf4::overload::v1::HostCode last_code_{rf4::overload::v1::HostCode::NotRunning};
};

} // namespace rf4::mod::v1
