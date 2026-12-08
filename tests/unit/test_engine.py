import math
import random
import pytest
from industrial_simulator.behaviours import evaluate
from industrial_simulator.configuration import Behaviour
from industrial_simulator.engine import Engine

@pytest.mark.parametrize('definition,expected', [
 ({'kind':'constant','value':12},12),
 ({'kind':'periodic','value':10,'amplitude':2,'period':4},12),
 ({'kind':'transition','value':20,'tau':1},20-10/math.e),
 ({'kind':'state','value':0,'rules':[{'when':{'on':True},'value':5}]},5),
 ({'kind':'counter','rate':2,'when':{'on':True}},12),
])
def test_behaviours(definition,expected):
    assert evaluate(Behaviour(**definition),10,{'on':True},1,1,random.Random(1))==pytest.approx(expected)

def test_random():
    b=Behaviour(kind='random',value=10,amplitude=1,noise=0.1)
    a=[evaluate(b,0,{},1,1,random.Random(i)) for i in range(10)]
    assert all(8.9<=v<=11.1 for v in a)
    assert len(set(a))>1

def test_frequencies(engine):
    before=engine.values.copy();engine.advance(.2)
    assert engine.values['flow_rate'] != before['flow_rate']
    assert engine.values['supply_temperature']==before['supply_temperature']
    engine.advance(.8)
    assert engine.values['supply_temperature']<before['supply_temperature']
    assert engine.values['operating_hours']==pytest.approx(1/3600)

def test_seed_and_reset(config):
    a,b=Engine(config),Engine(config)
    for _ in range(100):a.advance(.1);b.advance(.1)
    assert a.snapshot()==b.snapshot()
    final=a.values.copy();a.reset()
    for _ in range(100):a.advance(.1)
    assert a.values==final
    config.seed=43;c=Engine(config)
    for _ in range(100):c.advance(.1)
    assert c.values!=final

def test_controls_pause_reset(engine):
    engine.set_controls({'enabled':False})
    assert not engine.values['pump_running'] and not engine.values['compressor_running']
    initial=engine.values.copy()
    for _ in range(200):engine.advance(.1)
    assert engine.values['supply_temperature']>initial['supply_temperature']
    assert abs(engine.values['flow_rate'])<.1
    assert engine.values['electrical_power']<.1
    assert engine.values['outlet_pressure']<initial['outlet_pressure']
    engine.running=False;paused=engine.snapshot();engine.advance(10)
    assert engine.snapshot()==paused
    engine.set_controls({'setpoint':9});assert engine.values['temperature_setpoint']==9
    engine.reset();assert engine.running and engine.elapsed==0 and engine.controls['setpoint']==7
    engine.set_controls({'fault':12});assert engine.values['fault_code']==12
    assert not engine.values['compressor_running']
    engine.set_controls({'fault':0,'pump_enabled':False});assert not engine.values['compressor_running']
    engine.set_controls({'pump_enabled':True,'compressor_enabled':False});assert engine.values['pump_running'] and not engine.values['compressor_running']

def test_atomic_validation(engine):
    before=engine.snapshot()
    for changes in [{'setpoint':100},{'setpoint':float('nan')},{'enabled':'false'},{'fault':1.5},{'enabled':False,'unknown':1}]:
        with pytest.raises(ValueError):engine.set_controls(changes)
        assert engine.snapshot()==before
