import time
import yaml
from fastapi.testclient import TestClient
from industrial_simulator.web.app import create_app

def test_lifecycle_and_browser(config,free_port,tmp_path):
    config.modbus.port=free_port
    config.visualisation.svg=None
    path=tmp_path/'simulation.yaml';path.write_text(yaml.safe_dump(config.model_dump(),sort_keys=False))
    app=create_app(path)
    with TestClient(app) as c:
        assert c.get('/health').json()=={'status':'ok'}
        assert c.get('/').status_code==200
        assert c.get('/static/app.js').status_code==200
        assert c.get('/api/config').json()['id']==config.id
        with c.websocket_connect('/ws') as ws:
            s=ws.receive_json();assert s['values']['pump_running']
        assert c.post('/api/controls',json={'setpoint':8}).json()['values']['temperature_setpoint']==8
        assert c.post('/api/controls',json={'setpoint':200}).status_code==422
        assert c.post('/api/simulation',json={'action':'pause'}).json()['running'] is False
        before=c.get('/api/state').json()['elapsed'];time.sleep(.15)
        assert c.get('/api/state').json()['elapsed']==before
        assert c.post('/api/simulation',json={'action':'start'}).json()['running']
        time.sleep(.15);assert c.get('/api/state').json()['elapsed']>before
        assert c.post('/api/simulation',json={'action':'reset'}).json()['controls']['setpoint']==7
        assert not c.post('/api/modbus',json={'enabled':False}).json()['modbus']['enabled']
        assert c.get('/health').status_code==200
        assert c.post('/api/modbus',json={'enabled':True}).json()['modbus']['enabled']
    assert app.state.task.done() and app.state.interface.server is None

def test_environment_overrides(config,free_port,tmp_path,monkeypatch):
    config.visualisation.svg=None
    path=tmp_path/'simulation.yaml';path.write_text(yaml.safe_dump(config.model_dump(),sort_keys=False))
    monkeypatch.setenv('MODBUS_PORT',str(free_port));monkeypatch.setenv('MODBUS_UNIT_ID','7')
    app=create_app(path)
    assert app.state.engine.config.modbus.port==free_port
    assert app.state.engine.config.modbus.unit_id==7

def test_failed_engine_health_and_cleanup(config,free_port,tmp_path):
    config.modbus.port=free_port;config.visualisation.svg=None
    path=tmp_path/'simulation.yaml';path.write_text(yaml.safe_dump(config.model_dump(),sort_keys=False))
    app=create_app(path)
    def fail(dt):raise RuntimeError('engine failure under test')
    with TestClient(app) as c:
        app.state.engine.advance=fail
        time.sleep(.15)
        assert c.get('/health').status_code==503
        assert app.state.interface.server is None
        state=c.get('/api/state').json()
        assert state['lifecycle']=='failed' and state['stale'] and not state['running']
        assert 'engine failure under test' in state['error']
        assert c.get('/api/simulations').status_code==200
        assert c.post('/api/simulations/select',json={'id':config.id}).status_code==200
        assert c.get('/health').status_code==200
    assert app.state.interface.server is None
