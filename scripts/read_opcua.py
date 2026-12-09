"""Independent OPC UA reads from configured nodes; no runtime or web API access."""
import argparse
import asyncio
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from asyncua import Client, ua

from industrial_simulator.configuration.clients import select_attachment

DEFAULT_SIMULATION = Path(__file__).resolve().parents[1]/'simulations/installations/chiller-opcua/simulation.yaml'

@dataclass(frozen=True)
class OpcuaConfiguration:
    endpoint: str
    namespace_uri: str
    device: str
    nodes: tuple  # (measurement name, string NodeId)

def load_configuration(path=DEFAULT_SIMULATION, interface=None, device=None, root=None, endpoint=None):
    _, _, selected, attachment = select_attachment(path, 'opcua', interface, device, root)
    host = '127.0.0.1' if selected.host in ('0.0.0.0', '::') else selected.host
    return OpcuaConfiguration(endpoint or f'opc.tcp://{host}:{selected.port}{selected.endpoint_path}',
        selected.namespace_uri, attachment.device, tuple((node.measurement, node.node_id) for node in attachment.nodes))

async def read_measurements(client, config):
    namespace = await client.get_namespace_index(config.namespace_uri)
    readings = []
    for measurement, identifier in config.nodes:
        node = client.get_node(ua.NodeId(identifier, namespace))
        value = await node.read_data_value(raise_on_bad_status=False)
        units = await client.get_node(ua.NodeId(identifier+'.units', namespace)).read_value()
        readings.append({'device': config.device, 'measurement': measurement, 'value': value.Value.Value if value.Value else None,
            'unit': units.DisplayName.Text, 'node_id': identifier, 'namespace_uri': config.namespace_uri,
            'source_timestamp': value.SourceTimestamp.isoformat() if value.SourceTimestamp else None,
            'server_timestamp': value.ServerTimestamp.isoformat() if value.ServerTimestamp else None,
            'status': value.StatusCode.name, 'variant_type': value.Value.VariantType.name if value.Value else 'Null'})
    acquired = datetime.now(timezone.utc).isoformat(timespec='milliseconds')
    return [{**reading, 'acquired_at': acquired} for reading in readings]

def format_reading(reading):
    return (f'{reading["device"]}.{reading["measurement"]}: {reading["value"]} {reading["unit"]} '
            f'[{reading["status"]}, {reading["variant_type"]}, source={reading["source_timestamp"]}, '
            f'server={reading["server_timestamp"]}, node={reading["node_id"]}]')

def arguments(parser):
    parser.add_argument('--simulation',type=Path,default=DEFAULT_SIMULATION)
    parser.add_argument('--interface')
    parser.add_argument('--device')
    parser.add_argument('--simulation-root',type=Path)
    parser.add_argument('--endpoint',help='override opc.tcp endpoint URL')

def configuration(args):
    return load_configuration(args.simulation,args.interface,args.device,args.simulation_root,args.endpoint)

async def acquire(config):
    async with Client(config.endpoint,timeout=3) as client:
        readings = await read_measurements(client,config)
        print(readings[0]['acquired_at'])
        for reading in readings:
            print(format_reading(reading))

def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);arguments(parser)
    args=parser.parse_args(argv)
    try:config=configuration(args)
    except ValueError as exc:parser.error(str(exc))
    try:asyncio.run(acquire(config))
    except KeyboardInterrupt:return 0
    except (OSError,ua.UaError,asyncio.TimeoutError) as exc:
        print(f'OPC UA acquisition error: {exc}');return 1
    return 0

if __name__=='__main__':raise SystemExit(main())
