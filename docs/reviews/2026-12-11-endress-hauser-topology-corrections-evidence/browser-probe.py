"""Correction-only browser evidence, reusing the existing expanded fixture."""
import base64
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace

ROOT=Path.cwd()
OUT=ROOT/'docs/reviews/2026-12-11-endress-hauser-topology-corrections-evidence'
OUT.mkdir(exist_ok=True)
spec=importlib.util.spec_from_file_location('browser_support',ROOT/'tests/browser/test_simulation_selection_browser.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
with tempfile.TemporaryDirectory(prefix='eh-correction-browser-') as tmp:
    session=m.browser.__wrapped__(Path(tmp),SimpleNamespace(param='expanded'))
    b,root=next(session)
    try:
        b.select('endress-hauser-topology')
        endpoints=json.loads(b.js("JSON.stringify(Object.entries(config.interfaces).map(([id,i])=>({id,host:i.host,port:i.port,card:document.getElementById('interface-'+id).textContent,svgLabels:[...document.querySelectorAll('#schematic svg text')].filter(e=>e.textContent===id).map(e=>e.textContent)})))"))
        assert len(endpoints)==6
        for e in endpoints:
            assert e['svgLabels']==[e['id']]
            assert e['port'] not in range(5030,5036)
            assert f"{e['host']}:{e['port']}" in e['card']
        assert b.js("!/127\\.0\\.0\\.1|:503[0-5]/.test(document.querySelector('#schematic svg').textContent)")
        first=json.loads(b.js("JSON.stringify(config.visualisation.bindings.map(x=>document.getElementById(x.element).textContent))"))
        time.sleep(1.2)
        second=json.loads(b.js("JSON.stringify(config.visualisation.bindings.map(x=>document.getElementById(x.element).textContent))"))
        assert first!=second
        assert b.js("config.visualisation.bindings.every(x=>document.getElementById(x.element).textContent===current.values[x.variable].toFixed(x.precision)+x.suffix)")
        readings=[]
        path=root/'installations/endress-hauser-topology/simulation.yaml'
        for e in endpoints:
            device=b.js(f"config.interfaces[{json.dumps(e['id'])}].devices[0].device")
            r=subprocess.run([sys.executable,str(ROOT/'scripts/read_modbus.py'),'--simulation',str(path),'--interface',e['id'],'--device',device],capture_output=True,text=True,timeout=10)
            assert r.returncode==0,r.stderr
            readings.append({'interface':e['id'],'device':device,'output':r.stdout})
        bounds=json.loads(b.js("JSON.stringify((()=>{const r=document.querySelector('#schematic svg').getBoundingClientRect();return {x:r.x+scrollX,y:r.y+scrollY,width:r.width,height:r.height,scale:1}})())"))
        capture=b.call('Page.captureScreenshot',{'format':'png','captureBeyondViewport':True,'clip':bounds})
        (OUT/'remapped-topology.png').write_bytes(base64.b64decode(capture['data']))
        b.js("document.getElementById('interfaces').scrollIntoView()")
        capture=b.call('Page.captureScreenshot',{'format':'png','captureBeyondViewport':False})
        (OUT/'remapped-interface-cards.png').write_bytes(base64.b64decode(capture['data']))
        evidence={'endpoints':endpoints,'live_before':first,'live_after':second,'external_reads':readings,'svg_bounds':bounds,'browser_exceptions':b.exceptions}
        (OUT/'browser-validation.json').write_text(json.dumps(evidence,indent=2,ensure_ascii=False)+'\n')
        print('PASS: all six stable SVG labels; no hardcoded endpoints; actual remapped endpoints in all six cards; live bindings update; six genuine external Modbus reads; screenshots captured.')
        print('Remapped ports:',{e['id']:e['port'] for e in endpoints})
    finally:
        try:next(session)
        except StopIteration:pass
