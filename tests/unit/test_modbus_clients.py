from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from pymodbus.exceptions import ConnectionException
import yaml

import read_modbus as reader
import monitor_modbus as monitor

ROOT = Path(__file__).resolve().parents[2]


def mapping(encoding='float32', **kwargs):
    return reader.Mapping(measurement='sample', table='discrete' if encoding == 'bool' else 'input',
                          address=0, encoding=encoding, **kwargs)


def reply(values, bits=False):
    return SimpleNamespace(isError=lambda: False, **{'bits' if bits else 'registers': values})


@pytest.mark.parametrize('encoding,raw,scale,order,expected', [
    ('float32', [0x4148, 0], 1, 'big', 12.5),
    ('float32', [0, 0x4148], .1, 'little', 1.25),
    ('float32', [0xC2F6, 0x4000], 1, 'big', -123.125),
    ('uint16', [1234], .1, 'big', 123.4),
    ('int16', [0xFFF4], .5, 'little', -6),
    ('uint32', [0x1234, 0x5678], 1, 'big', 305419896),
    ('uint32', [0x5678, 0x1234], 1, 'little', 305419896),
    ('bool', [True], 1, 'big', True),
    ('bool', [False], 1, 'little', False),
])
def test_independent_decode(encoding, raw, scale, order, expected):
    before = raw.copy()
    result = reader.decode_measurement(raw, mapping(encoding, scale=scale, word_order=order))
    assert result == pytest.approx(expected)
    if encoding == 'bool':
        assert type(result) is bool
    assert raw == before


def test_short_decode():
    with pytest.raises(ValueError, match='expected 2'):
        reader.decode_measurement([0], mapping())


def test_load_only_client_configuration(tmp_path):
    data = yaml.safe_load((ROOT/'simulations/chiller/simulation.yaml').read_text())
    # External acquisition must not need behaviour definitions or sibling SVG files.
    data['visualisation']['svg'] = 'nonexistent.svg'
    data['measurements']['supply_temperature'].pop('behaviour')
    path = tmp_path/'simulation.yaml'
    path.write_text(yaml.safe_dump(data))
    config = reader.load_configuration(path)
    assert config.measurements['supply_temperature'].unit == '°C'
    assert len(config.modbus.mappings) == 12
    assert config.modbus.host == '127.0.0.1'


@pytest.mark.parametrize('change', [
    lambda c: c['modbus']['mappings'][0].update(measurement='missing'),
    lambda c: c['modbus']['mappings'][0].update(encoding='int64'),
    lambda c: c['modbus']['mappings'][0].update(address=65535),
    lambda c: c['modbus']['mappings'][0].update(scale=0),
    lambda c: c['modbus']['mappings'][0].update(word_order='mixed'),
    lambda c: c['modbus']['mappings'][0].update(table='discrete'),
    lambda c: c['modbus']['mappings'][1].update(address=0),
])
def test_invalid_client_config(tmp_path, change):
    data = yaml.safe_load(reader.DEFAULT_SIMULATION.read_text())
    change(data)
    path = tmp_path/'invalid.yaml'
    path.write_text(yaml.safe_dump(data))
    with pytest.raises(ValueError, match='Configuration'):
        reader.load_configuration(path)


def test_grouping_limits_and_gaps():
    mappings = [reader.Mapping(measurement='x', table='input', address=a, encoding='float32')
                for a in range(0, 128, 2)]
    mappings += [reader.Mapping(measurement='x', table='input', address=140, encoding='uint16'),
                 reader.Mapping(measurement='x', table='holding', address=0, encoding='uint16')]
    groups = reader.group_reads(reversed(mappings))
    assert [(g[0].table, g[0].address, sum(m.width for m in g)) for g in groups] == [
        ('holding', 0, 1), ('input', 0, 124), ('input', 124, 4), ('input', 140, 1)]
    bits = [reader.Mapping(measurement='x', table='discrete', address=a, encoding='bool')
            for a in range(2001)]
    assert [len(g) for g in reader.group_reads(bits)] == [2000, 1]


def chiller_client():
    client = Mock()
    # All words are independently specified known initial chiller readings.
    client.read_input_registers.return_value = reply([
        0x4140, 0, 0x4170, 0, 0x4190, 0, 0x4006, 0x6666,
        0x404C, 0xCCCD, 0x4113, 0x3333, 2900, 0, 0, 0])
    client.read_holding_registers.return_value = reply([0x40E0, 0])
    client.read_discrete_inputs.return_value = reply([True, True] + [False]*6, bits=True)
    return client


def test_acquire_all_chiller_measurements():
    config = reader.load_configuration()
    client = chiller_client()
    result = reader.read_measurements(client, config, unit=7)
    assert [r.measurement for r in result] == [m.measurement for m in config.modbus.mappings]
    values = {r.measurement: r for r in result}
    assert len(values) == 12
    assert values['supply_temperature'].value == 12
    assert values['flow_rate'].unit == 'm³/h'
    assert values['temperature_setpoint'].raw == (0x40E0, 0)
    assert values['compressor_speed'].value == 2900
    assert type(values['compressor_speed'].value) is int
    assert values['pump_running'].value is True
    assert values['inlet_pressure'].value == pytest.approx(2.1)
    client.read_input_registers.assert_called_once_with(0, count=16, device_id=7)
    client.read_holding_registers.assert_called_once_with(0, count=2, device_id=7)
    client.read_discrete_inputs.assert_called_once_with(0, count=2, device_id=7)
    client.connect.assert_not_called()
    client.close.assert_not_called()


@pytest.mark.parametrize('failure', ['exception_response', 'short', 'connection'])
def test_acquisition_failure(failure):
    client = chiller_client()
    if failure == 'exception_response':
        client.read_input_registers.return_value = SimpleNamespace(isError=lambda: True)
    elif failure == 'short':
        client.read_input_registers.return_value = reply([0])
    else:
        client.read_input_registers.side_effect = ConnectionException('lost connection')
    with pytest.raises(reader.AcquisitionError, match='input address=0 count=16 unit=1'):
        reader.read_measurements(client, reader.load_configuration())


def test_single_read_cli(monkeypatch, capsys):
    client = chiller_client()
    client.__enter__ = Mock(return_value=client)
    client.__exit__ = Mock(return_value=False)
    factory = Mock(return_value=client)
    monkeypatch.setattr(reader, 'ModbusTcpClient', factory)
    assert reader.main(['--host', 'localhost', '--port', '15020', '--unit', '7']) == 0
    factory.assert_called_once_with('localhost', port=15020, timeout=3, retries=0)
    client.read_input_registers.assert_called_once()
    assert 'raw=' in capsys.readouterr().out


def monitor_client():
    client = Mock(connected=False)
    def connect():
        client.connected = True
        return True
    client.connect.side_effect = connect
    client.close.side_effect = lambda: setattr(client, 'connected', False)
    return client


def prepare_monitor(monkeypatch, responses, polls=2):
    read = Mock(side_effect=responses)
    monkeypatch.setattr(monitor, 'read_measurements', read)
    monkeypatch.setattr(monitor.time, 'monotonic', lambda: 10)
    sleep = Mock(side_effect=[None]*(polls-1) + [KeyboardInterrupt])
    monkeypatch.setattr(monitor.time, 'sleep', sleep)
    monkeypatch.setattr(monitor, 'timestamp', lambda: '2026-12-08T10:00:00.000+00:00')
    return read, sleep


def sample_readings():
    return [reader.MeasurementReading('sample', 'Temperature', 'float', '°C', 12.5,
                                      (0, 0x4148), 'input', 2, 'float32')]


@pytest.mark.parametrize('raw', [False, True])
def test_monitor_persistent_connection_and_output(monkeypatch, capsys, raw):
    readings = sample_readings()
    acquire, sleep = prepare_monitor(monkeypatch, [readings, readings])
    client = monitor_client()
    config = reader.load_configuration()
    monitor.monitor(client, config, interval=.2, raw=raw, unit=7)
    assert acquire.call_count == 2
    acquire.assert_called_with(client, config, 7)
    client.connect.assert_called_once()
    client.close.assert_called_once()
    assert sleep.call_args_list[0].args == (.2,)
    out = capsys.readouterr()
    assert out.out.count('2026-12-08T10:00:00.000+00:00') == 2
    assert '12.5 °C' in out.out
    assert ('raw=' in out.out) == raw
    assert 'Monitor stopped' in out.err


@pytest.mark.parametrize('failure', [reader.AcquisitionError('read failed'),
                                    ConnectionException('lost'), OSError('socket failed')])
def test_monitor_reconnects(monkeypatch, capsys, failure):
    acquire, sleep = prepare_monitor(monkeypatch, [failure, sample_readings()])
    client = monitor_client()
    monitor.monitor(client, reader.load_configuration(), interval=.5)
    assert acquire.call_count == 2
    assert client.connect.call_count == 2
    assert client.close.call_count == 2
    assert all(call.args == (.5,) for call in sleep.call_args_list)
    output = capsys.readouterr()
    assert 'Acquisition error:' in output.err and 'reconnecting' in output.err
    assert '12.5 °C' in output.out


def test_monitor_retries_initial_connection(monkeypatch, capsys):
    acquire, sleep = prepare_monitor(monkeypatch, [sample_readings()])
    client = monitor_client()
    connect = client.connect.side_effect
    attempts = iter([False, True])
    client.connect.side_effect = lambda: connect() if next(attempts) else False
    monitor.monitor(client, reader.load_configuration())
    assert client.connect.call_count == 2
    acquire.assert_called_once()
    assert 'connection failed' in capsys.readouterr().err


def test_monitor_interrupt_during_read_closes_client(monkeypatch):
    prepare_monitor(monkeypatch, [KeyboardInterrupt])
    client = monitor_client()
    monitor.monitor(client, reader.load_configuration())
    client.close.assert_called_once()


@pytest.mark.parametrize('value', ['0', '-1', 'nan', 'inf'])
def test_monitor_invalid_interval(value):
    with pytest.raises(SystemExit) as exc:
        monitor.main(['--interval', value])
    assert exc.value.code == 2


def test_monitor_cli_overrides(monkeypatch):
    factory = Mock()
    run = Mock()
    monkeypatch.setattr(monitor, 'ModbusTcpClient', factory)
    monkeypatch.setattr(monitor, 'monitor', run)
    assert monitor.main(['--simulation', str(reader.DEFAULT_SIMULATION), '--host', 'localhost',
                         '--port', '15020', '--unit', '7', '--interval', '.2', '--raw']) == 0
    factory.assert_called_once_with('localhost', port=15020, timeout=3, retries=0)
    assert run.call_args.kwargs == {'unit': 7, 'interval': .2, 'raw': True}


def test_generic_config_word_order_and_scaling():
    config = reader.load_configuration(ROOT/'simulations/test-bench/simulation.yaml')
    client = Mock()
    client.read_input_registers.return_value = reply([0x40A0, 0, 0, 0x40A0, 1000, 0, 5])
    readings = reader.read_measurements(client, config)
    assert [r.value for r in readings] == [5, 5, 1, 5]
    assert readings[1].raw == (0, 0x40A0)
    assert readings[2].unit == 'V'
    client.read_input_registers.assert_called_once_with(0, count=7, device_id=1)


def test_monitor_slow_acquisitions_do_not_busy_loop(monkeypatch):
    acquire, sleep = prepare_monitor(monkeypatch, [sample_readings()], polls=1)
    times = iter([0, 2])
    monkeypatch.setattr(monitor.time, 'monotonic', lambda: next(times))
    monitor.monitor(monitor_client(), reader.load_configuration(), interval=.5)
    sleep.assert_called_once_with(.5)
