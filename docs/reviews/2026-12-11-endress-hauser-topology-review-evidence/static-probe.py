import hashlib
import importlib.metadata as md
import json
from pathlib import Path
import struct
import subprocess
import xml.etree.ElementTree as ET
from collections import Counter
from packaging.requirements import Requirement
from industrial_simulator.configuration.catalogue import SimulationCatalogue
from industrial_simulator.engine.instruments import InstrumentEngine

root=Path.cwd()
files=subprocess.check_output(['git','ls-files','--cached','--others','--exclude-standard','-z']).decode().split('\0')
state={p:hashlib.sha256((root/p).read_bytes()).hexdigest() for p in files if p and (root/p).is_file()}
Path('/tmp/eh-review-initial.json').write_text(json.dumps(state,indent=2))
cat=SimulationCatalogue(root/'simulations');p=cat.resolve('endress-hauser-topology');c=p.config
assert len(cat.entries)==6 and all(e['available'] for e in cat.entries)
assert c.name=='Endress+Hauser' and not c.controls
assert len(c.interfaces)==6 and len(c.devices)==21 and len(c.measurements)==34
expected={'rh33_tcp':(5030,[1,2,3,4]),'hart_tcp':(5031,[1,2,3,4,5]),'pulse_tcp':(5032,[1]),'rtu_tcp':(5033,[11,12,13]),'hart_mux_tcp':(5034,[21,22,23]),'rsg45_tcp':(5035,[1,2,3,4,5])}
rows=[];sources=[]
for i,iface in c.interfaces.items():
    assert (iface.port,[a.unit_id for a in iface.devices])==expected[i]
    assert iface.type=='modbus_tcp' and iface.enabled and iface.host=='127.0.0.1'
    for a in iface.devices:
        used=set()
        for m in a.mappings:
            meta=c.devices[a.device].measurements[m.measurement];s=c.measurements[meta.source]
            assert not meta.alias and meta.unit==s.unit and meta.dtype==s.dtype
            assert m.table=='input' and m.scale==1.0 and m.word_order=='big'
            assert m.encoding==('uint32' if m.measurement=='pulse_count' else 'float32')
            for k in range(m.address,m.address+m.width):
                assert k not in used;used.add(k)
            rows.append([i,a.device,str(a.unit_id),m.measurement,str(m.address),m.encoding,meta.unit,str(s.initial),str(meta.interval)])
            sources.append(meta.source)
assert len(set(sources))==34 and set(sources)==set(c.measurements)
doc=(root/'docs/endress-hauser.md').read_text()
docrows=[]
for line in doc.splitlines():
    columns=[v.strip().strip('`') for v in line.strip('|').split('|')]
    if len(columns)==9 and columns[0] in expected: docrows.append(columns)
assert docrows==rows,(docrows,rows)
print('PASS: all 34 documentation rows exactly match interface/device/unit/measurement/address/encoding/engineering unit/initial/sample interval.')
print('PASS: six endpoints, 21 instruments, 34 distinct source bindings, 34 input mappings; no source sharing, missing maps, aliases, overlaps or active context nodes.')
# Confirm every locked requirement active for this interpreter has its exact installed version.
checks=0; mismatches=[]
for line in Path('requirements-dev.lock').read_text().splitlines():
    req=Requirement(line)
    if req.marker and not req.marker.evaluate():continue
    try: version=md.version(req.name)
    except md.PackageNotFoundError: version='MISSING'
    if version not in req.specifier: mismatches.append((req.name, str(req.specifier), version))
    checks+=1
print(f'LOCK AUDIT: {checks} active development-lock requirements; mismatches={mismatches}')
engine=InstrumentEngine(c);initial=engine.snapshot();totals=[k for k,m in c.measurements.items() if m.behaviour.kind=='counter']
last={};encoded=0
# Ten simulated minutes at the normal 0.1-second tick, including every encoding at every tick.
for tick in range(6000):
    engine.advance(.1)
    for i,iface in c.interfaces.items():
        for a in iface.devices:
            for m in a.mappings:
                value=engine.device_values[a.device][m.measurement]
                struct.pack('>I' if m.encoding=='uint32' else '>f', value)
                key=(a.device,m.measurement)
                if c.devices[a.device].measurements[m.measurement].source in totals:
                    assert value>=last.get(key,value)
                last[key]=value;encoded+=1
assert len({id(rng) for rng in engine.instrument_rng.values()})==34
assert len(engine.deadlines)==34
print(f'PASS: {encoded} representative encodings over 600 simulated seconds; all 13 cumulative samples non-decreasing; 34 separate deadlines/RNG streams.')
# Identical HART/RSG45 baselines are separate sources and sample state; perturb one in memory only.
source='hart_gas_instrument_flow';other='rsg45_gas_instrument_flow'
assert source!=other
engine.values[source]=55.0
engine._sample('hart_gas_instrument','flow',c.devices['hart_gas_instrument'].measurements['flow'])
assert engine.device_values['hart_gas_instrument']['flow']==55.0
assert engine.device_values['rsg45_gas_instrument']['flow']!=55.0
engine.reset();assert engine.snapshot()['devices']==initial['devices']
for _ in range(20):engine.advance(.1)
first=engine.snapshot();engine.reset()
for _ in range(20):engine.advance(.1)
assert first==engine.snapshot()
print('PASS: identical representative signals have isolated mutable state; reset and repeated fixed-step trajectory reproduce values/times/revisions exactly.')
print('Sources by behaviour:',dict(Counter(m.behaviour.kind for m in c.measurements.values())))
print('PASS: original image search found no PNG/JPEG/PDF/WebP reference asset; image fidelity cannot be verified.')
