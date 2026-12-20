# Version 2 configuration composition

Unversioned `simulation.yaml` remains version 1. Its controls, numerical behaviours,
register map and visualisation are supported unchanged. Version 2 entry files have
`schema_version: 2` and `kind: installation`. Other versions are rejected. Only
installation entry files appear as v2 catalogue choices; reusable documents do not.

All documents use safe YAML and reject duplicate keys and merge keys. There is no
inheritance, executable expression, recursive include, templating or deep merge.
References are direct paths relative to their containing document, resolved through
symlinks and confined to `SIMULATION_ROOT`. Errors identify the source file and,
where relevant, device/interface/mapping. Active definitions and SVG bytes are
captured in memory; edits require explicit selection/reload, not just refresh.

## Documents and ownership

| Kind | Responsibilities | Supplied files |
| --- | --- | --- |
| `equipment` | Engine interval/seed, typed controls and ordered `signals` using existing measurement/behaviour fields | `models/chiller/model.yaml` |
| `device` | Name; explicit `aliases` or typed `inputs` and independently sampled `measurements` | `devices/*.yaml` |
| `installation` | Identity, equipment reference, device instances/bindings/seeds, interfaces and presentation reference | `installations/*/simulation.yaml` |
| `modbus_mapping` | Ordered `mappings` with measurement/table/address/encoding/scale/word_order | `mappings/*-modbus.yaml` |
| `opcua_mapping` | Ordered `mappings` with measurement/string `node_id` | `mappings/chiller-opcua.yaml` |
| `presentation` | Existing SVG, model-value bindings and chart names | `models/chiller/presentation.yaml` |

Every reusable document also declares `schema_version: 2` and its `kind`. The model
uses `signals` for the same definitions previously stored in v1 `measurements`.
Their ordering still determines valid dependency order; their numerical update
logic is unchanged. The model contains no interface mappings.

## Installation example

```yaml
schema_version: 2
kind: installation
id: chiller-modbus
name: Chiller — PLC / Modbus TCP
description: Representative development equipment
model: ../../models/chiller/model.yaml
presentation: ../../models/chiller/presentation.yaml
devices:
  plc:
    definition: ../../devices/chiller-plc.yaml
interfaces:
  plc_tcp:
    type: modbus_tcp
    host: 127.0.0.1
    port: 5020
    devices:
      - device: plc
        unit_id: 1
        mappings: ../../mappings/chiller-modbus.yaml
```

The PLC file declares each exposed alias explicitly, e.g.
`aliases: {supply_temperature: supply_temperature}`. Alias metadata comes from the
named model signal. An alias has exactly the source value, sample time and revision:
no new deadline, random draw, rounding or sampling latency. New model signals are
not automatically exposed.

An independently sampled device declares typed inputs and measurements:

```yaml
schema_version: 2
kind: device
name: Temperature probe
inputs:
  process: {dtype: float, unit: °C}
measurements:
  temperature:
    label: Temperature probe
    source: process
    dtype: float
    unit: °C
    interval: 0.5
    noise: 0.03
```

The installation instantiates it using:

```yaml
supply_probe:
  definition: ../../devices/temperature-probe.yaml
  bindings: {process: supply_temperature}
  seed: 4201
```

Bindings must exactly match declared inputs, reference existing model signals and
have identical types/units. No implicit conversions are performed. Measurements
require their own compatible type/unit, positive interval at least the model tick,
optional nonnegative uniform noise and optional minimum/maximum bounds. Bounds
apply after noise; boolean noise is rejected. A device can contain multiple named
measurements. `seed` is optional; the equipment seed is the default. Stable SHA-256
streams derived from a JSON tuple of seed/device/measurement isolate instruments
from each other and from the unchanged equipment RNG. Initial sampling occurs at
simulated time zero. Missed deadlines publish one latest sample, not catch-up bursts.

## Interfaces

Interfaces are named installation instances. Common fields: `type`, `enabled`
(default true), `devices` (nonempty attachments). One device can be attached to
several interfaces; all observe its same sampled reading. Unit/node mappings belong
to the attachment, not the equipment or sensor's physical behaviour.

- `modbus_tcp`: `host` (default loopback), `port`, device attachments with `unit_id`
  1–247 and a Modbus mapping reference. Units must be unique within the listener.
- `modbus_rtu`: `serial_device`, `baudrate` (default 9600), `data_bits` (7 or 8),
  `parity` (`N`, `E`, `O`), `stop_bits` (1 or 2), and addressed Modbus attachments.
  The supplied, verified profile is 9600 8N1. A disabled RTU interface may reference
  an absent serial device; enabling must actually open it successfully.
- `opcua`: `host`, `port`, `namespace_uri`, `endpoint_path` (default `/n3/`),
  `publish_interval` (default 0.05 seconds), and device attachments with OPC UA
  mapping references. Do not assign Modbus unit IDs to OPC UA attachments.

Mappings validate against the attached device, including bool/numeric compatibility,
address ranges and initial encoding bounds. Modbus overlaps are checked per device
and table. OPC UA NodeIds (including device objects and units properties) are unique
within one server. Register addresses can be reused by distinct units/listeners.
Network collisions include different protocols using the same address/port and
wildcard conflicts. Serial paths are checked after resolution. Actual bind/open is
still authoritative because another process can acquire a resource after validation.

`INTERFACE_BIND_HOST` explicitly overrides network **bind addresses only**, including
legacy TCP. Docker uses it to listen on container interfaces. It preserves all
configured ports and unit IDs and revalidates endpoint collisions. Existing
`MODBUS_HOST/PORT/UNIT_ID` overrides are accepted only for an unambiguous single TCP
listener/device; multi-interface or non-TCP installations reject them rather than
silently changing every endpoint. Prefer explicit YAML endpoints for local use.

The schema is intentionally limited to the implemented protocols. There is no
IO-Link, MQTT, S7 or EtherNet/IP configuration implying unsupported behaviour.

### Initial observation representability

Register structure (table/address/width/overlap/type) and initial reading encoding
are both validated. Identity aliases use the equipment source unchanged. Sampled
instruments use noise, then bounds, then the existing scalar conversion (including
integer `round`), exactly as backend sampling does. Validation checks both endpoints
of the possible initial noise range after this monotone transform. Every permitted
initial noise draw must fit; it does not depend on drawing one lucky seed value.
This consumes no random numbers. For example, source power 9.2 kW, zero noise and
maximum 1.0 kW produces 1.0 kW; uint16 at scale 0.0001 encodes raw 10000 and is valid.

This is an initial-value contract, not proof of the equipment's entire future
trajectory. Later Modbus encoding overflow returns device failure; later OPC UA
scalar overflow reports `BadOutOfRange`. Sampling and unrelated interfaces retain
their normal behaviour. The legacy model-based Modbus compatibility projection is
provided only for identity aliases; sampled-device installations use their explicit
v2 device/interface mappings.

## Explicit remote presentation (optional)

An installation may add `remote_presentation`, mapping an equipment measurement
name to a strict `{device: device_id, measurement: measurement_name}` pair. Targets
cannot be controls. Each source must exist, match the target's declared dtype/unit,
and have one unambiguous Modbus TCP mapping. Duplicate YAML keys are rejected.
The resolved definition retains this map. Omission defaults to an empty map and
preserves local behavior. It performs no computation or conversion and does not
alter simulation sampling bindings or SVG/chart definitions.

Remote acquisition requires a nonempty explicit map, one TCP interface and all
devices attached. `chiller-network` provides a complete five-instrument example;
see [its bindings and settings](distributed-chiller.md).
