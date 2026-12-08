"""Reusable, deterministic when seeded, equipment-independent behaviours."""
import math
from industrial_simulator.configuration import Ref

def evaluate(b, previous, context, elapsed, dt, rng):
    resolve = lambda value: context[value.ref] if isinstance(value, Ref) else value
    matches = lambda when: all(context[key] == value for key, value in when.items())
    target = resolve(b.value)
    for rule in b.rules:
        if matches(rule.when):
            target = resolve(rule.value)
            break
    if b.kind in ("constant", "state"):
        value = target
    elif b.kind == "random":
        value = target + rng.uniform(-b.amplitude, b.amplitude)
    elif b.kind == "periodic":
        value = target + b.amplitude * math.sin(2 * math.pi * elapsed / b.period)
    elif b.kind == "transition":
        value = target + (previous-target) * math.exp(-dt/b.tau)
    elif b.kind == "counter":
        value = previous + b.rate*dt if matches(b.when) else previous
    else:
        raise ValueError(f"Unknown behaviour {b.kind}")
    return value + rng.uniform(-b.noise, b.noise) if b.noise else value
