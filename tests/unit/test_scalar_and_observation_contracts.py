"""Scalar contracts and observation validation without protocol servers or RNG draws."""
from pathlib import Path
import random
import shutil

import pytest
import yaml

from industrial_simulator.configuration.catalogue import prepare
from industrial_simulator.engine.instruments import InstrumentEngine
from industrial_simulator.protocols.opcua_values import scalar_value
from industrial_simulator.measurement_values import instrument_value, initial_values
from industrial_simulator.configuration.installation import DeviceMeasurement

ROOT = Path(__file__).resolve().parents[2]/'simulations'

@pytest.mark.parametrize('value', [0, 0., 2900, 2900., -(2**63), 2**63-1])
def test_ua_int64_exact_conversion(value):
    result = scalar_value(value, 'int')
    assert type(result) is int and result == value

@pytest.mark.parametrize('value', [1.5, float('nan'), float('inf'), -(2**63)-1, 2**63, float(2**63), True, '2'])
def test_ua_int64_rejects_invalid_scalars(value):
    with pytest.raises(ValueError):
        scalar_value(value, 'int')

@pytest.mark.parametrize('dtype,value,expected', [('bool',True,True), ('float',1,1.), ('float',1.25,1.25)])
def test_ua_other_scalar_types(dtype,value,expected):
    result = scalar_value(value,dtype)
    assert type(result) is type(expected) and result == expected

@pytest.mark.parametrize('dtype,value', [('bool',1),('float',True),('float',float('inf'))])
def test_ua_other_scalar_rejection(dtype,value):
    with pytest.raises(ValueError):scalar_value(value,dtype)


def change(path, function):
    data=yaml.safe_load(path.read_text()); function(data)
    path.write_text(yaml.safe_dump(data,sort_keys=False))

@pytest.mark.parametrize('noise,minimum,maximum,scale,valid', [
    (0.,0.,1.,.0001,True),
    (20.,0.,1.,.0001,True),
    (20.,None,None,.001,False),  # Some initial draws would be negative uint16 readings.
    (0.,0.,None,.0001,False),   # Unbounded initial 9.2 does not fit.
    (1.,0.,None,.00015,False),  # Nominal 9.2 fits; upper noise endpoint does not.
])
def test_instrument_initial_range_contract(tmp_path,noise,minimum,maximum,scale,valid):
    root=tmp_path/'simulations';shutil.copytree(ROOT,root)
    change(root/'devices/power-meter.yaml',lambda d:d['measurements']['power'].update(
        noise=noise,minimum=minimum,maximum=maximum))
    change(root/'mappings/power-meter-modbus.yaml',lambda d:d['mappings'][0].update(encoding='uint16',scale=scale))
    path=root/'installations/chiller-hybrid/simulation.yaml'
    if valid:
        prepare(path,root)
    else:
        with pytest.raises(ValueError,match='exceeds encoding'):prepare(path,root)


def test_aliases_do_not_clip_noise_or_cast_and_integer_rounding_is_shared():
    m=DeviceMeasurement(label='x',dtype='int',source='x',unit='',alias=False,interval=1.,noise=.5,maximum=1.6)
    assert initial_values(2,m)==(2,2)
    assert instrument_value(2,m,.5)==2  # Bounds are applied before round(), as in the original sampler.
    alias=m.model_copy(update={'alias':True})
    assert initial_values(2900.,alias)==(2900.,)
    assert type(instrument_value(2900.,alias,999)) is float


def test_static_validation_does_not_change_seeded_samples(tmp_path):
    root=tmp_path/'simulations';shutil.copytree(ROOT,root)
    path=root/'installations/chiller-hybrid/simulation.yaml'
    a=InstrumentEngine(prepare(path,root).config)
    global_state=random.getstate()
    for _ in range(3):prepare(path,root)
    assert random.getstate()==global_state
    b=InstrumentEngine(prepare(path,root).config)
    for _ in range(25):
        a.advance(.1);b.advance(.1)
        assert a.values==b.values and a.device_values==b.device_values
        assert a.rng.getstate()==b.rng.getstate()
        assert {k:r.getstate() for k,r in a.instrument_rng.items()}=={k:r.getstate() for k,r in b.instrument_rng.items()}


def test_alias_initial_overflow_remains_invalid(tmp_path):
    root=tmp_path/'simulations';shutil.copytree(ROOT,root)
    change(root/'mappings/chiller-modbus.yaml',lambda d:d['mappings'][0].update(encoding='uint16',scale=.0001))
    with pytest.raises(ValueError,match='exceeds encoding'):
        prepare(root/'installations/chiller-modbus/simulation.yaml',root)


def test_integer_instrument_clamps_before_rounding_in_validation(tmp_path):
    root=tmp_path/'simulations';shutil.copytree(ROOT,root)
    change(root/'models/chiller/model.yaml',lambda d:d['signals']['electrical_power'].update(dtype='int',initial=2))
    def device(data):
        data['inputs']['process']['dtype']='int'
        data['measurements']['power'].update(dtype='int',noise=0.,maximum=1.6)
    change(root/'devices/power-meter.yaml',device)
    change(root/'mappings/power-meter-modbus.yaml',lambda d:d['mappings'][0].update(encoding='uint16',scale=1.))
    config=prepare(root/'installations/chiller-hybrid/simulation.yaml',root).config
    engine=InstrumentEngine(config)
    assert engine.device_values['power_meter']['power']==2
    assert type(engine.device_values['power_meter']['power']) is int


def test_sample_only_listener_does_not_inherit_model_value_compatibility_map(tmp_path):
    root=tmp_path/'simulations';shutil.copytree(ROOT,root)
    path=root/'installations/chiller-hybrid/simulation.yaml'
    def keep_power(data):
        data['devices']={'power_meter':data['devices']['power_meter']}
        data['interfaces']={'power_tcp':data['interfaces']['power_tcp']}
    change(path,keep_power)
    change(root/'devices/power-meter.yaml',lambda d:d['measurements']['power'].update(noise=0.,maximum=1.))
    change(root/'mappings/power-meter-modbus.yaml',lambda d:d['mappings'][0].update(encoding='uint16',scale=.0001))
    config=prepare(path,root).config
    assert not config.modbus.mappings
    assert InstrumentEngine(config).device_values['power_meter']['power']==1.
