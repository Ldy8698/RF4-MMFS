#include "rf4_mod/v1/module_services.hpp"
#include <array>
#include <iostream>
#include <sstream>
#include <stdexcept>
using namespace rf4::mod::v1;
static void need(bool b,const char* message){if(!b)throw std::runtime_error(message);}
struct Identity {std::string environment,sid,ticks,sha;std::uint64_t pid,widget_rva,probe_rva;};
struct RuntimeModule final:IModule {
 ModuleServices& api;const Identity& identity;std::uint64_t generation=0;
 std::array<unsigned,3> delivered{};std::uint64_t last_event=0;unsigned stale=0;
 explicit RuntimeModule(ModuleServices& a,const Identity& i):api(a),identity(i){}
 bool on_start() override {
  if(!api.activate())return false;++generation;
  const auto& id=api.owner();
  if(id!="metrics" && !api.hook("widget","entry"))return false;
  if(id!="hud" && !api.hook("probe","instruction"))return false;
  auto receive=[this](const DataEnvelope& e){
   need(e.origin==DataOrigin::LiveUnverified && e.provenance.has_value(),"ORIGIN_DOWNGRADE");
   const auto& p=*e.provenance;
   need(p.session==identity.sid && p.pid==identity.pid && p.environment==identity.environment,"ENVELOPE_IDENTITY");
   auto i=p.module_generations.find(api.owner());
   if(i==p.module_generations.end() || i->second!=generation){++stale;return;}
   need(e.sequence>last_event,"DELIVERY_SEQUENCE");last_event=e.sequence;
   const auto phase=static_cast<std::size_t>(std::stoul(p.phase));need(phase<3,"PHASE_RANGE");++delivered[phase];
   std::cout<<"DELIVERY {\"owner\":\""<<api.owner()<<"\",\"generation\":"<<generation
    <<",\"source\":\""<<e.source_id<<"\",\"event_sequence\":"<<e.sequence<<",\"hook_rva\":"<<p.hook_rva
    <<",\"physical_sequence\":"<<p.physical_sequence<<",\"phase\":"<<phase
    <<",\"topic\":\""<<e.topic<<"\",\"object_set\":"<<(p.object_addresses.contains("set")?p.object_addresses.at("set"):0)
    <<",\"environment\":\""<<p.environment<<"\",\"origin\":\"LIVE_UNVERIFIED_READONLY\",\"identity_pass\":false}"<<std::endl;
  };
  if(id!="metrics" && !api.subscribe("native.widget",receive))return false;
  if(id!="hud" && !api.subscribe("native.probe",receive))return false;
  if(id!="metrics" && !api.subscribe("source.widget",receive))return false;
  if(id!="hud" && !api.subscribe("source.reel",receive))return false;
  return true;
 }
 bool on_tick(double) override {return true;}
 void on_stop() override {}
};
int main(){try {
 std::string line,op,nonce;Identity id{};
 need(bool(std::getline(std::cin,line)) && line.size()<1024,"IDENTITY_REQUIRED");
 std::istringstream initial(line);initial>>op>>id.environment>>id.sid>>id.pid>>id.ticks>>id.sha>>id.widget_rva>>id.probe_rva>>nonce;
 need(!initial.fail() && op=="IDENTITY" && id.pid && id.sid.size()==32 && nonce.size()==64 && id.sha.size()==64,"IDENTITY_FORMAT");
 need(id.environment=="RF4_READONLY" || id.environment=="OWNED_CONTROLLED","ENVIRONMENT");
 if(id.environment=="RF4_READONLY")need(id.sha=="8a6d9e6c1375d03cbd215881bb2f1e92be3b4a8a34a990eb7c9f4a7379344971" && id.widget_rva==0x6330c0 && id.probe_rva==0x504cf1,"RF4_LAYOUT");
 DataBus bus;ConfigStore configs;
 HookLeases leases([](const std::string& action,const std::string& owner,const std::string& key,const std::string& kind){
  std::cout<<"RESOURCE "<<action<<" "<<owner<<" "<<key<<" "<<kind<<std::endl;
  std::string ack;return bool(std::getline(std::cin,ack)) && ack=="ACK";
 });
 ModuleServices hudApi("hud",bus,configs,leases),reelApi("reel",bus,configs,leases),metricsApi("metrics",bus,configs,leases);
 FrameworkHost host;std::vector<std::string> stopped;
 for(auto name:{"hud","reel","metrics"})need(bus.register_source(name)==BusCode::Ok,"REGISTER_SOURCE");
 need(bus.register_source("physical",DataOrigin::LiveUnverified)==BusCode::Ok,"READONLY_INGRESS");
 need(configs.replace(1,{{"hud","enabled",true},{"reel","enabled",true},{"metrics","enabled",true}},FrameworkState::Stopped,0)==ConfigCode::Ok,"CONFIG");
 auto h=std::make_unique<RuntimeModule>(hudApi,id);auto* hud=h.get();
 auto r=std::make_unique<RuntimeModule>(reelApi,id);auto* reel=r.get();
 auto t=std::make_unique<RuntimeModule>(metricsApi,id);auto* metrics=t.get();
 need(host.register_module({1,"metrics",cap(Capability::Diagnostics),{"hud"}},std::move(t))==FrameworkCode::Ok,"REGISTER");
 need(host.register_module({1,"reel",cap(Capability::Diagnostics),{}},std::move(r))==FrameworkCode::Ok,"REGISTER");
 need(host.register_module({1,"hud",cap(Capability::Diagnostics),{}},std::move(h))==FrameworkCode::Ok,"REGISTER");
 host.resource_cleanup([&](auto owner){stopped.emplace_back(owner);if(owner=="hud")return hudApi.revoke();if(owner=="reel")return reelApi.revoke();if(owner=="metrics")return metricsApi.revoke();return false;});
 need(bus.start()==BusCode::Ok && host.start()==FrameworkCode::Ok,"HOST_START");
 auto status=[&]{
  std::cout<<"STATUS {\"subscriptions\":"<<bus.subscription_count()<<",\"leases\":"<<leases.count()
   <<",\"module_count\":"<<host.module_count()<<",\"module_states\":{\"hud\":"<<static_cast<int>(host.module_state("hud"))<<",\"reel\":"<<static_cast<int>(host.module_state("reel"))<<",\"metrics\":"<<static_cast<int>(host.module_state("metrics"))<<"}"
   <<",\"resources_confirmed\":"<<(host.resources_confirmed()?"true":"false")<<",\"published\":"<<bus.stats().published
   <<",\"delivered\":"<<bus.stats().delivered<<",\"generations\":{\"hud\":"<<hud->generation<<",\"reel\":"<<reel->generation<<",\"metrics\":"<<metrics->generation
   <<"},\"phase_deliveries\":{\"hud\":["<<hud->delivered[0]<<","<<hud->delivered[1]<<","<<hud->delivered[2]
   <<"],\"reel\":["<<reel->delivered[0]<<","<<reel->delivered[1]<<","<<reel->delivered[2]
   <<"],\"metrics\":["<<metrics->delivered[0]<<","<<metrics->delivered[1]<<","<<metrics->delivered[2]
   <<"]},\"stale_drops\":{\"hud\":"<<hud->stale<<",\"reel\":"<<reel->stale<<",\"metrics\":"<<metrics->stale<<"},\"identity_pass\":false}"<<std::endl;
 };
 std::cout<<"HOST_READY {\"modules\":[";
 for(std::size_t i=0;i<host.start_order().size();++i){if(i)std::cout<<",";std::cout<<"\""<<host.start_order()[i]<<"\"";}
 std::cout<<"],\"session_owner\":\"MF2_WORKER_ADAPTER\",\"nonce\":\""<<nonce<<"\"}"<<std::endl;
 while(std::getline(std::cin,line)) {
  need(line.size()<2048,"LINE_LIMIT");std::istringstream input(line);std::string arg;input>>op>>arg;
  if(op=="EVENT") {
   std::uint64_t seq=0,rva=0,physical=0,hg=0,rg=0,mg=0;unsigned phase=0;
   std::uint64_t widget=0,set=0,reelAddress=0,model=0,torpedo=0;
   input>>seq>>rva>>physical>>hg>>rg>>mg>>phase>>widget>>set>>reelAddress>>model>>torpedo;
   need(!input.fail() && seq && physical && phase<3 && (((arg=="widget"||arg=="widget-qualified") && rva==id.widget_rva)||((arg=="probe"||arg=="reel-qualified") && rva==id.probe_rva)),"EVENT_LAYOUT");
   ReadOnlyProvenance provenance{id.environment,id.sid,id.ticks,id.sha,std::to_string(phase),id.pid,rva,physical,{{"hud",hg},{"reel",rg},{"metrics",mg}}};
   if(arg=="widget-qualified")need(widget && set,"WIDGET_PAYLOAD");
   if(arg=="reel-qualified")need(set && reelAddress && model && torpedo,"REEL_PAYLOAD");
   provenance.object_addresses={{"widget",widget},{"set",set},{"reel",reelAddress},{"model",model},{"torpedo",torpedo}};
   const auto topic=arg=="widget"?"native.widget":arg=="probe"?"native.probe":arg=="widget-qualified"?"source.widget":"source.reel";
   DataEnvelope e{1,"physical",topic,seq,static_cast<double>(seq),static_cast<double>(physical),DataOrigin::LiveUnverified,provenance};
   need(bus.publish(std::move(e))==BusCode::Ok && bus.dispatch()==BusCode::Ok,"BUS_INGRESS");
   for(auto& owner:bus.take_failed_owners()){host.fault_module(owner);throw std::runtime_error("CONSUMER_FAILURE:"+owner);}
  }else if(op=="STOP")need(arg=="reel" && host.stop_module(arg)==FrameworkCode::Ok,"MODULE_STOP");
  else if(op=="START")need(arg=="reel" && host.start_module(arg)==FrameworkCode::Ok,"MODULE_RESTART");
  else if(op=="STATUS")status();
  else if(op=="CLOSE") {
   host.stop();bus.stop();need(host.resources_confirmed(),"UNCONFIRMED_CLEANUP");status();
   need(stopped==std::vector<std::string>({"reel","reel","metrics","hud"}),"REVERSE_DEPENDENCY_CLEANUP");
   std::cout<<"CLOSED"<<std::endl;return 0;
  }else throw std::runtime_error("COMMAND_INVALID");
  std::cout<<"DONE"<<std::endl;
 }
 throw std::runtime_error("EOF_WITHOUT_CLOSE");
}catch(const std::exception& e){std::cerr<<e.what()<<std::endl;return 2;}}
