from pathlib import Path
import shutil
import pytest
import yaml

from industrial_simulator.configuration import load
from industrial_simulator.configuration.catalogue import prepare, SimulationCatalogue
from industrial_simulator.engine import Engine
from industrial_simulator.engine.instruments import InstrumentEngine

ROOT = Path(__file__).resolve().parents[2] / 'simulations'

@pytest.fixture
def tree(tmp_path):
    root = tmp_path/'simulations'
    shutil.copytree(ROOT, root)
    return root

def change(path, function):
    data = yaml.safe_load(path.read_text()); function(data)
    path.write_text(yaml.safe_dump(data, sort_keys=False))

def test_legacy_and_composed_equipment_are_identical():
    legacy = Engine(load(ROOT/'chiller/simulation.yaml'))
    composed = InstrumentEngine(prepare(ROOT/'installations/chiller-modbus/simulation.yaml', ROOT).config)
    events = {3:{'setpoint':9},11:{'pump_enabled':False},20:{'pump_enabled':True},25:{'fault':12},31:{'fault':0},40:{'compressor_enabled':False},60:{'enabled':False},70:{'enabled':True},80:{'compressor_enabled':True}}
    for _ in range(2):
        for step in range(100):
            if step in events:
                legacy.set_controls(events[step]); composed.set_controls(events[step])
            legacy.advance(.1); composed.advance(.1)
            assert legacy.values == composed.values
            assert legacy.controls == composed.controls
            assert legacy.rng.getstate() == composed.rng.getstate()
            assert legacy.last == composed.last and legacy.next == composed.next
            assert composed.device_values['plc'] == composed.values
        legacy.reset(); composed.reset()


def test_sampling_aliases_and_independent_random_streams():
    config = prepare(ROOT/'installations/chiller-hybrid/simulation.yaml', ROOT).config
    a, b = InstrumentEngine(config), InstrumentEngine(config.model_copy(deep=True))
    b.config.devices.pop('flow_probe')
    b.reset()
    initial = a.device_values['supply_probe'].copy()
    a.advance(.2); b.advance(.2)
    assert a.device_values['supply_probe'] == initial
    assert a.device_times['flow_probe']['flow'] == pytest.approx(.2)
    for step in range(100):
        a.advance(.1); b.advance(.1)
        assert a.values == b.values
        assert a.device_values['supply_probe'] == b.device_values['supply_probe']
        assert a.device_values['power_meter'] == b.device_values['power_meter']
        assert a.device_values['plc'] == a.values
    assert a.device_revisions['plc']['pump_running'] == 0
    before = a.snapshot(); a.running = False; a.advance(10)
    assert a.snapshot()['devices'] == before['devices']
    a.set_controls({'pump_enabled':False})
    assert not a.device_values['plc']['pump_running']
    assert a.device_revisions['plc']['pump_running'] == 1
    old = a.device_values['supply_probe'].copy()
    a.set_controls({'setpoint':9})
    assert a.device_values['supply_probe'] == old


@pytest.mark.parametrize('file,mutate,match', [
 ('installations/chiller-modbus/simulation.yaml', lambda d:d.update(schema_version=9), 'version'),
 ('installations/chiller-modbus/simulation.yaml', lambda d:d.update(model='../../missing.yaml'), 'missing'),
 ('devices/temperature-probe.yaml', lambda d:d['inputs']['process'].update(unit='K'), 'binding'),
 ('devices/temperature-probe.yaml', lambda d:d['measurements']['temperature'].update(interval=.001), 'faster'),
 ('devices/chiller-plc.yaml', lambda d:d['aliases'].update(unknown='missing'), 'unknown'),
 ('mappings/chiller-modbus.yaml', lambda d:d['mappings'][1].update(address=0), 'overlapping'),
 ('mappings/chiller-opcua.yaml', lambda d:d['mappings'][1].update(node_id='plc.supply_temperature'), 'duplicate'),
 ('installations/chiller-hybrid/simulation.yaml', lambda d:d['interfaces']['power_tcp'].update(port=5020), 'colliding'),
 ('installations/chiller-hybrid/simulation.yaml', lambda d:d['interfaces']['plc_tcp']['devices'][1].update(unit_id=1), 'duplicate unit'),
 ('installations/chiller-hybrid/simulation.yaml', lambda d:d['devices']['supply_probe']['bindings'].update(extra='supply_temperature'), 'bindings'),
])
def test_invalid_composition_has_source_context(tree,file,mutate,match):
    change(tree/file, mutate)
    installation = 'chiller-opcua' if 'opcua' in file else 'chiller-hybrid' if ('temperature' in file or 'hybrid' in file) else 'chiller-modbus'
    with pytest.raises(ValueError,match=match) as failure:
        prepare(tree/f'installations/{installation}/simulation.yaml',tree)
    assert str(tree) in str(failure.value)


def test_duplicate_keys_versions_and_containment(tree,tmp_path):
    path=tree/'models/chiller/model.yaml'
    path.write_text(path.read_text()+'seed: 9\n')
    with pytest.raises(ValueError,match='Duplicate key'):
        prepare(tree/'installations/chiller-modbus/simulation.yaml',tree)
    shutil.copy(ROOT/'models/chiller/model.yaml', path)
    outside=tmp_path/'outside.yaml';shutil.copy(path,outside);path.unlink();path.symlink_to(outside)
    with pytest.raises(ValueError,match='escapes'):
        prepare(tree/'installations/chiller-modbus/simulation.yaml',tree)


def test_catalogue_explicit_entries_and_deterministic_resolution(tree):
    catalogue=SimulationCatalogue(tree)
    assert len(catalogue.entries)==6 and all(e['available'] for e in catalogue.entries)
    a=catalogue.resolve('chiller-modbus');b=catalogue.resolve('chiller-modbus')
    assert a.fingerprint==b.fingerprint and a.config==b.config
    model=tree/'models/chiller/model.yaml'
    change(model,lambda d:d.update(seed=17))
    assert a.config.seed==42 and catalogue.resolve('chiller-modbus').config.seed==17


def test_model_and_presentation_errors_name_the_source_file(tree):
    path=tree/'models/chiller/model.yaml'
    change(path,lambda d:d['signals']['supply_temperature']['behaviour'].update(value={'ref':'missing'}))
    with pytest.raises(ValueError) as failure:prepare(tree/'installations/chiller-modbus/simulation.yaml',tree)
    assert str(path) in str(failure.value)
    shutil.copy(ROOT/'models/chiller/model.yaml',path)
    presentation=tree/'models/chiller/presentation.yaml'
    change(presentation,lambda d:d.update(charts=['missing']))
    with pytest.raises(ValueError) as failure:prepare(tree/'installations/chiller-modbus/simulation.yaml',tree)
    assert str(presentation) in str(failure.value)


def test_global_overrides_and_effective_bind_collisions(tree):
    from industrial_simulator.runtime import SimulationManager
    manager=SimulationManager(tree,tree/'installations/chiller-modbus/simulation.yaml',overrides={'port':15020})
    assert manager._prepare('chiller-modbus').config.interfaces['plc_tcp'].port==15020
    with pytest.raises(ValueError,match='ambiguous'):manager._prepare('chiller-hybrid')
    manager=SimulationManager(tree,tree/'installations/chiller-modbus/simulation.yaml',bind_host='0.0.0.0')
    assert all(i.host=='0.0.0.0' for i in manager._prepare('chiller-hybrid').config.interfaces.values() if i.type!='modbus_rtu')
    path=tree/'installations/chiller-hybrid/simulation.yaml'
    def collide(data):data['interfaces']['power_tcp'].update(host='127.0.0.2',port=5020)
    change(path,collide)
    # Distinct local binds are valid until an explicit container override merges them.
    assert prepare(path,tree)
    with pytest.raises(ValueError,match='colliding'):manager._prepare('chiller-hybrid')
