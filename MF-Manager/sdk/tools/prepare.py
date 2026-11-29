from pathlib import Path
import json,hashlib
C=Path(r'E:\RF4-Go-Project\RF4-OverloadFish_System\research\MOD-FRAMEWORK\mf3/rf4-candidate');M=C.parent;F=M.parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
base={str(p):sha(p) for d in [M/'candidate',F/'mf1h4e14/mf2/integrated-candidate'] for p in d.rglob('*') if p.is_file() and '__pycache__' not in p.parts}
for p in F.rglob('*.attempt.json'):base[str(p)]=sha(p)
base[str(M/'MANIFEST.json')]=sha(M/'MANIFEST.json')
(C/'evidence/FROZEN_BEFORE.json').write_text(json.dumps(base,indent=2))
h=(M/'candidate/include/rf4_mod/v1/data_bus.hpp').read_text()
h=h.replace('struct DataEnvelope final {','''struct ReadOnlyProvenance final {
    std::string environment, session, creation_ticks, dll_sha256, phase;
    std::uint64_t pid{0}, hook_rva{0}, physical_sequence{0};
};
struct DataEnvelope final {''')
h=h.replace('DataOrigin origin{DataOrigin::Synthetic};','DataOrigin origin{DataOrigin::Synthetic};\n    std::optional<ReadOnlyProvenance> provenance;')
h=h.replace('register_source(std::string id);','register_source(std::string id, DataOrigin admitted = DataOrigin::Synthetic);')
h=h.replace('struct Source { std::string id;', 'struct Source { std::string id; DataOrigin admitted{DataOrigin::Synthetic};')
h=h.replace('Offline diagnostic bus only.', 'Diagnostic bus; explicitly registered LiveUnverified transport is read-only, not object authority.')
(C/'include/rf4_mod/v1/data_bus.hpp').write_text(h)
s=(M/'candidate/src/data_bus.cpp').read_text().replace('DataBus::register_source(std::string id)', 'DataBus::register_source(std::string id, DataOrigin admitted)')
s=s.replace('sources_.push_back({std::move(id), {}, {}});','''if(admitted!=DataOrigin::Synthetic && admitted!=DataOrigin::LiveUnverified) return BusCode::NonSyntheticDenied;
    sources_.push_back({std::move(id), admitted, {}, {}});''')
s=s.replace("    if (e.origin != DataOrigin::Synthetic) { ++stats_.rejected; return BusCode::NonSyntheticDenied; }\n",'')
s=s.replace('    if (it->sequence &&', '''    if(e.origin!=it->admitted || (e.origin==DataOrigin::LiveUnverified &&
       (!e.provenance || e.provenance->session.empty() || !e.provenance->pid ||
        e.provenance->dll_sha256.size()!=64 || e.provenance->creation_ticks.empty()))) {
        ++stats_.rejected;return BusCode::NonSyntheticDenied;
    }
    if (it->sequence &&''')
(C/'src/data_bus.cpp').write_text(s)
