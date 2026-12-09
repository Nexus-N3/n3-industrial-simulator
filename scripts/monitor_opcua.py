"""External OPC UA subscription monitor with polling fallback and reconnection."""
import argparse
import asyncio
from datetime import datetime, timezone
import math
import sys
from asyncua import Client, ua
if __package__:
    from .read_opcua import arguments, configuration, read_measurements, format_reading
else:
    from read_opcua import arguments, configuration, read_measurements, format_reading

def timestamp():return datetime.now(timezone.utc).isoformat(timespec='milliseconds')

async def monitor(config, interval=1., polling=False):
    if not math.isfinite(interval) or interval<=0:raise ValueError('interval must be finite and positive')
    while True:
        try:
            async with Client(config.endpoint,timeout=3) as client:
                print(f'{timestamp()} Connected {config.endpoint}',file=sys.stderr,flush=True)
                changed=asyncio.Event()
                class Handler:
                    def datachange_notification(self,node,value,data):changed.set()
                subscription=None
                try:
                    if not polling:
                        ns=await client.get_namespace_index(config.namespace_uri)
                        subscription=await client.create_subscription(interval*1000,Handler())
                        await subscription.subscribe_data_change([client.get_node(ua.NodeId(identifier,ns)) for _,identifier in config.nodes])
                    while True:
                        readings=await read_measurements(client,config)
                        print(timestamp(),flush=True)
                        for reading in readings:print('  '+format_reading(reading),flush=True)
                        if polling:
                            await asyncio.sleep(interval)
                        else:
                            changed.clear()
                            # Periodic health acquisition also detects broken sessions with no data changes.
                            try:await asyncio.wait_for(changed.wait(),max(interval,1.))
                            except asyncio.TimeoutError:pass
                finally:
                    if subscription:
                        try:await subscription.delete()
                        except (OSError,ua.UaError,asyncio.TimeoutError):pass
        except (OSError,ua.UaError,asyncio.TimeoutError) as exc:
            print(f'{timestamp()} OPC UA error: {exc}; reconnecting in {interval:g}s',file=sys.stderr,flush=True)
            await asyncio.sleep(interval)

def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);arguments(parser)
    parser.add_argument('--interval',type=float,default=1.)
    parser.add_argument('--poll',action='store_true',help='poll instead of using data-change subscriptions')
    args=parser.parse_args(argv)
    if not math.isfinite(args.interval) or args.interval<=0:parser.error('--interval must be finite and positive')
    try:config=configuration(args)
    except ValueError as exc:parser.error(str(exc))
    try:asyncio.run(monitor(config,args.interval,args.poll))
    except KeyboardInterrupt:print(f'{timestamp()} Monitor stopped',file=sys.stderr)
    return 0

if __name__=='__main__':raise SystemExit(main())
