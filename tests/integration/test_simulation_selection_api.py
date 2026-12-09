from pathlib import Path
import shutil

from fastapi.testclient import TestClient
import pytest

from industrial_simulator.web.app import create_app

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def selection_app(tmp_path, free_port, monkeypatch):
    root = tmp_path / 'simulations'
    root.mkdir()
    for legacy in ('chiller', 'test-bench'):
        shutil.copytree(ROOT / 'simulations' / legacy, root / legacy)
    monkeypatch.setenv('MODBUS_PORT', str(free_port))
    app = create_app(root / 'chiller/simulation.yaml', simulation_root=root)
    with TestClient(app) as client:
        yield client, app, root
    assert app.state.task.done() and app.state.interface.server is None


def test_catalogue_refresh_and_assets_are_not_hot_reloaded(selection_app):
    client, app, root = selection_app
    catalogue = client.get('/api/simulations').json()
    assert [entry['id'] for entry in catalogue['entries']] == ['test-bench', 'water-chiller-01']
    generation = client.get('/api/state').json()['generation']
    old_svg = client.get('/api/visualisation', params={'generation': generation}).content
    svg = root / 'chiller/visualisation.svg'
    svg.write_text(svg.read_text().replace('CHILLER / CH-01', 'CHILLER / CH-02'))
    broken = root / 'broken'
    broken.mkdir()
    (broken / 'simulation.yaml').write_text('id: broken\n')
    assert len(client.get('/api/simulations').json()['entries']) == 2
    refreshed = client.post('/api/simulations/refresh').json()
    assert len(refreshed['entries']) == 3
    assert not next(e for e in refreshed['entries'] if e['id'] == 'broken')['available']
    assert client.get('/api/visualisation').content == old_svg
    assert client.get('/api/state').json()['generation'] == generation
    response = client.post('/api/simulations/select', json={'id': 'water-chiller-01'})
    assert response.status_code == 200 and response.json()['generation'] > generation
    assert client.get('/api/visualisation').content != old_svg
    assert client.get('/api/config', params={'generation': generation}).status_code == 409
    assert client.get('/api/visualisation', params={'generation': generation}).status_code == 409


def test_websocket_definition_consistency_and_generation_guards(selection_app):
    client, app, root = selection_app
    with client.websocket_connect('/ws') as websocket:
        initial = websocket.receive_json()
        generation = initial['generation']
        selected = client.post('/api/simulations/select', json={'id': 'test-bench'},
                               headers={'If-Match': str(generation)}).json()
        assert selected['active_id'] == 'test-bench'
        for _ in range(20):
            snapshot = websocket.receive_json()
            if snapshot['generation'] == selected['generation']:
                break
        else:
            pytest.fail('WebSocket never published the selected generation')
        assert snapshot['active_id'] == 'test-bench'
        assert set(snapshot['values']) == {'reference', 'wave', 'noise', 'count'}
        definition = client.get('/api/config', params={'generation': snapshot['generation']}).json()
        assert definition['id'] == snapshot['active_id'] and not definition['visualisation']['svg']
        assert client.get('/api/visualisation').status_code == 404
        for path, body in [('/api/controls', {'enabled': False}), ('/api/simulation', {'action': 'reset'}),
                           ('/api/modbus', {'enabled': False}),
                           ('/api/simulations/select', {'id': 'water-chiller-01'})]:
            response = client.post(path, json=body, headers={'If-Match': str(generation)})
            assert response.status_code == 409 and 'Obsolete' in response.json()['detail']
        assert client.get('/api/state').json()['controls']['enabled'] is True
        reset = client.post('/api/simulation', json={'action': 'reset'},
                            headers={'If-Match': str(snapshot['generation'])}).json()
        assert reset['generation'] > snapshot['generation'] and reset['elapsed'] == 0


def test_health_semantics_and_legacy_actions(selection_app):
    client, app, root = selection_app
    for action, expected in [('pause', 'paused'), ('stop', 'stopped'), ('start', 'running'), ('reset', 'running')]:
        response = client.post('/api/simulation', json={'action': action})
        assert response.status_code == 200 and response.json()['lifecycle'] == expected
        assert client.get('/health').json() == {'status': 'ok'}
    assert client.post('/api/modbus', json={'enabled': False}).status_code == 200
    assert client.get('/health').status_code == 200
    assert client.post('/api/simulation', json={'action': 'reset'}).json()['modbus']['enabled'] is False
    assert client.post('/api/controls', json={'setpoint': 9}).json()['values']['temperature_setpoint'] == 9


def test_bad_selection_keeps_live_state_and_disallows_arbitrary_paths(selection_app):
    client, app, root = selection_app
    before = app.state.manager.active
    for identity in ['missing', str(root / 'test-bench/simulation.yaml'), '../test-bench/simulation.yaml']:
        response = client.post('/api/simulations/select', json={'id': identity})
        assert response.status_code == 422
        assert app.state.manager.active is before and not before.task.done()
        assert response.json()['state']['lifecycle'] == 'running'


def test_invalid_initial_configuration_keeps_catalogue_and_allows_recovery(tmp_path, free_port, monkeypatch):
    root = tmp_path / 'simulations'
    root.mkdir()
    for legacy in ('chiller', 'test-bench'):
        shutil.copytree(ROOT / 'simulations' / legacy, root / legacy)
    (root / 'chiller/simulation.yaml').write_text('id: invalid\n')
    monkeypatch.setenv('MODBUS_PORT', str(free_port))
    app = create_app(root / 'chiller/simulation.yaml', simulation_root=root)
    with TestClient(app) as client:
        assert client.get('/').status_code == 200
        assert client.get('/health').status_code == 503
        state = client.get('/api/state').json()
        assert state['active_id'] is None and state['lifecycle'] == 'failed' and state['error']
        assert client.get('/api/simulations').status_code == 200
        response = client.post('/api/simulations/select', json={'id': 'test-bench'})
        assert response.status_code == 200 and response.json()['active_id'] == 'test-bench'
        assert client.get('/health').status_code == 200


def test_explicit_root_contains_initial_configuration(tmp_path):
    root = tmp_path / 'empty'
    root.mkdir()
    app = create_app(ROOT / 'simulations/chiller/simulation.yaml', simulation_root=root)
    with TestClient(app) as client:
        assert client.get('/health').status_code == 503
        assert 'outside' in client.get('/api/state').json()['error']
        assert client.get('/api/state').json()['active_id'] is None
