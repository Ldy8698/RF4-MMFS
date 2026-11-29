#pragma once

#include "rf4_mod/v1/client_read_adapter.hpp"
#include "rf4_mod/v1/framework.hpp"

namespace rf4::mod::v1 {

// Static MF-1A module wrapper for MF-1D offline snapshots.
// The external caller provides fixture values. Nothing is sampled from RF4.
// Framework stop/pause calls on_stop, which drops all adapter session state.
class OfflineClientAdapterModule final : public IModule {
public:
    OfflineClientAdapterModule(DataBus& bus, ClientBuildProfile profile,
                               double max_sample_gap_s = 1.5);
    [[nodiscard]] bool on_start() override;
    void on_stop() override;
    [[nodiscard]] bool on_tick(double now_s) override;
    [[nodiscard]] ReadAdapterResult submit_fixture(const ClientSnapshot& snapshot);
    [[nodiscard]] ReadAdapterState adapter_state() const noexcept;
    [[nodiscard]] ReadAdapterCode last_adapter_fault() const noexcept;
    [[nodiscard]] const ReadAdapterStats& stats() const noexcept;
    static constexpr bool kGameProcessAttached = false;
    static constexpr bool kNativeWriteEnabled = false;
private:
    DataBus& bus_;
    OfflineClientReadAdapter adapter_;
};
} // namespace rf4::mod::v1
