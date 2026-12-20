"""Real Chrome/CDP presentation checks; no frontend framework or test dependency."""
import asyncio
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

import pytest
from websockets.sync.client import connect

ROOT = Path(__file__).resolve().parents[2]
CHROME = shutil.which('google-chrome') or shutil.which('chromium') or shutil.which('chromium-browser')
pytestmark = pytest.mark.skipif(not CHROME, reason='Chrome/Chromium is unavailable')


def unused_port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]


def wait_for(predicate, timeout=15):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(.05)
    raise AssertionError('Browser/server readiness condition timed out')


class Browser:
    def __init__(self, websocket):
        self.ws = websocket
        self.sequence = 0
        self.exceptions = []

    def call(self, method, params=None):
        self.sequence += 1
        self.ws.send(json.dumps({'id': self.sequence, 'method': method, 'params': params or {}}))
        while True:
            message = json.loads(self.ws.recv(timeout=10))
            if message.get('method') == 'Runtime.exceptionThrown':
                self.exceptions.append(message)
            if message.get('id') == self.sequence:
                assert 'error' not in message, message
                return message.get('result', {})

    def js(self, expression):
        result = self.call('Runtime.evaluate', {'expression': 'window.__testPromise = Promise.resolve(eval(' + json.dumps(expression) + '))', 'returnByValue': True, 'awaitPromise': True})
        assert 'exceptionDetails' not in result, result
        return result['result'].get('value')

    def ready(self, identity):
        wait_for(lambda: self.js(f"current?.active_id === {json.dumps(identity)} && viewGeneration === current.generation && !current.busy"))

    def select(self, identity):
        self.js(f"document.getElementById('simulation-select').value={json.dumps(identity)}; document.getElementById('simulation-load').click()")
        self.ready(identity)


@pytest.fixture
def browser(tmp_path, request):
    root = tmp_path / 'simulations'
    remote = getattr(request, 'param', None) == 'remote'
    expanded = getattr(request, 'param', None) in ('expanded', 'remote')
    if expanded:
        import yaml
        shutil.copytree(ROOT/'simulations', root)
        assigned = {'plc_tcp': unused_port(), 'power_tcp': unused_port(), 'plc_ua': unused_port()}
        for path in (root/'installations').rglob('simulation.yaml'):
            data = yaml.safe_load(path.read_text())
            for identity, interface in data['interfaces'].items():
                if identity in assigned:
                    interface.update(host='127.0.0.1', port=assigned[identity])
                elif interface['type'] == 'modbus_rtu':
                    interface['serial_device'] = str(tmp_path/'missing-serial')
                else:
                    interface.update(host='127.0.0.1', port=unused_port())
            path.write_text(yaml.safe_dump(data, sort_keys=False))
    else:
        root.mkdir()
        for legacy in ('chiller', 'test-bench'):
            shutil.copytree(ROOT / 'simulations' / legacy, root / legacy)
    web_port, modbus_port = unused_port(), unused_port()
    env = {**os.environ, 'SIMULATION_ROOT': str(root), 'SIMULATION_PATH': str(root/'chiller/simulation.yaml'),
           'MODBUS_HOST': '127.0.0.1', 'MODBUS_PORT': str(modbus_port),
           'PYTHONPATH': str(ROOT/'src')}
    initial_id = 'chiller-modbus' if expanded else 'water-chiller-01'
    if expanded:
        env.pop('MODBUS_PORT', None); env.pop('MODBUS_HOST', None); env.pop('MODBUS_UNIT_ID', None)
        env['SIMULATION_PATH'] = str(root/'installations/chiller-modbus/simulation.yaml')
    profile = tmp_path / 'chrome'
    profile.mkdir()
    processes = []
    log = (tmp_path/'server.log').open('w+')
    chrome_log = (tmp_path/'chrome.log').open('w+')
    try:
        host_url = None
        if remote:
            path = root/'installations/chiller-network/simulation.yaml'
            data = yaml.safe_load(path.read_text())
            host_port = unused_port()
            host_url = f'http://127.0.0.1:{host_port}'
            env['SIMULATION_PATH'] = str(path)
            host = subprocess.Popen([sys.executable, '-m', 'uvicorn', 'industrial_simulator.web.app:create_app',
                '--factory', '--host', '127.0.0.1', '--port', str(host_port)],
                cwd=ROOT, env=env, stdout=log, stderr=log)
            processes.append(host)
            env.update(MEASUREMENT_SOURCE='remote-modbus', REMOTE_MODBUS_HOST='127.0.0.1',
                REMOTE_MODBUS_PORT=str(data['interfaces']['gateway_tcp']['port']),
                REMOTE_POLL_INTERVAL='.2', REMOTE_STALE_AFTER='1.0')
            initial_id = 'chiller-network'
        server = subprocess.Popen([sys.executable, '-m', 'uvicorn', 'industrial_simulator.web.app:create_app',
                                   '--factory', '--host', '127.0.0.1', '--port', str(web_port)],
                                  cwd=ROOT, env=env, stdout=log, stderr=log)
        processes.append(server)
        def healthy():
            if server.poll() is not None:
                log.seek(0)
                raise AssertionError(log.read())
            try:
                return urllib.request.urlopen(f'http://127.0.0.1:{web_port}/health', timeout=1).status == 200
            except (OSError, urllib.error.URLError):
                return False
        wait_for(healthy)
        chrome = subprocess.Popen([CHROME, '--headless=new', '--disable-gpu', '--disable-dev-shm-usage',
                                   '--no-first-run', '--no-default-browser-check', '--remote-debugging-port=0',
                                   f'--user-data-dir={profile}', 'about:blank'], stdout=chrome_log, stderr=chrome_log)
        processes.append(chrome)
        wait_for(lambda: (profile/'DevToolsActivePort').exists() or chrome.poll() is not None)
        if chrome.poll() is not None:
            chrome_log.seek(0)
            pytest.fail('Chrome failed to start: ' + chrome_log.read())
        debug_port = (profile/'DevToolsActivePort').read_text().splitlines()[0]
        targets = json.load(urllib.request.urlopen(f'http://127.0.0.1:{debug_port}/json', timeout=3))
        target = next(t for t in targets if t['type'] == 'page')
        with connect(target['webSocketDebuggerUrl']) as ws:
            browser = Browser(ws)
            browser.host_url = host_url
            browser.call('Runtime.enable')
            browser.call('Emulation.setDeviceMetricsOverride', {'width': 1360, 'height': 1600, 'deviceScaleFactor': 1, 'mobile': False})
            browser.call('Page.navigate', {'url': f'http://127.0.0.1:{web_port}'})
            wait_for(lambda: browser.js(f"typeof current !== 'undefined' && current?.active_id === {json.dumps(initial_id)}"))
            browser.ready(initial_id)
            count = 8 if expanded else 3
            wait_for(lambda: browser.js(f"document.getElementById('simulation-select').options.length === {count}"))
            yield browser, root
            assert not browser.exceptions, browser.exceptions
    finally:
        for process in reversed(processes):
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=3)
        log.close()
        chrome_log.close()


def test_browser_rebuilds_charts_svg_controls_and_history(browser):
    browser, root = browser
    assert browser.js("document.querySelectorAll('.metric').length") == 12
    assert browser.js("Object.keys(charts).length") == 4
    assert browser.js("document.getElementById('compressor').classList.contains('active')")
    browser.js("post('/api/simulations/select', {id:'missing'})")
    assert browser.js("document.getElementById('error').textContent.length > 0")
    browser.js('window.previousCharts = Object.values(charts); window.previousState = structuredClone(current)')
    browser.select('test-bench')
    assert browser.js("document.querySelectorAll('.metric').length") == 4
    assert browser.js("document.querySelectorAll('#controls input').length") == 1
    assert browser.js("document.querySelectorAll('#map tr').length") == 4
    assert browser.js("document.querySelector('#schematic svg') === null")
    assert browser.js('Object.keys(charts).length') == 2
    assert browser.js('previousCharts.every(chart => chart.ctx === null)')
    browser.js('acceptState({...previousState, sequence: current.sequence + 1000})')
    assert browser.js('current.active_id') == 'test-bench'
    assert browser.js("document.getElementById('error').textContent") == ''
    browser.select('water-chiller-01')
    assert browser.js("document.querySelectorAll('.metric').length") == 12
    assert browser.js("document.querySelectorAll('#map tr').length") == 12
    assert browser.js("document.querySelector('#schematic svg') !== null")
    browser.js("document.getElementById('control-pump_enabled').click()")
    wait_for(lambda: browser.js('current.values.pump_running === false'))
    assert not browser.js("document.getElementById('pump').classList.contains('active')")
    assert not browser.js('current.values.compressor_running')
    browser.js("post('/api/simulation', {action:'pause'})")
    browser.js('window.beforeReset = Object.values(charts); window.resetGeneration = current.generation')
    browser.js("document.querySelector('[data-action=reset]').click()")
    wait_for(lambda: browser.js('current.generation > resetGeneration && viewGeneration === current.generation'))
    assert browser.js('beforeReset.every(chart => chart.ctx === null)')
    assert browser.js('current.values.pump_running')
    assert browser.js('Object.values(charts).every(chart => chart.data.labels.length <= 5)')
    browser.js("post('/api/modbus', {enabled:false});")
    browser.js("post('/api/simulation', {action:'stop'})")
    assert browser.js('current.lifecycle') == 'stopped'
    assert browser.js("document.body.dataset.stale") == 'true'
    browser.js("post('/api/simulation', {action:'start'})")
    assert browser.js('current.lifecycle') == 'running'
    assert not browser.js('current.modbus.enabled')
    (root/'invalid').mkdir()
    (root/'invalid/simulation.yaml').write_text('id: invalid\n')
    browser.js("document.getElementById('catalogue-refresh').click()")
    wait_for(lambda: browser.js("document.querySelectorAll('#catalogue-errors li').length > 0"))
    assert browser.js("document.querySelector('#simulation-select option[value=invalid]').disabled")
    assert browser.js("document.getElementById('error').textContent") == ''


def test_browser_rejects_delayed_definition_and_asset_responses(browser):
    browser, root = browser
    # Hold a real response from the server until a newer installation has rendered.
    browser.js("""window.originalFetch = window.fetch;
      window.fetch = (...args) => {
        if (String(args[0]).startsWith('/api/config') && !window.heldDefinition) {
          window.heldDefinition = true;
          const realResponse = originalFetch(...args);
          return new Promise(resolve => { window.releaseDefinition = () => realResponse.then(resolve); });
        }
        return originalFetch(...args);
      };""")
    browser.js("post('/api/simulations/select', {id:'test-bench'})")
    wait_for(lambda: browser.js("typeof releaseDefinition === 'function'"))
    browser.js("post('/api/simulations/select', {id:'water-chiller-01'})")
    browser.ready('water-chiller-01')
    browser.js('releaseDefinition()')
    time.sleep(.2)
    assert browser.js('config.id') == 'water-chiller-01'
    assert browser.js("document.querySelectorAll('.metric').length") == 12
    browser.select('test-bench')
    browser.js("""window.fetch = (...args) => {
      if (String(args[0]).startsWith('/api/visualisation') && !window.heldAsset) {
        window.heldAsset = true; const realResponse = originalFetch(...args);
        return new Promise(resolve => { window.releaseAsset = () => realResponse.then(resolve); });
      }
      return originalFetch(...args);
    };""")
    browser.js("post('/api/simulations/select', {id:'water-chiller-01'})")
    wait_for(lambda: browser.js("typeof releaseAsset === 'function'"))
    browser.js("post('/api/simulations/select', {id:'test-bench'})")
    browser.ready('test-bench')
    browser.js('releaseAsset()')
    time.sleep(.2)
    assert browser.js('config.id') == 'test-bench'
    assert browser.js("document.querySelector('#schematic svg') === null")
    assert browser.js('Object.keys(charts).length') == 2


@pytest.mark.parametrize('browser', ['expanded'], indirect=True)
def test_expanded_installations_devices_interfaces_and_degraded_state(browser):
    browser, root = browser
    assert browser.js("document.querySelectorAll('.device-card').length") == 1
    assert browser.js("document.querySelectorAll('.interface-card').length") == 1
    assert browser.js('Object.keys(charts).length') == 4
    browser.select('chiller-opcua')
    assert browser.js("document.querySelector('#interface-plc_ua').textContent.includes('urn:nexus-n3:chiller')")
    assert browser.js("document.querySelectorAll('#interface-plc_ua tbody tr').length") == 12
    assert browser.js("document.getElementById('legacy-map').hidden")
    browser.select('chiller-hybrid')
    assert browser.js("document.querySelectorAll('.device-card').length") == 5
    assert browser.js("document.querySelectorAll('.interface-card').length") == 3
    assert browser.js("document.getElementById('device-supply_probe').textContent.includes('Independent sampled')")
    assert browser.js("document.getElementById('device-age-supply_probe-temperature').textContent.includes('sample')")
    assert browser.js("document.querySelector('#schematic svg') !== null")
    browser.js("document.getElementById('interface-toggle-power_tcp').click()")
    wait_for(lambda: browser.js('current.interfaces.power_tcp.desired_enabled === false'))
    assert browser.js('current.interfaces.plc_tcp.enabled')
    browser.js("document.getElementById('interface-toggle-power_tcp').click()")
    wait_for(lambda: browser.js('current.interfaces.power_tcp.enabled'))
    browser.js("document.getElementById('interface-toggle-instruments_rtu').click()")
    wait_for(lambda: browser.js('current.degraded === true'))
    assert browser.js('current.lifecycle') == 'running'
    assert browser.js('current.interfaces.plc_tcp.enabled && current.interfaces.power_tcp.enabled')
    assert browser.js("document.getElementById('simulation-status').textContent.includes('degraded')")
    assert browser.js("document.getElementById('interface-status-instruments_rtu').classList.contains('interface-error')")
    browser.js("document.getElementById('interface-toggle-instruments_rtu').click()")
    wait_for(lambda: browser.js('current.degraded === false'))
    browser.select('chiller-opcua')
    assert browser.js("document.querySelectorAll('.device-card').length") == 1
    assert browser.js("document.querySelectorAll('.interface-card').length") == 1
    assert browser.js("document.getElementById('device-power_meter') === null")


def test_obsolete_equipment_control_cannot_mutate_selected_runtime(browser):
    browser, root = browser
    browser.js("window.oldControl=document.getElementById('control-enabled')")
    browser.select('test-bench')
    browser.js("oldControl.checked=false; oldControl.dispatchEvent(new Event('change'))")
    time.sleep(.25)
    assert browser.js("current.controls.enabled") is True
    assert browser.js("fetch('/api/state').then(r=>r.json()).then(s=>s.controls.enabled)") is True
    browser.js("document.getElementById('control-enabled').click()")
    wait_for(lambda: browser.js('current.controls.enabled === false'))


@pytest.mark.parametrize('browser', ['expanded'], indirect=True)
def test_obsolete_interface_and_reset_handlers_keep_original_authorship(browser):
    browser, root = browser
    browser.js("""window.obsoleteInterface=document.getElementById('interface-toggle-plc_tcp');
      window.obsoleteEquipment=document.getElementById('control-enabled');""")
    browser.select('chiller-hybrid')  # Reuses plc_tcp with another device map.
    browser.js("""window.savedFetch=fetch; window.controlRequests=[];
      window.fetch=(url,options)=>{if(options?.method==='POST') controlRequests.push(String(url));return savedFetch(url,options)};
      obsoleteInterface.click(); obsoleteEquipment.checked=false;
      obsoleteEquipment.dispatchEvent(new Event('change'));""")
    time.sleep(.2)
    assert browser.js('controlRequests.length') == 0
    assert browser.js("fetch('/api/state').then(r=>r.json()).then(s=>s.interfaces.plc_tcp.desired_enabled && s.controls.enabled)")
    browser.js("window.removedInterface=document.getElementById('interface-toggle-power_tcp')")
    browser.select('chiller-opcua')
    browser.js('controlRequests=[]; removedInterface.click()')
    time.sleep(.2)
    assert browser.js('controlRequests.length') == 0
    assert browser.js("fetch('/api/state').then(r=>r.json()).then(s=>s.interfaces.plc_ua.desired_enabled)")
    browser.js("""window.beforeResetControl=document.getElementById('control-enabled');
      window.beforeResetInterface=document.getElementById('interface-toggle-plc_ua');
      window.beforeResetPause=document.querySelector('[data-action=pause]').onclick;""")
    browser.js("post('/api/simulation',{action:'reset'})")
    browser.ready('chiller-opcua')
    browser.js("""controlRequests=[]; beforeResetControl.checked=false;
      beforeResetControl.dispatchEvent(new Event('change')); beforeResetInterface.click(); beforeResetPause();""")
    time.sleep(.2)
    assert browser.js('controlRequests.length') == 0
    assert browser.js("fetch('/api/state').then(r=>r.json()).then(s=>s.controls.enabled && s.interfaces.plc_ua.desired_enabled && s.lifecycle==='running')")
    browser.js("document.getElementById('interface-toggle-plc_ua').click()")
    wait_for(lambda: browser.js('current.interfaces.plc_ua.desired_enabled === false'))
    browser.js("document.getElementById('control-enabled').click()")
    wait_for(lambda: browser.js('current.controls.enabled === false'))


def test_obsolete_handlers_rejected_after_real_websocket_reconnect(browser):
    browser, root = browser
    browser.js("""window.preDisconnectControl=document.getElementById('control-enabled');
      window.preDisconnectToggle=document.getElementById('modbus-toggle').onclick;
      window.preDisconnectGeneration=current.generation; window.preDisconnectEpoch=connectionEpoch;""")
    # CDP enumerates the real page WebSocket; close it to exercise onclose/reconnect.
    prototype = browser.call('Runtime.evaluate', {'expression':'WebSocket.prototype'})['result']['objectId']
    sockets = browser.call('Runtime.queryObjects', {'prototypeObjectId':prototype})['objects']['objectId']
    browser.call('Runtime.callFunctionOn', {'objectId':sockets,
        'functionDeclaration':"function(){this.find(s=>s.url.endsWith('/ws') && s.readyState===1).close()}"})
    wait_for(lambda: browser.js('connectionEpoch > preDisconnectEpoch'))
    browser.ready('water-chiller-01')
    assert browser.js('current.generation === preDisconnectGeneration')
    browser.js("""window.savedFetch=fetch;window.obsoleteRequests=[];
      window.fetch=(url,options)=>{if(options?.method==='POST') obsoleteRequests.push(String(url));return savedFetch(url,options)};
      preDisconnectControl.checked=false;preDisconnectControl.dispatchEvent(new Event('change'));preDisconnectToggle();""")
    time.sleep(.2)
    assert browser.js('obsoleteRequests.length') == 0
    assert browser.js("fetch('/api/state').then(r=>r.json()).then(s=>s.controls.enabled && s.modbus.desired_enabled)")
    browser.js("document.getElementById('control-enabled').click()")
    wait_for(lambda: browser.js('current.controls.enabled === false'))


@pytest.mark.parametrize('browser', ['expanded'], indirect=True)
def test_endress_hauser_topology_selection_presentation_and_interfaces(browser):
    browser, root = browser
    browser.select('endress-hauser-topology')
    assert browser.js("document.querySelectorAll('.interface-card').length") == 6
    assert browser.js("document.querySelectorAll('.device-card').length") == 21
    assert browser.js("document.querySelectorAll('#controls input').length") == 0
    assert browser.js("document.querySelectorAll('#schematic svg').length") == 1
    assert browser.js("document.querySelector('#schematic svg').textContent.includes('CompactLogix L2')")
    assert browser.js("document.getElementById('live-0').textContent.includes('kW')")
    # This fixture remaps all TCP ports; only interface cards should show endpoints.
    assert browser.js("""Object.entries(config.interfaces).every(([id, iface]) => {
      const svg = document.querySelector('#schematic svg');
      const labels = [...svg.querySelectorAll('text')].map(e => e.textContent);
      return labels.filter(label => label === id).length === 1 &&
        !svg.textContent.includes(iface.host) &&
        !/127\\.0\\.0\\.1|:503[0-5]/.test(svg.textContent) &&
        document.getElementById('interface-' + id).textContent.includes(`${iface.host}:${iface.port}`);
    })""")
    assert browser.js("""config.visualisation.bindings.every(binding =>
      document.getElementById(binding.element).textContent ===
        current.values[binding.variable].toFixed(binding.precision) + binding.suffix)""")
    # Capture the rendered SVG for visual inspection, including content below the fold.
    import base64
    bounds = browser.js("JSON.stringify((()=>{const r=document.querySelector('#schematic svg').getBoundingClientRect();return {x:r.x+scrollX,y:r.y+scrollY,width:r.width,height:r.height,scale:1}})())")
    capture = browser.call('Page.captureScreenshot', {'format':'png', 'captureBeyondViewport':True, 'clip':json.loads(bounds)})
    (root.parent/'endress-hauser-topology.png').write_bytes(base64.b64decode(capture['data']))
    assert browser.js("Object.values(config.interfaces).every(i => i.type === 'modbus_tcp')")
    assert browser.js("document.querySelector('#interface-rtu_tcp').textContent.includes('13')")
    browser.js("document.getElementById('interface-toggle-pulse_tcp').click()")
    wait_for(lambda: browser.js('current.interfaces.pulse_tcp.desired_enabled === false'))
    assert browser.js('current.interfaces.rh33_tcp.enabled && current.interfaces.rsg45_tcp.enabled')
    browser.js("document.getElementById('interface-toggle-pulse_tcp').click()")
    wait_for(lambda: browser.js('current.interfaces.pulse_tcp.enabled'))
    browser.select('chiller-modbus')
    assert browser.js("document.querySelectorAll('.interface-card').length") == 1
    browser.select('endress-hauser-topology')
    assert browser.js("document.querySelectorAll('.interface-card').length") == 6
