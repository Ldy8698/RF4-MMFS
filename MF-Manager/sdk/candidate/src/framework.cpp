#include "rf4_mod/v1/framework.hpp"

#include <algorithm>
#include <cmath>
#include <functional>
#include <utility>
#include <stdexcept>

namespace rf4::mod::v1 {
namespace {
bool valid_id(std::string_view id) noexcept {
    if (id.empty() || id.size() > 64) return false;
    for (const unsigned char c : id) {
        if (!((c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '_' ||
              c == '.' || c == '-')) return false;
    }
    return true;
}
} // namespace
std::string_view to_string(FrameworkCode c) noexcept {
    switch (c) {
    case FrameworkCode::Ok: return "OK";
    case FrameworkCode::RequiresStopped: return "REQUIRES_STOPPED";
    case FrameworkCode::NoModules: return "NO_MODULES";
    case FrameworkCode::InvalidManifest: return "INVALID_MANIFEST";
    case FrameworkCode::DuplicateModule: return "DUPLICATE_MODULE";
    case FrameworkCode::ModuleLimitReached: return "MODULE_LIMIT_REACHED";
    case FrameworkCode::CapabilityDenied: return "CAPABILITY_DENIED";
    case FrameworkCode::MissingDependency: return "MISSING_DEPENDENCY";
    case FrameworkCode::DependencyCycle: return "DEPENDENCY_CYCLE";
    case FrameworkCode::StartFailure: return "START_FAILURE";
    case FrameworkCode::TickFailure: return "TICK_FAILURE";
    case FrameworkCode::InvalidTickTime: return "INVALID_TICK_TIME";
    case FrameworkCode::TimeRegression: return "TIME_REGRESSION";
    case FrameworkCode::NotRunning: return "NOT_RUNNING";
    case FrameworkCode::Faulted: return "FAULTED_RESTART_REQUIRED";
    case FrameworkCode::RequiresRunning: return "REQUIRES_RUNNING";
    case FrameworkCode::RequiresPaused: return "REQUIRES_PAUSED";
    case FrameworkCode::UnknownModule: return "UNKNOWN_MODULE";
    case FrameworkCode::DependencyRunning: return "DEPENDENCY_RUNNING";
    case FrameworkCode::ResourceUnconfirmed: return "RESOURCE_UNCONFIRMED";
    }
    return "UNKNOWN_FRAMEWORK_CODE";
}
std::string_view to_string(FrameworkState s) noexcept {
    switch (s) {
    case FrameworkState::Stopped: return "STOPPED";
    case FrameworkState::Running: return "RUNNING_OFFLINE_ONLY";
    case FrameworkState::Faulted: return "FAULTED";
    case FrameworkState::Paused: return "PAUSED_ALL_MODULES_STOPPED";
    }
    return "UNKNOWN_FRAMEWORK_STATE";
}
std::optional<std::size_t> FrameworkHost::find(std::string_view id) const noexcept {
    for (std::size_t i = 0; i < entries_.size(); ++i) {
        if (entries_[i].manifest.id == id) return i;
    }
    return std::nullopt;
}
FrameworkCode FrameworkHost::register_module(ModuleManifest m,
                                               std::unique_ptr<IModule> module) {
    if (state_ != FrameworkState::Stopped) return FrameworkCode::RequiresStopped;
    if (!module || m.api_version != kFrameworkApiVersion || !valid_id(m.id) ||
        m.dependencies.size() > kMaxModules) return FrameworkCode::InvalidManifest;
    if (find(m.id)) return FrameworkCode::DuplicateModule;
    if (entries_.size() >= kMaxModules) return FrameworkCode::ModuleLimitReached;
    for (const auto& dep : m.dependencies) {
        if (!valid_id(dep) || dep == m.id) return FrameworkCode::InvalidManifest;
    }
    entries_.push_back({std::move(m), std::move(module)});
    return FrameworkCode::Ok;
}
FrameworkCode FrameworkHost::resolve_order() {
    resolved_.clear();
    start_order_names_.clear();
    if (entries_.empty()) return FrameworkCode::NoModules;
    for (const auto& e : entries_) {
        // Never allow live/native capabilities even if explicitly requested.
        if ((e.manifest.requested_capabilities & ~kAllowedOfflineCapabilities) != 0)
            return FrameworkCode::CapabilityDenied;
    }
    std::vector<std::uint8_t> marks(entries_.size(), 0);
    FrameworkCode result = FrameworkCode::Ok;
    std::function<void(std::size_t)> visit = [&](std::size_t i) {
        if (result != FrameworkCode::Ok) return;
        if (marks[i] == 1) { result = FrameworkCode::DependencyCycle; return; }
        if (marks[i] == 2) return;
        marks[i] = 1;
        for (const auto& dep : entries_[i].manifest.dependencies) {
            auto match = find(dep);
            if (!match) { result = FrameworkCode::MissingDependency; return; }
            visit(*match);
            if (result != FrameworkCode::Ok) return;
        }
        marks[i] = 2;
        resolved_.push_back(i);
    };
    for (std::size_t i = 0; i < entries_.size(); ++i) visit(i);
    if (result != FrameworkCode::Ok) { resolved_.clear(); return result; }
    for (auto i : resolved_) start_order_names_.push_back(entries_[i].manifest.id);
    return FrameworkCode::Ok;
}
void FrameworkHost::cleanup_entry(std::size_t i) noexcept {
    try { entries_[i].module->on_stop(); } catch (...) { resources_confirmed_=false; }
    try { if (cleanup_ && !cleanup_(entries_[i].manifest.id)) resources_confirmed_=false; }
    catch (...) { resources_confirmed_=false; }
}
void FrameworkHost::rollback() noexcept {
    for(auto it=started_.rbegin();it!=started_.rend();++it) {
        cleanup_entry(*it);
        entries_[*it].state=ModuleState::Stopped;
    }
    started_.clear(); previous_tick_s_.reset();
}
bool FrameworkHost::depends_on(std::size_t entry,std::size_t target) const {
    for(const auto& dep:entries_[entry].manifest.dependencies) {
        const auto d=find(dep);
        if(d && (*d==target || depends_on(*d,target))) return true;
    }
    return false;
}
void FrameworkHost::isolate(std::size_t i) noexcept {
    for(auto it=resolved_.rbegin();it!=resolved_.rend();++it) {
        if(*it!=i && entries_[*it].state==ModuleState::Running && depends_on(*it,i)) {
            cleanup_entry(*it);entries_[*it].state=ModuleState::Blocked;
            started_.erase(std::remove(started_.begin(),started_.end(),*it),started_.end());
        }
    }
    if(entries_[i].state==ModuleState::Running) cleanup_entry(i);
    entries_[i].state=ModuleState::Failed;
    started_.erase(std::remove(started_.begin(),started_.end(),i),started_.end());
    ++stats_.faults;
    if(!resources_confirmed_) { rollback();state_=FrameworkState::Faulted; }
}
ModuleState FrameworkHost::module_state(std::string_view id) const {
    const auto i=find(id);if(!i) throw std::invalid_argument("UNKNOWN_MODULE");
    return entries_[*i].state;
}
FrameworkCode FrameworkHost::start_module(std::string_view id) {
    if(state_!=FrameworkState::Running) return FrameworkCode::NotRunning;
    if(!resources_confirmed_) return FrameworkCode::ResourceUnconfirmed;
    const auto i=find(id);if(!i) return FrameworkCode::UnknownModule;
    auto& entry=entries_[*i];if(entry.state==ModuleState::Running) return FrameworkCode::Ok;
    for(const auto& dep:entry.manifest.dependencies) {
        const auto d=find(dep);
        if(!d || entries_[*d].state!=ModuleState::Running) {
            entry.state=ModuleState::Blocked;return FrameworkCode::MissingDependency;
        }
    }
    bool ok=false;try {ok=entry.module->on_start();}catch(...){}
    if(!ok) {
        cleanup_entry(*i);entry.state=ModuleState::Failed;++stats_.faults;
        if(!resources_confirmed_) {rollback();state_=FrameworkState::Faulted;}
        return FrameworkCode::StartFailure;
    }
    entry.state=ModuleState::Running;started_.push_back(*i);
    // Keep reverse shutdown dependent-safe after an independent restart.
    std::sort(started_.begin(),started_.end(),[&](auto a,auto b){
        return std::find(resolved_.begin(),resolved_.end(),a)<std::find(resolved_.begin(),resolved_.end(),b);
    });
    return FrameworkCode::Ok;
}
FrameworkCode FrameworkHost::stop_module(std::string_view id) {
    if(state_!=FrameworkState::Running) return FrameworkCode::NotRunning;
    const auto i=find(id);if(!i) return FrameworkCode::UnknownModule;
    for(auto n:started_) if(n!=*i && depends_on(n,*i)) return FrameworkCode::DependencyRunning;
    if(entries_[*i].state==ModuleState::Running) cleanup_entry(*i);
    entries_[*i].state=ModuleState::Stopped;
    started_.erase(std::remove(started_.begin(),started_.end(),*i),started_.end());
    if(!resources_confirmed_) {rollback();state_=FrameworkState::Faulted;return FrameworkCode::ResourceUnconfirmed;}
    return FrameworkCode::Ok;
}
void FrameworkHost::fail(FrameworkCode reason, std::string_view id) noexcept {
    ++stats_.faults;
    last_fault_ = reason;
    // Assignment of an already-owned, bounded ID should not normally throw,
    // but fail() must remain noexcept even under memory pressure.
    try { last_fault_module_.assign(id); } catch (...) { last_fault_module_.clear(); }
    rollback();
    state_ = FrameworkState::Faulted;
}
FrameworkCode FrameworkHost::start() {
    if (state_ != FrameworkState::Stopped) return FrameworkCode::RequiresStopped;
    const auto precheck = resolve_order();
    if (precheck != FrameworkCode::Ok) return precheck;
    last_fault_ = FrameworkCode::Ok;
    last_fault_module_.clear();
    previous_tick_s_.reset();
    stats_ = {};
    state_=FrameworkState::Running;
    FrameworkCode outcome=FrameworkCode::Ok;
    for(auto i:resolved_) {
        const auto r=start_module(entries_[i].manifest.id);
        if(r!=FrameworkCode::Ok) outcome=FrameworkCode::StartFailure;
        if(state_==FrameworkState::Faulted) break;
    }
    return outcome;
}
FrameworkCode FrameworkHost::tick(double now_s) {
    if (state_ != FrameworkState::Running)
        return state_ == FrameworkState::Faulted ? FrameworkCode::Faulted : FrameworkCode::NotRunning;
    if (!std::isfinite(now_s) || now_s < 0.0) {
        fail(FrameworkCode::InvalidTickTime, "framework-clock");
        return FrameworkCode::InvalidTickTime;
    }
    if (previous_tick_s_ && now_s < *previous_tick_s_) {
        fail(FrameworkCode::TimeRegression, "framework-clock");
        return FrameworkCode::TimeRegression;
    }
    previous_tick_s_ = now_s;
    ++stats_.ticks;
    for (auto i : resolved_) {
        if(entries_[i].state!=ModuleState::Running) continue;
        bool ok = false;
        try { ok = entries_[i].module->on_tick(now_s); } catch (...) { ok = false; }
        if (!ok) {
            last_fault_=FrameworkCode::TickFailure;last_fault_module_=entries_[i].manifest.id;
            isolate(i);
            if(state_==FrameworkState::Faulted) return FrameworkCode::ResourceUnconfirmed;
            continue;
        }
        ++stats_.module_tick_calls;
    }
    return FrameworkCode::Ok;
}
FrameworkCode FrameworkHost::pause() noexcept {
    if (state_ != FrameworkState::Running) return FrameworkCode::RequiresRunning;
    rollback();
    if(!resources_confirmed_) {state_=FrameworkState::Faulted;return FrameworkCode::ResourceUnconfirmed;}
    state_ = FrameworkState::Paused;
    return FrameworkCode::Ok;
}
FrameworkCode FrameworkHost::resume() {
    if (state_ != FrameworkState::Paused) return FrameworkCode::RequiresPaused;
    state_ = FrameworkState::Stopped;
    return start(); // fresh session; stale frames cannot be replayed implicitly
}
void FrameworkHost::stop() noexcept {
    rollback();
    state_ = resources_confirmed_ ? FrameworkState::Stopped : FrameworkState::Faulted;
}
} // namespace rf4::mod::v1
