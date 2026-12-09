from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
import pytest
from read_modbus import load_configuration, connection_settings, make_client
from read_opcua import load_configuration as load_ua
import monitor_opcua

ROOT=Path(__file__).resolve().parents[2]/'simulations/installations'

def test_explicit_modbus_selection_and_serial_parameters():
    with pytest.raises(ValueError,match='Interface selection'):
        load_configuration(ROOT/'chiller-hybrid/simulation.yaml')
    with pytest.raises(ValueError,match='Device selection'):
        load_configuration(ROOT/'chiller-hybrid/simulation.yaml',interface='plc_tcp')
    cfg=load_configuration(ROOT/'chiller-hybrid/simulation.yaml',interface='instruments_rtu',device='pressure_probe')
    assert cfg.modbus.transport=='rtu' and cfg.modbus.unit_id==12
    assert cfg.measurements['pressure'].unit=='bar' and len(cfg.modbus.mappings)==1
    args=SimpleNamespace(host=None,port=None,unit=13,serial='/dev/pts/99')
    settings=connection_settings(cfg,args)
    factory=Mock();make_client(settings,serial_class=factory)
    factory.assert_called_once_with('/dev/pts/99',baudrate=9600,bytesize=8,parity='N',stopbits=1,timeout=3,retries=0)
    args.port=5020
    with pytest.raises(ValueError,match='TCP'):connection_settings(cfg,args)


def test_single_composed_modbus_and_opcua_selection():
    cfg=load_configuration(ROOT/'chiller-modbus/simulation.yaml')
    assert len(cfg.modbus.mappings)==12 and cfg.modbus.unit_id==1
    ua=load_ua(ROOT/'chiller-opcua/simulation.yaml')
    assert ua.endpoint=='opc.tcp://127.0.0.1:4840/n3/'
    assert ua.namespace_uri=='urn:nexus-n3:chiller' and len(ua.nodes)==12
    with pytest.raises(ValueError,match='No opcua interface'):
        load_ua(ROOT/'chiller-opcua/simulation.yaml',interface='other')

@pytest.mark.parametrize('interval',['0','-1','nan','inf'])
def test_opcua_monitor_invalid_interval(interval):
    with pytest.raises(SystemExit) as exc:monitor_opcua.main(['--interval',interval])
    assert exc.value.code==2
