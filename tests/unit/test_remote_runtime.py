"""Worker diagnostics at an interrupted multi-device polling boundary."""
from pathlib import Path
import threading
from unittest.mock import Mock

from industrial_simulator.acquisition import remote
from industrial_simulator.acquisition.modbus import MeasurementReading
from industrial_simulator.configuration.catalogue import prepare


def test_transport_failure_skips_only_remaining_unattempted_devices(monkeypatch):
    root = Path(__file__).resolve().parents[2]/'simulations'
    runtime = remote.RemoteRuntime(prepare(root/'installations/chiller-network/simulation.yaml', root),
                                   remote.RemoteSettings(host='127.0.0.1'))
    client = Mock(connected=True)
    monkeypatch.setattr(remote, 'make_client', lambda settings: client)
    attempts = []

    class OneCycle(threading.Event):
        def wait(self, timeout=None):
            self.set()
            return True

    runtime._stop = OneCycle()

    def acquire(client, config, **kwargs):
        attempts.append(config.modbus.unit_id)
        if config.modbus.unit_id == 14:
            raise remote.TransportAcquisitionError('Connection lost after supply success')
        return [MeasurementReading('temperature','Supply','float','°C',8.,(0x4100,0),
                                   'input',0,'float32',remote.utc_now())]

    monkeypatch.setattr(remote, 'read_measurements', acquire)
    runtime._poll()
    devices = runtime.snapshot()['devices']
    assert attempts == [11,14]
    assert devices['supply_probe']['successes'] == 1
    assert devices['supply_probe']['skipped'] is False
    assert devices['supply_probe']['failures'] == 0
    assert devices['return_probe']['failures'] == 1
    assert devices['return_probe']['skipped'] is False
    for identity in ('power_meter','pressure_probe','flow_probe'):
        assert devices[identity]['skipped'] is True
        assert devices[identity]['successes'] == devices[identity]['failures'] == 0
        assert devices[identity]['last_attempt'] is None
    client.close.assert_called()
