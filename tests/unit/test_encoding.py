import pytest
from pymodbus.constants import ExcCodes
from industrial_simulator.configuration import Mapping
from industrial_simulator.protocols.modbus import encode,ReadOnlyContext

@pytest.mark.parametrize('encoding,value,scale,order,expected',[
 ('float32',12.5,1,'big',[0x4148,0]),('float32',12.5,1,'little',[0,0x4148]),
 ('uint16',123.4,.1,'big',[1234]),('int16',-12,1,'big',[0xfff4]),
 ('uint32',0x12345678,1,'big',[0x1234,0x5678]),('uint32',0x12345678,1,'little',[0x5678,0x1234]),
 ('bool',True,1,'big',[True]),('bool',False,1,'big',[False]),
])
def test_encoding(encoding,value,scale,order,expected):
    m=Mapping(measurement='x',table='discrete' if encoding=='bool' else 'input',address=0,encoding=encoding,scale=scale,word_order=order)
    assert encode(value,m)==expected

def test_context(engine):
    ctx=ReadOnlyContext(engine)
    assert ctx.getValues(4,0,2)==[0x4140,0] # initial 12.0, independent IEEE754 fixture
    assert ctx.getValues(3,0,2)==[0x40e0,0] # 7.0
    assert ctx.getValues(2,0,2)==[True,True]
    assert ctx.getValues(4,16,1)==ExcCodes.ILLEGAL_ADDRESS
    assert ctx.setValues(6,0,[1])==ExcCodes.ILLEGAL_FUNCTION
