#pragma once
#include "rf4_mod/v1/framework.hpp"
#include "rf4_mod/v1/data_bus.hpp"
#include "rf4_mod/v1/config_store.hpp"
#include <algorithm>
#include <functional>
#include <map>
#include <set>
#include <stdexcept>

namespace rf4::mod::v1 {
// Transport interface. The session-side E6-derived broker owns physical hooks.
// A false/throwing backend result is UNCONFIRMED, never a successful release.
class HookLeases final {
public:
 using Backend=std::function<bool(const std::string&,const std::string&,const std::string&,const std::string&)>;
 explicit HookLeases(Backend backend):backend_(std::move(backend)){}
 bool acquire(const std::string& owner,const std::string& key,const std::string& kind) {
  if(faulted_ || (kind!="entry" && kind!="instruction") || held_[owner].contains(key)) return false;
  try {if(!backend_("LEASE",owner,key,kind)) {faulted_=true;return false;}}
  catch(...) {faulted_=true;return false;}
  held_[owner].insert(key);return true;
 }
 bool release(const std::string& owner) {
  if(faulted_) return false;
  for(const auto& key:held_[owner]) {
   try {if(!backend_("RELEASE",owner,key,"none")) {faulted_=true;return false;}}
   catch(...) {faulted_=true;return false;}
  }
  held_.erase(owner);return true;
 }
 std::size_t count() const {std::size_t n=0;for(const auto& x:held_) n+=x.second.size();return n;}
 bool faulted() const {return faulted_;}
private: Backend backend_; std::map<std::string,std::set<std::string>> held_;bool faulted_{false};
};

// Narrow module-scoped view of the existing DataBus/ConfigStore. No game APIs.
class ModuleServices final {
public:
 ModuleServices(std::string owner,DataBus& bus,ConfigStore& config,HookLeases& hooks):
 owner_(std::move(owner)),bus_(bus),config_(config),hooks_(hooks){}
 bool activate() {if(active_)return false;active_=true;return true;}
 bool subscribe(std::string topic,DataBus::Callback callback) {
  if(!active_)return false;
  return bus_.subscribe_owned(owner_,std::move(topic),std::move(callback)).code==BusCode::Ok;
 }
 bool publish(std::string topic,double timestamp,double scalar) {
  if(!active_)return false;
  return bus_.publish({1,owner_,std::move(topic),++sequence_,timestamp,scalar,DataOrigin::Synthetic})==BusCode::Ok;
 }
 std::optional<ConfigValue> config(std::string_view key) const {return config_.get(owner_,key);}
 bool hook(std::string key,std::string kind) {return active_ && hooks_.acquire(owner_,key,kind);}
 bool revoke() {
  active_=false;(void)bus_.unsubscribe_owner(owner_);(void)bus_.discard_source(owner_);
  return hooks_.release(owner_);
 }
 const std::string& owner() const {return owner_;}
private: std::string owner_;DataBus& bus_;ConfigStore& config_;HookLeases& hooks_;bool active_{false};std::uint64_t sequence_{0};
};
}
