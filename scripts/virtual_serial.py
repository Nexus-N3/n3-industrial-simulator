"""Linux paired raw PTYs. Relays bytes only; implements no serial/Modbus protocol."""
import argparse
import os
from pathlib import Path
import pty
import selectors
import tty

class VirtualSerialPair:
    def __init__(self):
        self.left_master, self.left_slave = pty.openpty()
        self.right_master, self.right_slave = pty.openpty()
        tty.setraw(self.left_slave)
        tty.setraw(self.right_slave)
        self.server = os.ttyname(self.left_slave)
        self.client = os.ttyname(self.right_slave)
        self.selector = selectors.DefaultSelector()
        self.selector.register(self.left_master, selectors.EVENT_READ, self.right_master)
        self.selector.register(self.right_master, selectors.EVENT_READ, self.left_master)
        self.closed = False

    def relay_once(self, timeout=.05):
        for key, _ in self.selector.select(timeout):
            data = os.read(key.fd, 65536)
            offset = 0
            while offset < len(data):
                offset += os.write(key.data, data[offset:])

    def close(self):
        if self.closed:
            return
        self.closed = True
        self.selector.close()
        for fd in (self.left_master, self.right_master, self.left_slave, self.right_slave):
            os.close(fd)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--server', type=Path, default=Path('/tmp/n3-rtu-server'))
    parser.add_argument('--client', type=Path, default=Path('/tmp/n3-rtu-client'))
    args = parser.parse_args()
    links = []
    try:
        with VirtualSerialPair() as pair:
            for path, target in [(args.server, pair.server), (args.client, pair.client)]:
                path.symlink_to(target)  # Refuse to overwrite any existing path.
                links.append(path)
            print(f'Server: {args.server} -> {pair.server}\nClient: {args.client} -> {pair.client}', flush=True)
            while True:
                pair.relay_once()
    except KeyboardInterrupt:
        pass
    finally:
        for path in links:
            path.unlink(missing_ok=True)

if __name__ == '__main__':
    main()
