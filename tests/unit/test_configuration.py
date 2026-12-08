import pytest
import yaml
from industrial_simulator.configuration import Simulation, load

@pytest.mark.parametrize('change,match', [
 (lambda c:c['measurements']['flow_rate'].update(interval=0.01),'faster'),
 (lambda c:c['measurements']['flow_rate']['behaviour'].update(value={'ref':'missing'}),'references'),
 (lambda c:c['modbus']['mappings'][1].update(address=1),'overlapping'),
 (lambda c:c['modbus']['mappings'][0].update(address=65535),'exceeds'),
 (lambda c:c['modbus'].update(unit_id=0),'greater'),
 (lambda c:c['modbus']['mappings'][0].update(scale=0),'greater'),
 (lambda c:c['modbus']['mappings'][0].update(encoding='bool'),'discrete'),
 (lambda c:c['controls']['setpoint'].update(initial=100),'maximum'),
 (lambda c:c['measurements']['pump_running']['behaviour'].update(noise=1),'deterministic'),
 (lambda c:c.update(arbitrary_python='print(1)'),'Extra inputs'),
])
def test_invalid(config,change,match):
    data=config.model_dump();change(data)
    with pytest.raises(ValueError,match=match): Simulation.model_validate(data)

def test_bad_file(tmp_path):
    path=tmp_path/'bad.yaml';path.write_text('broken: [')
    with pytest.raises(ValueError,match='Configuration'):load(path)

def test_path_escape(config,tmp_path):
    data=config.model_dump();data['visualisation']['svg']='../secret.svg'
    p=tmp_path/'simulation.yaml';p.write_text(yaml.safe_dump(data,sort_keys=False))
    with pytest.raises(ValueError,match='within'):load(p)

@pytest.mark.parametrize('change,match', [
 (lambda c:c['measurements']['pump_running']['behaviour'].update(value=1),'incompatible'),
 (lambda c:c['measurements']['pump_running']['behaviour'].update(kind='random'),'boolean'),
 (lambda c:c['modbus']['mappings'][0].update(encoding='uint16',scale=.00001),'exceeds encoding'),
 (lambda c:c['measurements']['flow_rate'].update(minimum=20),'minimum'),
])
def test_invalid_types_and_encodings(config,change,match):
    data=config.model_dump();change(data)
    with pytest.raises(ValueError,match=match):Simulation.model_validate(data)

def test_generic_equipment():
    from pathlib import Path
    from industrial_simulator.engine import Engine
    path=Path(__file__).resolve().parents[2]/'simulations/test-bench/simulation.yaml'
    config=load(path);engine=Engine(config);engine.advance(1)
    assert engine.values['count']==1 and engine.values['reference']==5
    assert engine.values['wave']!=5 and config.visualisation.svg is None

def test_missing_svg_binding(config,tmp_path):
    data=config.model_dump();data['visualisation']['svg']='asset.svg'
    (tmp_path/'asset.svg').write_text('<svg xmlns="http://www.w3.org/2000/svg"/>')
    path=tmp_path/'simulation.yaml';path.write_text(yaml.safe_dump(data,sort_keys=False))
    with pytest.raises(ValueError,match='binding elements'):load(path)
