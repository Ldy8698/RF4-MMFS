#pragma once

#include <cstdint>

namespace rf4::overload::v1 {

enum class ConfigError : std::uint8_t {
    None,
    NonFiniteOrNegative,
    InvalidCaps,
    InvalidThreshold,
    InvalidThresholdOrder,
    ExpectedPositive,
};

struct CoreConfig final {
    // Candidate defaults from m3d1/config.py, NOT final RF4 balance.
    double friction_a_cap{2.0};
    double friction_b_cap{3.5};
    double lock_b_cap{5.0};
    double lock_c_cap{12.0};

    double friction_load_min{0.30};
    double friction_heat_min{0.35};
    double friction_b_load_min{0.70};
    double friction_b_heat_min{0.75};
    double friction_b_hold_s{6.0};
    double lock_b_load_min{0.65};
    double lock_c_load_min{0.90};
    double c_charge_s{25.0};
    double c_burst_s{12.0};
    double c_decay_s{6.0};
    double c_cooldown_s{60.0};

    double friction_ramp_s{12.0};
    double lock_ramp_s{12.0};
    double rise_per_s{1.8};
    double c_rise_per_s{5.0};
    double fall_per_s{5.0};
    double max_dt_s{1.0};

    // Abstract wear units, NOT native reel durability.
    double wear_base_per_s{0.000005};
    double wear_power{2.2};
    double stress_rise_per_s{0.05};
    double stress_decay_per_s{0.02};
    double stress_wear_alpha{2.0};
    double friction_a_wear_penalty{1.0};
    double friction_b_wear_penalty{1.8};
    double lock_b_wear_penalty{3.0};
    double lock_c_wear_penalty{9.0};

    [[nodiscard]] ConfigError validate() const noexcept;
};

}  // namespace rf4::overload::v1
