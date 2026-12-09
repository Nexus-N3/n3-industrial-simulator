"""Backend instrument sampling layered over the unchanged equipment engine."""
from datetime import datetime, timezone
import hashlib
import json
import random

from industrial_simulator.engine import Engine
from industrial_simulator.configuration import check_value
from industrial_simulator.measurement_values import instrument_value

class InstrumentEngine(Engine):
    def reset(self):
        super().reset()
        self.epoch = datetime.now(timezone.utc)
        self.model_times = {k: 0. for k in self.values}
        self.model_revisions = {k: 0 for k in self.values}
        self.device_values, self.device_times, self.device_revisions = {}, {}, {}
        self.instrument_rng, self.deadlines = {}, {}
        for identity, device in getattr(self.config, 'devices', {}).items():
            self.device_values[identity], self.device_times[identity], self.device_revisions[identity] = {}, {}, {}
            for name, measurement in device.measurements.items():
                key = (identity, name)
                seed = device.seed if device.seed is not None else self.config.seed
                digest = hashlib.sha256(json.dumps([seed, identity, name], ensure_ascii=False).encode()).digest()
                self.instrument_rng[key] = random.Random(int.from_bytes(digest, 'big'))
                self.deadlines[key] = measurement.interval
                self._sample(identity, name, measurement)
                self.device_revisions[identity][name] = 0

    def _sample(self, identity, name, measurement):
        noise = (self.instrument_rng[(identity, name)].uniform(-measurement.noise, measurement.noise)
                 if not measurement.alias and measurement.noise else 0.)
        value = instrument_value(self.values[measurement.source], measurement, noise)
        check_value(value, measurement.dtype)
        self.device_values[identity][name] = value
        self.device_times[identity][name] = self.model_times[measurement.source] if measurement.alias else self.elapsed
        self.device_revisions[identity][name] = (self.model_revisions[measurement.source] if measurement.alias
                                              else self.device_revisions[identity].get(name, -1) + 1)

    def _publish(self, old_values, old_last):
        for name, definition in self.config.measurements.items():
            sampled = (self.last[name] != old_last[name] if definition.interval is not None
                       else self.values[name] != old_values[name])
            if sampled:
                self.model_times[name] = self.elapsed
                self.model_revisions[name] += 1
        for identity, device in getattr(self.config, 'devices', {}).items():
            for name, measurement in device.measurements.items():
                if measurement.alias:
                    self._sample(identity, name, measurement)
                elif self.elapsed + 1e-9 >= self.deadlines[(identity, name)]:
                    self._sample(identity, name, measurement)
                    while self.deadlines[(identity, name)] <= self.elapsed + 1e-9:
                        self.deadlines[(identity, name)] += measurement.interval

    def advance(self, dt):
        values, last = self.values, self.last.copy()
        running = self.running
        super().advance(dt)
        if running:
            self._publish(values, last)

    def set_controls(self, changes):
        values, last = self.values, self.last.copy()
        super().set_controls(changes)
        self._publish(values, last)

    def snapshot(self):
        result = super().snapshot()
        result['model_samples'] = {name: {'sampled_at': self.model_times[name], 'revision': self.model_revisions[name]}
                                   for name in self.values}
        result['devices'] = {identity: {'name': device.name, 'measurements': {
            name: {'value': self.device_values[identity][name], 'unit': measurement.unit, 'dtype': measurement.dtype,
                   'sampled_at': self.device_times[identity][name], 'revision': self.device_revisions[identity][name],
                   'age': self.elapsed-self.device_times[identity][name]}
            for name, measurement in device.measurements.items()}}
            for identity, device in getattr(self.config, 'devices', {}).items()}
        return result
