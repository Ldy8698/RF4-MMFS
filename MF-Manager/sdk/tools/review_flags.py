from pathlib import Path
p=Path(r'E:\RF4-Go-Project\RF4-OverloadFish_System\research\MOD-FRAMEWORK\mf3/rf4-candidate/include/rf4_mod/v1/data_bus.hpp');s=p.read_text().replace('static constexpr bool kLiveDataEnabled = false;', 'static constexpr bool kLiveDataEnabled = true; // explicit readonly transport admission only');p.write_text(s)
p=p.parents[3]/'tools/native_dependencies.py';s=p.read_text().replace("expected_probe_exit='IDENTITY_REQUIRED'", "expected_probe_exit='HOST_START_FAILURE_NO_RESOURCE_ACK'");p.write_text(s)
