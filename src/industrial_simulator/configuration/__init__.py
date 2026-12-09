"""Strict declarative simulation definitions; no executable expressions."""
from pathlib import Path
from typing import Literal
import math
import struct
import xml.etree.ElementTree as ET
import yaml
from industrial_simulator.configuration.yaml_io import read_yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

Scalar = bool | int | float

class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, strict=True)

class Ref(Model):
    ref: str

Value = Scalar | Ref

class Rule(Model):
    when: dict[str, Scalar]
    value: Value

class Behaviour(Model):
    kind: Literal["constant", "random", "periodic", "transition", "state", "counter"]
    value: Value = 0.0
    rules: list[Rule] = Field(default_factory=list)
    noise: float = Field(default=0, ge=0)
    amplitude: float = Field(default=1, ge=0)
    period: float = Field(default=60, gt=0)
    tau: float = Field(default=10, gt=0)
    rate: float = 1.0
    when: dict[str, Scalar] = Field(default_factory=dict)

class Control(Model):
    label: str
    dtype: Literal["bool", "int", "float"]
    initial: Scalar
    minimum: float | None = None
    maximum: float | None = None

    @model_validator(mode="after")
    def valid(self):
        if self.minimum is not None and self.maximum is not None and self.minimum > self.maximum:
            raise ValueError("minimum exceeds maximum")
        check_value(self.initial, self.dtype, self.minimum, self.maximum)
        return self

class Measurement(Model):
    label: str
    dtype: Literal["bool", "int", "float"]
    unit: str = ""
    initial: Scalar
    interval: float | None = Field(default=1, gt=0)
    behaviour: Behaviour
    minimum: float | None = None
    maximum: float | None = None

    @model_validator(mode="after")
    def valid(self):
        check_value(self.initial, self.dtype, self.minimum, self.maximum)
        if self.minimum is not None and self.maximum is not None and self.minimum > self.maximum:
            raise ValueError("minimum exceeds maximum")
        if self.dtype == "bool" and self.behaviour.kind not in ("state", "constant"):
            raise ValueError("boolean measurements require state/constant behaviour")
        if self.interval is None and (self.behaviour.kind not in ("constant", "state") or self.behaviour.noise):
            raise ValueError("on-change measurements require deterministic constant/state behaviour")
        if self.dtype == "bool" and self.behaviour.noise:
            raise ValueError("boolean measurements cannot have noise")
        return self

class Mapping(Model):
    measurement: str
    table: Literal["input", "holding", "discrete"]
    address: int = Field(ge=0, le=65535)
    encoding: Literal["bool", "uint16", "int16", "uint32", "float32"]
    scale: float = Field(default=1, gt=0)
    word_order: Literal["big", "little"] = "big"

    @property
    def width(self):
        return 2 if self.encoding in ("uint32", "float32") else 1

class Modbus(Model):
    host: str = "127.0.0.1"
    port: int = Field(default=5020, ge=1, le=65535)
    unit_id: int = Field(default=1, ge=1, le=247)
    enabled: bool = True
    mappings: list[Mapping]

class Binding(Model):
    element: str
    variable: str
    mode: Literal["text", "active", "fault"] = "text"
    precision: int = Field(default=1, ge=0, le=6)
    suffix: str = ""

class Visualisation(Model):
    svg: str | None = None
    bindings: list[Binding] = Field(default_factory=list)
    charts: list[str] = Field(default_factory=list)

class Simulation(Model):
    id: str
    name: str
    description: str
    interval: float = Field(default=0.1, ge=0.01, le=10)
    seed: int = 42
    controls: dict[str, Control]
    measurements: dict[str, Measurement]
    modbus: Modbus
    visualisation: Visualisation = Field(default_factory=Visualisation)

    @model_validator(mode="after")
    def valid(self):
        if not self.measurements:
            raise ValueError("at least one measurement is required")
        if set(self.controls) & set(self.measurements):
            raise ValueError("control and measurement names must be distinct")
        known = set(self.controls)
        for name, m in self.measurements.items():
            b = m.behaviour
            refs = set(b.when)
            if isinstance(b.value, Ref): refs.add(b.value.ref)
            for rule in b.rules:
                refs.update(rule.when)
                if isinstance(rule.value, Ref): refs.add(rule.value.ref)
            if refs - known:
                raise ValueError(f"{name}: unknown/forward references {sorted(refs-known)}; declare dependencies first")
            if m.interval is not None and m.interval < self.interval:
                raise ValueError(f"{name}: measurement interval is faster than engine interval")
            definitions = {**self.controls, **self.measurements}
            targets = [b.value] + [rule.value for rule in b.rules]
            for target in targets:
                dtype = definitions[target.ref].dtype if isinstance(target, Ref) else ('bool' if type(target) is bool else 'float')
                if (dtype == 'bool') != (m.dtype == 'bool'):
                    raise ValueError(f"{name}: behaviour target has incompatible type")
            for condition in [b.when] + [r.when for r in b.rules]:
                for key, value in condition.items():
                    check_value(value, definitions[key].dtype)
            known.add(name)
        used = set()
        for m in self.modbus.mappings:
            if m.measurement not in self.measurements:
                raise ValueError(f"unknown mapped measurement {m.measurement}")
            if (m.table == "discrete") != (m.encoding == "bool"):
                raise ValueError("discrete inputs require bool encoding; registers require numeric encoding")
            if m.address + m.width > 65536:
                raise ValueError("register range exceeds 65535")
            validate_encoding(self.measurements[m.measurement].initial, m)
            for a in range(m.address, m.address+m.width):
                key = (m.table, a)
                if key in used: raise ValueError(f"overlapping register {key}")
                used.add(key)
        for b in self.visualisation.bindings:
            if b.variable not in known: raise ValueError(f"unknown visual variable {b.variable}")
        if set(self.visualisation.charts) - set(self.measurements):
            raise ValueError("unknown chart measurement")
        return self

def validate_encoding(value, mapping):
    if mapping.encoding != 'bool':
        try:
            raw = value / mapping.scale
            struct.pack({'uint16': '>H', 'int16': '>h', 'uint32': '>I', 'float32': '>f'}[mapping.encoding],
                        raw if mapping.encoding == 'float32' else round(raw))
        except (OverflowError, struct.error, ValueError) as exc:
            raise ValueError(f'{mapping.measurement}: initial value exceeds encoding') from exc


def check_value(value, dtype, minimum=None, maximum=None):
    if dtype == "bool":
        if type(value) is not bool: raise ValueError("expected a boolean")
    elif isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError("expected a finite number")
    elif dtype == "int" and int(value) != value:
        raise ValueError("expected an integer")
    if minimum is not None and value < minimum: raise ValueError(f"minimum is {minimum}")
    if maximum is not None and value > maximum: raise ValueError(f"maximum is {maximum}")
    return value

def load(path: str | Path) -> Simulation:
    path = Path(path)
    try:
        config = Simulation.model_validate(read_yaml(path))
        if config.visualisation.svg:
            asset = (path.parent / config.visualisation.svg).resolve()
            if not asset.is_relative_to(path.parent.resolve()):
                raise ValueError("SVG must be within simulation directory")
            if not asset.is_file(): raise ValueError(f"SVG not found: {asset}")
            try:
                root = ET.parse(asset).getroot()
            except ET.ParseError as exc:
                raise ValueError(f"Invalid SVG: {exc}") from exc
            if root.tag != '{http://www.w3.org/2000/svg}svg':
                raise ValueError("visualisation must be an SVG document")
            ids = {e.attrib['id'] for e in root.iter() if 'id' in e.attrib}
            missing = {b.element for b in config.visualisation.bindings} - ids
            if missing:
                raise ValueError(f"SVG binding elements not found: {sorted(missing)}")
        return config
    except (ValueError, OSError, yaml.YAMLError) as exc:
        raise ValueError(f"Configuration {path}: {exc}") from exc
