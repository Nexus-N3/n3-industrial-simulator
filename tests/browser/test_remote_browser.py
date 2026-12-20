"""Two application processes connected through Modbus, observed in real Chrome."""
import base64
import json
import os
from pathlib import Path
import time
import urllib.request

import pytest
from test_simulation_selection_browser import browser, wait_for


def host_post(url, path, body):
    request = urllib.request.Request(url+path, data=json.dumps(body).encode(),
                                     headers={'Content-Type':'application/json'})
    return json.load(urllib.request.urlopen(request,timeout=5))


@pytest.mark.parametrize('browser',['remote'],indirect=True)
def test_remote_instrument_projection_gaps_and_recovery(browser, tmp_path):
    browser, root = browser
    wait_for(lambda: browser.js("current.acquisition?.status === 'acquiring'"))
    assert browser.js("current.read_only && current.source === 'remote-modbus'")
    assert browser.js("document.querySelectorAll('.device-card').length") == 5
    assert browser.js("document.querySelectorAll('#controls input').length") == 0
    assert browser.js("document.querySelector('[data-action=reset]').disabled && document.querySelector('[data-action=pause]').disabled")
    assert browser.js("document.getElementById('interface-toggle-gateway_tcp').hidden")
    assert browser.js("document.getElementById('acquisition-status').textContent.includes(current.acquisition.host+':'+current.acquisition.port)")
    assert browser.js("document.getElementById('value-pump_running').textContent") == 'Unavailable'
    assert browser.js("document.querySelector('#schematic #pump').classList.contains('unavailable')")
    assert not browser.js("document.querySelector('#schematic #pump').classList.contains('active')")
    assert browser.js("document.querySelector('#schematic #inlet-value').textContent") == 'Unavailable'
    assert browser.js("current.values.return_temperature === current.devices.return_probe.measurements.temperature.value")
    assert browser.js("current.values.supply_temperature !== current.values.return_temperature")
    assert browser.js("Object.keys(charts).length") == 4
    host_post(browser.host_url,'/api/simulation',{'action':'pause'})
    time.sleep(.5)
    host = json.load(urllib.request.urlopen(browser.host_url+'/api/state'))
    assert browser.js("Math.abs(current.values.supply_temperature-"+str(host['devices']['supply_probe']['measurements']['temperature']['value'])+") < 0.00001")
    assert browser.js("document.getElementById('value-supply_temperature').textContent === current.values.supply_temperature.toFixed(2)")
    assert browser.js("document.querySelector('#schematic #return-value').textContent === current.values.return_temperature.toFixed(1)+' °C'")
    assert browser.js("Object.values(charts).every(c => c.data.datasets[0].spanGaps === false)")
    evidence = Path(os.getenv('REMOTE_EVIDENCE_DIR',str(tmp_path/'evidence')))
    evidence.mkdir(parents=True,exist_ok=True)
    def capture(name):
        data = browser.call('Page.captureScreenshot', {'format':'png','captureBeyondViewport':True})
        (evidence/(name+'.png')).write_bytes(base64.b64decode(data['data']))
        (evidence/(name+'.json')).write_text(json.dumps(browser.js('structuredClone(current)'),indent=2))
    capture('remote-current')
    host_post(browser.host_url,'/api/interfaces/gateway_tcp',{'enabled':False})
    wait_for(lambda: browser.js("Object.values(current.devices).every(d=>!d.available)"))
    wait_for(lambda: browser.js("document.getElementById('value-supply_temperature').textContent.includes('Stale')"))
    assert browser.js("Object.values(charts).every(c => c.data.datasets[0].data.includes(null))")
    capture('remote-stale')
    host_post(browser.host_url,'/api/interfaces/gateway_tcp',{'enabled':True})
    wait_for(lambda: browser.js("current.acquisition.status === 'acquiring' && current.values.supply_temperature !== null"))
    host_post(browser.host_url,'/api/controls',{'pump_enabled':False})
    host_post(browser.host_url,'/api/simulation',{'action':'start'})
    wait_for(lambda: browser.js("current.values.electrical_power !== null && current.values.electrical_power < 1"))
    assert browser.js("current.values.pump_running === null")
    capture('remote-recovered')
    browser.js("document.querySelector('[data-action=stop]').click()")
    wait_for(lambda: browser.js("current.lifecycle === 'stopped' && current.values.supply_temperature === null"))
    browser.js("document.querySelector('[data-action=start]').click()")
    wait_for(lambda: browser.js("current.acquisition.status === 'acquiring'"))
