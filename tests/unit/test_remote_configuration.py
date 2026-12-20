from pathlib import Path
import shutil
import os
import subprocess
import sys
from unittest.mock import Mock

import pytest
import yaml

from industrial_simulator.configuration.catalogue import prepare
from industrial_simulator.engine.instruments import InstrumentEngine
from industrial_simulator.acquisition.modbus import AcquisitionError, AcquisitionStopped, load_configuration, read_measurements
from industrial_simulator.acquisition.remote import RemoteSettings, validate_remote

ROOT = Path(__file__).resolve().parents[2] / 'simulations'
NETWORK = ROOT/'installations/chiller-network/simulation.yaml'


def test_exact_inventory_maps_and_independent_temperatures():
    config = prepare(NETWORK, ROOT).config
    validate_remote(config)
    interface, = config.interfaces.values()
    assert interface.type == 'modbus_tcp' and interface.port == 5020
    assert {a.device: a.unit_id for a in interface.devices} == {
        'supply_probe': 11, 'return_probe': 14, 'power_meter': 2, 'pressure_probe': 12, 'flow_probe': 13}
    for a in interface.devices:
        m, = a.mappings
        assert (m.table, m.address, m.encoding, m.scale, m.word_order) == ('input', 0, 'float32', 1, 'big')
        assert all(not m.alias for m in config.devices[a.device].measurements.values())
    assert len(config.devices) == 5
    assert config.devices['return_probe'].measurements['temperature'].source == 'return_temperature'
    a, b = InstrumentEngine(config), InstrumentEngine(config.model_copy(deep=True))
    b.config.devices['supply_probe'].seed = 99
    b.reset()
    assert a.instrument_rng[('supply_probe','temperature')] is not a.instrument_rng[('return_probe','temperature')]
    for _ in range(10):
        a.advance(.1); b.advance(.1)
        assert a.device_values['return_probe'] == b.device_values['return_probe']
    assert a.device_values['supply_probe'] != b.device_values['supply_probe']
    assert a.device_times['return_probe']['temperature'] == pytest.approx(1)
    assert a.device_revisions['return_probe']['temperature'] == 2
    before = a.snapshot()['devices']; a.reset()
    for _ in range(10): a.advance(.1)
    assert a.snapshot()['devices'] == before


@pytest.mark.parametrize('target,binding', [
    ('missing', {'device':'supply_probe','measurement':'temperature'}),
    ('setpoint', {'device':'supply_probe','measurement':'temperature'}),
    ('supply_temperature', {'device':'missing','measurement':'temperature'}),
    ('supply_temperature', {'device':'supply_probe','measurement':'missing'}),
    ('supply_temperature', {'device':'flow_probe','measurement':'flow'}),
    ('compressor_speed', {'device':'supply_probe','measurement':'temperature'}),
])
def test_invalid_projection_has_context(tmp_path, target, binding):
    root = tmp_path/'simulations'; shutil.copytree(ROOT, root)
    path = root/'installations/chiller-network/simulation.yaml'
    data = yaml.safe_load(path.read_text()); data['remote_presentation'] = {target: binding}
    path.write_text(yaml.safe_dump(data))
    with pytest.raises(ValueError, match='remote presentation') as error:
        prepare(path, root)
    assert str(path) in str(error.value) and target in str(error.value)


def test_projection_rejects_unmapped_and_ambiguous_source(tmp_path):
    root = tmp_path/'simulations'; shutil.copytree(ROOT, root)
    path = root/'mappings/temperature-probe-modbus.yaml'
    data = yaml.safe_load(path.read_text())
    data['mappings'].append({**data['mappings'][0], 'address': 2})
    path.write_text(yaml.safe_dump(data))
    with pytest.raises(ValueError, match='unambiguous'):
        prepare(root/'installations/chiller-network/simulation.yaml', root)
    shutil.copyfile(ROOT/'mappings/temperature-probe-modbus.yaml', path)
    device_path = root/'devices/temperature-probe.yaml'
    device = yaml.safe_load(device_path.read_text())
    device['measurements']['secondary'] = dict(device['measurements']['temperature'])
    device_path.write_text(yaml.safe_dump(device))
    path = root/'installations/chiller-network/simulation.yaml'
    data = yaml.safe_load(path.read_text())
    data['remote_presentation']['supply_temperature']['measurement'] = 'secondary'
    path.write_text(yaml.safe_dump(data))
    with pytest.raises(ValueError, match='unambiguous'):
        prepare(path, root)
    with pytest.raises(ValueError):
        validate_remote(prepare(ROOT/'installations/chiller-hybrid/simulation.yaml', ROOT).config)
    with pytest.raises(ValueError, match='remote_presentation'):
        validate_remote(prepare(ROOT/'installations/chiller-modbus/simulation.yaml', ROOT).config)


def test_duplicate_projection_target_rejected(tmp_path):
    root = tmp_path/'simulations'; shutil.copytree(ROOT, root)
    path = root/'installations/chiller-network/simulation.yaml'
    path.write_text(path.read_text()+'  supply_temperature: {device: return_probe, measurement: temperature}\n')
    with pytest.raises(ValueError, match='Duplicate key'):
        prepare(path, root)


def test_nonfinite_wire_values_rejected():
    cfg = load_configuration(NETWORK, interface='gateway_tcp', device='supply_probe')
    client = Mock()
    client.read_input_registers.return_value = Mock(isError=lambda: False, registers=[0x7fc0,0])
    with pytest.raises(AcquisitionError, match='nonfinite'):
        read_measurements(client, cfg)


def test_process_mode_and_override_validation(monkeypatch):
    from industrial_simulator.web.app import create_app
    monkeypatch.setenv('MEASUREMENT_SOURCE', 'unknown')
    with pytest.raises(ValueError, match='MEASUREMENT_SOURCE'): create_app()
    monkeypatch.setenv('MEASUREMENT_SOURCE', 'remote-modbus')
    monkeypatch.delenv('SIMULATION_PATH', raising=False)
    with pytest.raises(ValueError, match='explicit SIMULATION_PATH'): create_app()
    monkeypatch.setenv('REMOTE_MODBUS_HOST', '127.0.0.1')
    monkeypatch.setenv('MODBUS_PORT', '5020')
    with pytest.raises(ValueError, match='remove server'): create_app(NETWORK)


def test_cli_default_yaml_survives_relocated_package(tmp_path):
    # Model a non-editable installation: package and CLI live in different trees.
    package_root = tmp_path/'lib'
    shutil.copytree(ROOT.parent/'src/industrial_simulator', package_root/'industrial_simulator')
    probe = '''import argparse, runpy, sys
from pathlib import Path
import industrial_simulator
assert Path(industrial_simulator.__file__).is_relative_to(Path(sys.argv[2]))
reader = runpy.run_path(sys.argv[1])
assert len(reader['load_configuration']().modbus.mappings) == 12
parser = argparse.ArgumentParser()
reader['connection_arguments'](parser)
assert parser.parse_args([]).simulation == Path(sys.argv[1]).resolve().parents[1]/'simulations/chiller/simulation.yaml'
'''
    result = subprocess.run([sys.executable,'-c',probe,str(ROOT.parent/'scripts/read_modbus.py'),str(package_root)],
                            cwd=tmp_path, env={**os.environ,'PYTHONPATH':str(package_root)},
                            text=True,capture_output=True,timeout=10)
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize('options', [dict(host=''), dict(host='0.0.0.0'), dict(host='x',interval=float('nan')),
    dict(host='x', interval=0.), dict(host='x', interval=2.,stale_after=1.),dict(host='x',port=0)])
def test_remote_settings_validation(options):
    with pytest.raises(ValueError): RemoteSettings(**options)


def test_stop_between_grouped_reads():
    cfg = load_configuration(ROOT/'chiller/simulation.yaml')
    client = Mock()
    client.read_discrete_inputs.return_value = Mock(isError=lambda: False, bits=[True, True])
    stopped = iter([False, True])
    with pytest.raises(AcquisitionStopped):
        read_measurements(client, cfg, stopped=lambda: next(stopped))
    client.read_discrete_inputs.assert_called_once()
    client.read_holding_registers.assert_not_called()
    client.read_input_registers.assert_not_called()
