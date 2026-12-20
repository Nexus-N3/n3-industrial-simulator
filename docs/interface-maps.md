# Supplied installation interface maps

All register addresses are zero-based PDU addresses. Modbus maps are externally
read-only; holding registers are readable but not remotely writable. Bytes within
a word are big-endian. `big` word order means high 16-bit word first. Decode
engineering values as raw × scale. Sample timing is backend-owned, independent of
client polling and browser refresh. Device names identify distinct authoritative
readings; a measurement attached to two interfaces is sampled only once.

## Chiller — PLC / Modbus TCP

ID: `chiller-modbus`. [Manifest](../simulations/installations/chiller-modbus/simulation.yaml).

### `plc_tcp` — modbus_tcp

Endpoint: `127.0.0.1:5020`. Initially **enabled**.

Device `plc` — Chiller PLC, unit **1**.

| Measurement | Table / function | Address | Width | Encoding | Scale | Word order | Units | Source | Update |
| --- | --- | ---: | ---: | --- | ---: | --- | --- | --- | --- |
| supply_temperature | input / FC04 | 0 | 2 words | float32 | 1 | big | °C | supply_temperature (identity alias) | 1 Hz |
| return_temperature | input / FC04 | 2 | 2 words | float32 | 1 | big | °C | return_temperature (identity alias) | 1 Hz |
| flow_rate | input / FC04 | 4 | 2 words | float32 | 1 | big | m³/h | flow_rate (identity alias) | 5 Hz |
| inlet_pressure | input / FC04 | 6 | 2 words | float32 | 1 | big | bar | inlet_pressure (identity alias) | 1 Hz |
| outlet_pressure | input / FC04 | 8 | 2 words | float32 | 1 | big | bar | outlet_pressure (identity alias) | 1 Hz |
| electrical_power | input / FC04 | 10 | 2 words | float32 | 1 | big | kW | electrical_power (identity alias) | 1 Hz |
| compressor_speed | input / FC04 | 12 | 1 words | uint16 | 1 | big | rpm | compressor_speed (identity alias) | 1 Hz |
| operating_hours | input / FC04 | 13 | 2 words | float32 | 1 | big | h | operating_hours (identity alias) | 1 Hz |
| fault_code | input / FC04 | 15 | 1 words | uint16 | 1 | big | — | fault_code (identity alias) | on change |
| temperature_setpoint | holding / FC03 | 0 | 2 words | float32 | 1 | big | °C | temperature_setpoint (identity alias) | on change |
| compressor_running | discrete / FC02 | 0 | 1 bit | bool | 1 | big | — | compressor_running (identity alias) | on change |
| pump_running | discrete / FC02 | 1 | 1 bit | bool | 1 | big | — | pump_running (identity alias) | on change |

## Chiller — PLC / OPC UA

ID: `chiller-opcua`. [Manifest](../simulations/installations/chiller-opcua/simulation.yaml).

### `plc_ua` — opcua

Endpoint: `127.0.0.1:4840/n3/`. Initially **enabled**.

Namespace URI: `urn:nexus-n3:chiller`. Device object string NodeIds: `device:<device-id>`. Each variable also has a read-only `<node-id>.units` EngineeringUnits property. Resolve the URI to the namespace index on each connection.

Device `plc` — Chiller PLC.

| Measurement | String NodeId | UA type | Units | Source | Update |
| --- | --- | --- | --- | --- | --- |
| fault_code | `plc.fault_code` | Int64 | — | fault_code (identity alias) | on change |
| pump_running | `plc.pump_running` | Boolean | — | pump_running (identity alias) | on change |
| compressor_running | `plc.compressor_running` | Boolean | — | compressor_running (identity alias) | on change |
| temperature_setpoint | `plc.temperature_setpoint` | Double | °C | temperature_setpoint (identity alias) | on change |
| supply_temperature | `plc.supply_temperature` | Double | °C | supply_temperature (identity alias) | 1 Hz |
| return_temperature | `plc.return_temperature` | Double | °C | return_temperature (identity alias) | 1 Hz |
| flow_rate | `plc.flow_rate` | Double | m³/h | flow_rate (identity alias) | 5 Hz |
| inlet_pressure | `plc.inlet_pressure` | Double | bar | inlet_pressure (identity alias) | 1 Hz |
| outlet_pressure | `plc.outlet_pressure` | Double | bar | outlet_pressure (identity alias) | 1 Hz |
| electrical_power | `plc.electrical_power` | Double | kW | electrical_power (identity alias) | 1 Hz |
| compressor_speed | `plc.compressor_speed` | Int64 | rpm | compressor_speed (identity alias) | 1 Hz |
| operating_hours | `plc.operating_hours` | Double | h | operating_hours (identity alias) | 1 Hz |

## Chiller — Modbus PLC and independent sensors

ID: `chiller-hybrid`. [Manifest](../simulations/installations/chiller-hybrid/simulation.yaml).

### `plc_tcp` — modbus_tcp

Endpoint: `127.0.0.1:5020`. Initially **enabled**.

Device `plc` — Chiller PLC, unit **1**.

| Measurement | Table / function | Address | Width | Encoding | Scale | Word order | Units | Source | Update |
| --- | --- | ---: | ---: | --- | ---: | --- | --- | --- | --- |
| supply_temperature | input / FC04 | 0 | 2 words | float32 | 1 | big | °C | supply_temperature (identity alias) | 1 Hz |
| return_temperature | input / FC04 | 2 | 2 words | float32 | 1 | big | °C | return_temperature (identity alias) | 1 Hz |
| flow_rate | input / FC04 | 4 | 2 words | float32 | 1 | big | m³/h | flow_rate (identity alias) | 5 Hz |
| inlet_pressure | input / FC04 | 6 | 2 words | float32 | 1 | big | bar | inlet_pressure (identity alias) | 1 Hz |
| outlet_pressure | input / FC04 | 8 | 2 words | float32 | 1 | big | bar | outlet_pressure (identity alias) | 1 Hz |
| electrical_power | input / FC04 | 10 | 2 words | float32 | 1 | big | kW | electrical_power (identity alias) | 1 Hz |
| compressor_speed | input / FC04 | 12 | 1 words | uint16 | 1 | big | rpm | compressor_speed (identity alias) | 1 Hz |
| operating_hours | input / FC04 | 13 | 2 words | float32 | 1 | big | h | operating_hours (identity alias) | 1 Hz |
| fault_code | input / FC04 | 15 | 1 words | uint16 | 1 | big | — | fault_code (identity alias) | on change |
| temperature_setpoint | holding / FC03 | 0 | 2 words | float32 | 1 | big | °C | temperature_setpoint (identity alias) | on change |
| compressor_running | discrete / FC02 | 0 | 1 bit | bool | 1 | big | — | compressor_running (identity alias) | on change |
| pump_running | discrete / FC02 | 1 | 1 bit | bool | 1 | big | — | pump_running (identity alias) | on change |

Device `supply_probe` — Temperature probe, unit **11**.

| Measurement | Table / function | Address | Width | Encoding | Scale | Word order | Units | Source | Update |
| --- | --- | ---: | ---: | --- | ---: | --- | --- | --- | --- |
| temperature | input / FC04 | 0 | 2 words | float32 | 1 | big | °C | supply_temperature (sampled; noise ±0.03) | 2 Hz |

### `power_tcp` — modbus_tcp

Endpoint: `127.0.0.1:5021`. Initially **enabled**.

Device `power_meter` — Electrical power meter, unit **2**.

| Measurement | Table / function | Address | Width | Encoding | Scale | Word order | Units | Source | Update |
| --- | --- | ---: | ---: | --- | ---: | --- | --- | --- | --- |
| power | input / FC04 | 0 | 2 words | float32 | 1 | big | kW | electrical_power (sampled; noise ±0.01) | 2 Hz |

### `instruments_rtu` — modbus_rtu

Endpoint: `/tmp/n3-rtu-server, 9600 baud 8N1`. Initially **disabled**.

Device `supply_probe` — Temperature probe, unit **11**.

| Measurement | Table / function | Address | Width | Encoding | Scale | Word order | Units | Source | Update |
| --- | --- | ---: | ---: | --- | ---: | --- | --- | --- | --- |
| temperature | input / FC04 | 0 | 2 words | float32 | 1 | big | °C | supply_temperature (sampled; noise ±0.03) | 2 Hz |

Device `pressure_probe` — Pressure sensor, unit **12**.

| Measurement | Table / function | Address | Width | Encoding | Scale | Word order | Units | Source | Update |
| --- | --- | ---: | ---: | --- | ---: | --- | --- | --- | --- |
| pressure | input / FC04 | 0 | 2 words | float32 | 1 | big | bar | outlet_pressure (sampled; noise ±0.005) | 1 Hz |

Device `flow_probe` — Flow meter, unit **13**.

| Measurement | Table / function | Address | Width | Encoding | Scale | Word order | Units | Source | Update |
| --- | --- | ---: | ---: | --- | ---: | --- | --- | --- | --- |
| flow | input / FC04 | 0 | 2 words | float32 | 1 | big | m³/h | flow_rate (sampled; noise ±0.02) | 5 Hz |

## Known compatibility fixtures

For the PLC, initial supply 12.0 °C encodes as `[0x4140, 0x0000]`, setpoint 7.0 °C
as `[0x40E0, 0x0000]`, and compressor speed 2900 rpm as `[0x0B54]`. PLC booleans
0/1 are true initially. See also the retained [legacy map](modbus-register-map.md).
Independent instruments add their own configured noise and therefore need not
match those exact model values. Their raw words are encoded from centrally sampled
readings, never randomised during a protocol read. The supplied power meter and
RTU probes are illustrative profiles, not commercial product maps.

## Endress+Hauser instrumentation topology

The selectable `endress-hauser-topology` installation exposes six independent Modbus TCP
endpoints on loopback ports 5030–5035, with 34 measurements and no active PLC.
See [topology, complete maps and acquisition instructions](endress-hauser.md).

## Chiller network — independent instrument reference

`chiller-network` has one `gateway_tcp` interface at `127.0.0.1:5020` by default.
Every device reads FC04 input registers 0–1 as float32, scale 1, big word order.

| Device | Unit | Measurement | Unit | Independent interval |
| --- | --- | --- | --- | --- |
| supply_probe | 11 | temperature | °C | 0.5 s |
| return_probe | 14 | temperature | °C | 0.5 s |
| power_meter | 2 | power | kW | 0.5 s |
| pressure_probe | 12 | pressure | bar | 1.0 s |
| flow_probe | 13 | flow | m³/h | 0.2 s |

No PLC or serial endpoint is included. This composes existing device/register maps;
other installation mappings/protocols remain unchanged. See
[remote operation and Analytics correspondence](distributed-chiller.md).
