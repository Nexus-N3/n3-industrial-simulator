"""Single asyncio-loop owner; snapshots are replaced atomically without awaits."""
import asyncio
import random
from industrial_simulator.behaviours import evaluate
from industrial_simulator.configuration import check_value

class Engine:
    def __init__(self, config):
        self.config = config
        self.reset()

    def reset(self):
        self.rng = random.Random(self.config.seed)
        self.elapsed = 0.0
        self.running = True
        self.controls = {k: v.initial for k, v in self.config.controls.items()}
        self.values = {k: v.initial for k, v in self.config.measurements.items()}
        self.last = {k: 0.0 for k in self.values}
        self.next = {k: m.interval for k, m in self.config.measurements.items()}
        self.revision = 0
        self._update(on_change_only=True)

    def set_controls(self, changes):
        for key, value in changes.items():
            if key not in self.config.controls: raise ValueError(f"unknown control {key}")
            c = self.config.controls[key]
            check_value(value, c.dtype, c.minimum, c.maximum)
        self.controls = {**self.controls, **changes}
        self._update(on_change_only=True)

    def _update(self, on_change_only=False):
        values = self.values.copy()
        for key, m in self.config.measurements.items():
            if m.interval is not None and (on_change_only or self.elapsed+1e-9 < self.next[key]):
                continue
            dt = self.elapsed-self.last[key]
            v = evaluate(m.behaviour, values[key], {**self.controls, **values}, self.elapsed, dt, self.rng)
            if m.minimum is not None: v = max(m.minimum, v)
            if m.maximum is not None: v = min(m.maximum, v)
            values[key] = bool(v) if m.dtype == "bool" else int(round(v)) if m.dtype == "int" else float(v)
            check_value(values[key], m.dtype)
            self.last[key] = self.elapsed
            if m.interval is not None:
                while self.next[key] <= self.elapsed+1e-9: self.next[key] += m.interval
        self.values = values
        self.revision += 1

    def advance(self, dt):
        if dt < 0: raise ValueError("time cannot go backwards")
        if self.running:
            self.elapsed += dt
            self._update()

    def snapshot(self):
        return {"elapsed": self.elapsed, "running": self.running, "revision": self.revision,
                "values": self.values.copy(), "controls": self.controls.copy()}

    async def run(self):
        loop = asyncio.get_running_loop()
        previous = loop.time()
        while True:
            await asyncio.sleep(self.config.interval)
            now = loop.time()
            self.advance(now-previous)
            previous = now
