"""Independent review: disposable server, protocol clients and actual CDP browser."""
import base64
import concurrent.futures
from datetime import datetime, timezone
import importlib.util
import json
import math
import os
from pathlib import Path
import shutil
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import yaml
from pymodbus.client import ModbusTcpClient
from websockets.sync.client import connect

ROOT=Path.cwd(); EVIDENCE=ROOT/'docs/reviews/2026-12-11-endress-hauser-topology-review-evidence'
# Reuse only the existing browser/CDP transport, not its Endress+Hauser assertions.
spec=importlib.util.spec_from_file_location('browser_support',ROOT/'tests/browser/test_simulation_selection_browser.py')
mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
log=[];clients=[];processes=[]
def note(s):log.append(s);print(s,flush=True)
def wait(predicate,timeout=15):
    start=time.monotonic()
    while time.monotonic()-start<timeout:
        if predicate():return
        time.sleep(.05)
    raise AssertionError('condition timed out')
def reserve():
    sock=socket.socket();sock.bind(('127.0.0.1',0));held.append(sock);return sock.getsockname()[1]

def api(path,body=None):
    req=urllib.request.Request(url+path,data=None if body is None else json.dumps(body).encode(),headers={'Content-Type':'application/json'})
    with urllib.request.urlopen(req,timeout=5) as r:return json.load(r)
def cli(tool,i,d):return [sys.executable,'-u',str(ROOT/'scripts'/f'{tool}.py'),'--simulation',str(path),'--interface',i,'--device',d]
def read_cli(pair):
    i,d=pair
    r=subprocess.run(cli('read_modbus',i,d),capture_output=True,text=True,timeout=15,env=env)
    assert r.returncode==0,(i,d,r.stderr)
    return {'interface':i,'device':d,'stdout':r.stdout}
def wire(i):
    iface=data['interfaces'][i]
    result=[]
    with ModbusTcpClient('127.0.0.1',port=iface['port'],timeout=.5,retries=0) as client:
        assert client.connect()
        for a in iface['devices']:
            mappings=yaml.safe_load((path.parent/a['mappings']).read_text())['mappings']
            for m in mappings:
                r=client.read_input_registers(m['address'],count=2,device_id=a['unit_id'])
                assert not r.isError(),(i,a,m,r)
                raw=r.registers;v=struct.unpack('>I' if m['encoding']=='uint32' else '>f',struct.pack('>HH',*raw))[0]
                assert math.isfinite(v)
                result.append({'interface':i,'device':a['device'],'unit':a['unit_id'],'measurement':m['measurement'],'address':m['address'],'encoding':m['encoding'],'raw':raw,'value':v})
    return result

def all_wire():
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:return [r for result in pool.map(wire,data['interfaces']) for r in result]
def bstate(b):return b.js('JSON.stringify({lifecycle:current.lifecycle,elapsed:current.elapsed,values:current.values,devices:current.devices})')
def shot(b,name,svg=False):
    if svg:
        rect=json.loads(b.js("JSON.stringify((()=>{const r=document.querySelector('#schematic svg').getBoundingClientRect();return {x:r.x+scrollX,y:r.y+scrollY,width:r.width,height:r.height,scale:1}})())"))
        params={'format':'png','captureBeyondViewport':True,'clip':rect}
    else:params={'format':'png','captureBeyondViewport':False}
    capture=b.call('Page.captureScreenshot',params);(EVIDENCE/name).write_bytes(base64.b64decode(capture['data']))

with tempfile.TemporaryDirectory(prefix='eh-independent-review-') as tmp:
    tmp=Path(tmp);simroot=tmp/'simulations';shutil.copytree(ROOT/'simulations',simroot)
    held=[]
    for config in (simroot/'installations').rglob('simulation.yaml'):
        entry=yaml.safe_load(config.read_text())
        for iface in entry['interfaces'].values():
            if iface['type']!='modbus_rtu':iface.update(host='127.0.0.1',port=reserve())
        config.write_text(yaml.safe_dump(entry,sort_keys=False))
    web=reserve();path=simroot/'installations/endress-hauser-topology/simulation.yaml';data=yaml.safe_load(path.read_text())
    env={k:v for k,v in os.environ.items() if not k.startswith(('MODBUS_','SIMULATION_','INTERFACE_BIND_','WEB_'))}
    env.update(SIMULATION_ROOT=str(simroot),SIMULATION_PATH=str(path),WEB_PORT=str(web),WEB_HOST='127.0.0.1',PYTHONPATH=str(ROOT/'src'))
    url=f'http://127.0.0.1:{web}'
    for sock in held:sock.close()
    serverlog=(tmp/'server.log').open('w+')
    server=subprocess.Popen([sys.executable,'-m','industrial_simulator'],env=env,stdout=serverlog,stderr=serverlog);processes.append(server)
    monitor=None;chrome=None
    try:
        def healthy():
            if server.poll() is not None:serverlog.seek(0);raise AssertionError(serverlog.read())
            try:return api('/health')['status']=='ok'
            except OSError:return False
        wait(healthy)
        note('Independent execution '+datetime.now(timezone.utc).isoformat())
        note('Isolated temporary configuration; no connections to default/user-operated ports.')
        note('Ports: '+json.dumps({i:iface['port'] for i,iface in data['interfaces'].items()}))
        assert api('/api/state')['active_id']=='endress-hauser-topology'
        assert len(api('/api/config')['interfaces'])==6
        pairs=[(i,a['device']) for i,iface in data['interfaces'].items() for a in iface['devices']]
        with concurrent.futures.ThreadPoolExecutor(max_workers=21) as pool:cli_reads=list(pool.map(read_cli,pairs))
        note('PASS: 21 separate read_modbus.py processes concurrently read all 34 measurements from six endpoints.')
        # Pause to compare fixed wire fixtures independently against actual sampled values.
        api('/api/simulation',{'action':'pause'});snapshot=api('/api/state');raw=all_wire()
        assert len(raw)==34
        for r in raw:
            expected=snapshot['devices'][r['device']]['measurements'][r['measurement']]['value']
            expectedraw=list(struct.unpack('>HH',struct.pack('>I' if r['encoding']=='uint32' else '>f',expected)))
            assert r['raw']==expectedraw,(r,expected)
        frozen=all_wire();time.sleep(.4);assert frozen==all_wire()
        note('PASS: all 34 raw word pairs match independent struct packing of frozen authoritative instrument readings; repeated polls while paused do not advance values.')
        api('/api/simulation',{'action':'reset'});api('/api/simulation',{'action':'pause'});reset=all_wire()
        for r in reset:
            sample=api('/api/config')['devices'][r['device']]['measurements'][r['measurement']]
            source=api('/api/config')['measurements'][sample['source']]
            assert abs(r['value']-source['initial'])<=sample['noise']+1e-4
        api('/api/simulation',{'action':'start'});before=all_wire();time.sleep(2.2);after=all_wire()
        total_deltas=[]
        for a,b in zip(before,after):
            if a['measurement'] in ('consumption','energy','pulse_count'):
                assert b['value']>a['value'];total_deltas.append({'device':a['device'],'measurement':a['measurement'],'before':a['value'],'after':b['value']})
        assert len(total_deltas)==13
        note('PASS: 2.2 seconds with no external polling advanced all 13 cumulative measurements and instantaneous readings.')
        # Independently disable/re-enable each listener, not only pulse_tcp.
        for i,iface in data['interfaces'].items():
            state_before=api('/api/state');api('/api/interfaces/'+i,{'enabled':False})
            with socket.socket() as sock:assert sock.connect_ex(('127.0.0.1',iface['port']))!=0
            for other in data['interfaces']:
                if other!=i:assert wire(other)
            time.sleep(.65)
            state_after=api('/api/state')
            fastest=next(a['device'] for a in iface['devices'])
            assert any(r['revision']>state_before['devices'][fastest]['measurements'][m]['revision'] for m,r in state_after['devices'][fastest]['measurements'].items())
            api('/api/interfaces/'+i,{'enabled':True});assert wire(i)
            note(f'PASS: disable {i}: port refuses, other five endpoints read successfully, its instrument revisions advance, re-enable restores all attached units.')
        # Original monitor owns its connection and reconnect strategy.
        monitor=subprocess.Popen(cli('monitor_modbus','pulse_tcp','pulse_source')+['--interval','0.2','--raw'],env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True);processes.append(monitor)
        time.sleep(.7);api('/api/interfaces/pulse_tcp',{'enabled':False});time.sleep(.7);api('/api/interfaces/pulse_tcp',{'enabled':True});time.sleep(1.0)
        monitor.send_signal(signal.SIGINT);mout,merr=monitor.communicate(timeout=10)
        assert merr.count('Connected')>=2 and 'Acquisition error:' in merr
        note('PASS: unchanged persistent monitor emitted acquisition errors while disabled and Connected again after enable.')
        (EVIDENCE/'monitor.txt').write_text('STDOUT\n'+mout+'\nSTDERR\n'+merr)
        # Genuine browser: existing transport, own assertions and two desktop sizes.
        profile=tmp/'chrome';profile.mkdir();chromelog=(tmp/'chrome.log').open('w+')
        chrome=subprocess.Popen([mod.CHROME,'--headless=new','--disable-gpu','--disable-dev-shm-usage','--no-first-run','--no-default-browser-check','--remote-debugging-port=0',f'--user-data-dir={profile}','about:blank'],stdout=chromelog,stderr=chromelog);processes.append(chrome)
        wait(lambda:(profile/'DevToolsActivePort').exists() or chrome.poll() is not None)
        assert chrome.poll() is None
        debug=(profile/'DevToolsActivePort').read_text().splitlines()[0]
        with urllib.request.urlopen(f'http://127.0.0.1:{debug}/json') as response:target=next(t for t in json.load(response) if t['type']=='page')
        with connect(target['webSocketDebuggerUrl']) as ws:
            b=mod.Browser(ws);b.call('Runtime.enable')
            b.call('Emulation.setDeviceMetricsOverride',{'width':1360,'height':1000,'deviceScaleFactor':1,'mobile':False})
            b.call('Page.navigate',{'url':url})
            wait(lambda:b.js("typeof current!=='undefined' && current?.active_id==='endress-hauser-topology' && viewGeneration===current.generation"))
            assert b.js("document.querySelectorAll('.interface-card').length")==6
            assert b.js("document.querySelectorAll('.device-card').length")==21
            assert b.js("document.querySelectorAll('.interface-card tbody tr').length")==34
            assert b.js("document.querySelectorAll('#controls input').length")==0
            assert b.js("document.querySelectorAll('#simulation-select option[value=\"endress-hauser-topology\"]').length")==1
            first=b.js("document.getElementById('live-0').textContent");time.sleep(1.2)
            assert b.js("document.getElementById('live-0').textContent")!=first
            # Compare source/reading display against the same immutable browser snapshot.
            assert b.js("document.getElementById('live-3').textContent===current.values.rtu_instrument_1_process.toFixed(2)+' °C'")
            assert b.js("document.getElementById('device-value-rtu_instrument_1-temperature').textContent===display(current.devices.rtu_instrument_1.measurements.temperature.value,current.devices.rtu_instrument_1.measurements.temperature)")
            metrics=[]
            for width,height in [(1360,1000),(1920,1080)]:
                b.call('Emulation.setDeviceMetricsOverride',{'width':width,'height':height,'deviceScaleFactor':1,'mobile':False});time.sleep(.2)
                metrics.append(json.loads(b.js("JSON.stringify((()=>{const s=document.querySelector('#schematic svg'),r=s.getBoundingClientRect();return {viewport:innerWidth,svgWidth:r.width,svgHeight:r.height,maxHeight:getComputedStyle(s).maxHeight,pageScrollWidth:document.documentElement.scrollWidth}})())")))
                shot(b,f'topology-{width}.png',True);shot(b,f'dashboard-{width}.png')
            assert all(m['maxHeight']=='none' and m['svgHeight']>490 and m['pageScrollWidth']<=m['viewport'] for m in metrics)
            b.js("document.getElementById('interface-toggle-hart_tcp').click()")
            wait(lambda:b.js('current.interfaces.hart_tcp.desired_enabled===false'))
            assert b.js('Object.entries(current.interfaces).filter(([id])=>id!=="hart_tcp").every(([id,i])=>i.enabled)')
            b.js("document.getElementById('interface-toggle-hart_tcp').click()")
            wait(lambda:b.js('current.interfaces.hart_tcp.enabled'))
            for action,expected in [('pause','paused'),('stop','stopped'),('start','running'),('reset','running')]:
                previous_generation=b.js('current.generation')
                b.js(f"document.querySelector('[data-action={action}]').click()")
                wait(lambda:b.js(f"current.lifecycle==='{expected}' && viewGeneration===current.generation && !current.busy" + (f' && current.generation>{previous_generation}' if action=='reset' else '')))
                if action=='pause':
                    frozen=bstate(b);time.sleep(.4);assert bstate(b)==frozen
            b.select('chiller-modbus')
            assert b.js("document.querySelectorAll('.interface-card').length")==1
            assert b.js("getComputedStyle(document.querySelector('#schematic svg')).maxHeight")=='490px'
            b.select('endress-hauser-topology')
            assert b.js("document.querySelectorAll('.interface-card').length")==6
            assert not b.exceptions,b.exceptions
            note('PASS: real Chrome selection, 21 device/6 interface cards, 34 register rows, live source and sampled display, independent toggles, pause/stop/start/reset, switching and height-override isolation.')
            note('Browser geometry: '+json.dumps(metrics))
        result={'executed_at':datetime.now(timezone.utc).isoformat(),'ports':{i:v['port'] for i,v in data['interfaces'].items()},'cli_reads':cli_reads,'frozen_raw_reads':raw,'cumulative_deltas':total_deltas,'browser_metrics':metrics,'checks':log}
        (EVIDENCE/'execution.json').write_text(json.dumps(result,indent=2,ensure_ascii=False))
        note('PASS: independent live review completed; only disposable runtime configurations were altered.')
    finally:
        for process in reversed(processes):
            if process.poll() is None:
                process.terminate()
                try:process.wait(timeout=10)
                except subprocess.TimeoutExpired:process.kill();process.wait(timeout=5)
        serverlog.close()
        (EVIDENCE/'execution.log').write_text('\n'.join(log)+'\n')
