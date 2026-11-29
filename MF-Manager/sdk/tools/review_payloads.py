from pathlib import Path
C=Path(r'E:\RF4-Go-Project\RF4-OverloadFish_System\research\MOD-FRAMEWORK\mf3/rf4-candidate')
p=C/'agent_builder.py';s=p.read_text().replace("source=source.replace('__REEL_CONFIG__',", "source=source.replace('send(', '__mf3SourceSend(')\n  source=source.replace('__REEL_CONFIG__',");p.write_text(s)
p=C/'include/rf4_mod/v1/data_bus.hpp';s=p.read_text().replace('std::map<std::string,std::uint64_t> module_generations;', 'std::map<std::string,std::uint64_t> module_generations;\n    std::map<std::string,std::uint64_t> object_addresses;');p.write_text(s)
p=C/'src/multimod_runtime.cpp';s=p.read_text()
s=s.replace('<<",\\\"environment\\\":\\\""<<p.environment', '<<",\\\"topic\\\":\\\""<<e.topic<<"\\\",\\\"object_set\\\":"<<(p.object_addresses.contains("set")?p.object_addresses.at("set"):0)\n    <<",\\\"environment\\\":\\\""<<p.environment')
s=s.replace('  return true;\n }\n bool on_tick', '''  if(id!="metrics" && !api.subscribe("source.widget",receive))return false;
  if(id!="hud" && !api.subscribe("source.reel",receive))return false;
  return true;
 }
 bool on_tick''')
s=s.replace('input>>seq>>rva>>physical>>hg>>rg>>mg>>phase;', 'std::uint64_t widget=0,set=0,reel=0,model=0,torpedo=0;\n   input>>seq>>rva>>physical>>hg>>rg>>mg>>phase>>widget>>set>>reel>>model>>torpedo;')
s=s.replace('((arg=="widget" && rva==id.widget_rva)||(arg=="probe" && rva==id.probe_rva))', '(((arg=="widget"||arg=="widget-qualified") && rva==id.widget_rva)||((arg=="probe"||arg=="reel-qualified") && rva==id.probe_rva))')
s=s.replace('   DataEnvelope e{1,"physical",arg=="widget"?"native.widget":"native.probe",', '''   if(arg=="widget-qualified")need(widget && set,"WIDGET_PAYLOAD");
   if(arg=="reel-qualified")need(set && reel && model && torpedo,"REEL_PAYLOAD");
   provenance.object_addresses={{"widget",widget},{"set",set},{"reel",reel},{"model",model},{"torpedo",torpedo}};
   const auto topic=arg=="widget"?"native.widget":arg=="probe"?"native.probe":arg=="widget-qualified"?"source.widget":"source.reel";
   DataEnvelope e{1,"physical",topic,''')
p.write_text(s)
p=C/'session_runtime.py';s=p.read_text().replace("elif event=='mf3-hook-event':event_queue.put_nowait(p)","elif event in ('mf3-hook-event','mf3-source-event'):event_queue.put_nowait(p)")
s=s.replace("key not in ('widget','probe')", "key not in ('widget','probe','widget-qualified','reel-qualified')")
s=s.replace("expected=identity['targets'][key]", "expected=identity['targets']['widget' if key in ('widget','widget-qualified') else 'probe']")
s=s.replace("send('EVENT %s %d %d %d %d %d %d %d'%(key,n,p['hook_rva'],p['physical_sequence'],g['hud'],g['reel'],g['metrics'],p['phase']))", """objects=p.get('objects',{})
   addresses=[]
   for field in ('widget','set','reel','model','torpedo'):
    value=objects.get(field,'0x0')
    if not isinstance(value,str) or not value.startswith('0x') or len(value)>18:raise RuntimeError('OBJECT_ADDRESS_FORMAT')
    addresses.append(int(value,16))
   if key=='widget-qualified' and (p.get('qualification')!='NATIVE_WIDGET_CHAIN_VALIDATED' or not addresses[0] or not addresses[1]):raise RuntimeError('WIDGET_SOURCE_PAYLOAD')
   if key=='reel-qualified' and (p.get('qualification')!='NATIVE_REEL_CHAIN_CANDIDATE' or not all(addresses[1:])):raise RuntimeError('REEL_SOURCE_PAYLOAD')
   send(('EVENT %s %d %d %d %d %d %d %d '%(key,n,p['hook_rva'],p['physical_sequence'],g['hud'],g['reel'],g['metrics'],p['phase']))+' '.join(str(a) for a in addresses))""")
p.write_text(s)
p=C/'integrity.py';s=p.read_text().replace("phases[owner][phase].add(r['event_sequence'])", "if r.get('topic','').startswith('native.'):phases[owner][phase].add(r['event_sequence'])")
s=s.replace("if environment=='RF4_READONLY' and (", """if environment=='RF4_READONLY' and (not any(r.get('owner')=='hud' and r.get('topic')=='source.widget' and r.get('object_set') for r in rows) or
    not any(r.get('owner')=='reel' and r.get('topic')=='source.reel' and r.get('phase')==2 and r.get('generation')==2 and r.get('object_set') for r in rows)):return 'NOT_EXERCISED'
 if environment=='RF4_READONLY' and (""")
p.write_text(s)
