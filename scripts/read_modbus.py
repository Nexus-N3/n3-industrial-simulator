"""Independent client: no simulator imports or shared encoding helpers."""
import argparse
import struct
from pymodbus.client import ModbusTcpClient

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--host',default='127.0.0.1')
    parser.add_argument('--port',type=int,default=5020)
    parser.add_argument('--unit',type=int,default=1)
    args=parser.parse_args()
    with ModbusTcpClient(args.host,port=args.port,timeout=3) as client:
        supply=client.read_input_registers(0,count=2,device_id=args.unit)
        setpoint=client.read_holding_registers(0,count=2,device_id=args.unit)
        states=client.read_discrete_inputs(0,count=2,device_id=args.unit)
        for reply in (supply,setpoint,states):
            if reply.isError(): raise RuntimeError(str(reply))
        decode=lambda registers:struct.unpack('>f',struct.pack('>HH',*registers))[0]
        print(f'Supply: {decode(supply.registers):.3f} °C; raw={supply.registers}')
        print(f'Setpoint: {decode(setpoint.registers):.3f} °C; raw={setpoint.registers}')
        print(f'Compressor: {states.bits[0]}; pump: {states.bits[1]}')

if __name__=='__main__':main()
