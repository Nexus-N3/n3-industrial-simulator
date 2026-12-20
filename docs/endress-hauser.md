# Endress+Hauser instrumentation topology

`endress-hauser-topology` is a configuration-only installation for developing external
Nexus N3 acquisition. It exposes 21 independently sampled logical instruments and
34 measurements through six Modbus TCP listeners. It does not emulate commercial
firmware or manufacturer register maps. Product names identify the reference topology.
The original reference image was not attached in the implementation session; the
explicit device and connection inventory in the task specification is the source.

Select **Endress+Hauser** and **Load simulation** in the existing dashboard. The
startup default remains `chiller-modbus`. Alternatively start directly:

```bash
SIMULATION_PATH=simulations/installations/endress-hauser-topology/simulation.yaml .venv/bin/industrial-simulator
```

Open <http://127.0.0.1:8000>. Use the ordinary start, pause, stop and reset buttons.
Each interface has an independent enable/disable button. Sampling continues while
an interface is disabled. Pause freezes measurements while listeners remain open;
stop closes listeners and retains values; reset restores initial values and seeds.
No serial device, virtual serial pair, extra container or hardware is required.
Do not set global `MODBUS_PORT`, `MODBUS_HOST` or `MODBUS_UNIT_ID` for this
multi-interface installation; configure each interface in its YAML instead.

## Topology and scope

Field instruments → six gateways/network devices → industrial Ethernet switch →
external edge device → data out. HART, heat measurement, pulses and Modbus RTU are
conceptual field connections. All actual acquisition uses Modbus TCP. Each gateway
has a separate switched connection. The BMS/PLC/SCADA branch identifies the
Allen-Bradley CompactLogix L2. The switch, PLC, edge and data-out nodes are visual
context only: no PLC map, switch management, internal acquisition or JSON publisher.

RH33 includes supply/return probes, water flow and thermal power/energy. HART-TCP
and RSG45 each include gas, compressed air, gas flow, steam flow and water flow
instruments. Pulse-TCP has count, rate and consumption. RTU-TCP has three generic
instruments at units 11–13. The HART MUX has three generic sampled instruments.
Names of unidentified instruments and gateways remain generic.

## Endpoints and illustrative register maps

All listeners bind `127.0.0.1` by default. Change host/port, unit IDs and mapping
references in `simulations/installations/endress-hauser-topology/simulation.yaml`.
The topology labels interfaces with stable interface identifiers. The existing
interface cards and installation configuration provide the actual configured host
addresses and TCP ports.
Unit IDs distinguish logical instruments within each endpoint, including HART
instruments; they do not imply actual field-protocol execution. Every measurement
is read-only **FC04 input registers**, using **zero-based** addresses. Each value
occupies two registers, big-endian bytes and high word first, scale **1.0**.
`float32` is IEEE 754; `uint32` is unsigned. No holding-register controls exist.

| Interface | Device / gateway | Port | Unit IDs |
|---|---|---|---|
| `rh33_tcp` | Endress+Hauser RH33 Heat Calculator | 5030 | 1, 2, 3, 4 |
| `hart_tcp` | HART-TCP Gateway | 5031 | 1, 2, 3, 4, 5 |
| `pulse_tcp` | Pulse-TCP Gateway | 5032 | 1 |
| `rtu_tcp` | RTU-TCP Gateway | 5033 | 11, 12, 13 |
| `hart_mux_tcp` | HART-Modbus TCP Gateway c/w MUX | 5034 | 21, 22, 23 |
| `rsg45_tcp` | Endress+Hauser RSG45 Flow Computer & Gateway | 5035 | 1, 2, 3, 4, 5 |

| Interface | Logical instrument (`--device`) | Unit | Measurement | Address | Encoding | Unit | Initial | Sample (s) |
|---|---|---|---|---|---|---|---|---|
| `rh33_tcp` | `rh33_supply` | 1 | temperature | 0 | float32 | °C | 80.0 | 0.5 |
| `rh33_tcp` | `rh33_return` | 2 | temperature | 0 | float32 | °C | 60.0 | 0.5 |
| `rh33_tcp` | `rh33_water` | 3 | flow | 0 | float32 | m³/h | 12.0 | 0.2 |
| `rh33_tcp` | `rh33_thermal` | 4 | power | 0 | float32 | kW | 279.0 | 0.5 |
| `rh33_tcp` | `rh33_thermal` | 4 | energy | 2 | float32 | kWh | 1000.0 | 1.0 |
| `hart_tcp` | `hart_gas_instrument` | 1 | flow | 0 | float32 | m³/h | 45.0 | 0.2 |
| `hart_tcp` | `hart_gas_instrument` | 1 | consumption | 2 | float32 | m³ | 100.0 | 1.0 |
| `hart_tcp` | `hart_compressed_air` | 2 | flow | 0 | float32 | m³/h | 120.0 | 0.2 |
| `hart_tcp` | `hart_compressed_air` | 2 | consumption | 2 | float32 | m³ | 200.0 | 1.0 |
| `hart_tcp` | `hart_gas_flow_meter` | 3 | flow | 0 | float32 | m³/h | 60.0 | 0.2 |
| `hart_tcp` | `hart_gas_flow_meter` | 3 | consumption | 2 | float32 | m³ | 300.0 | 1.0 |
| `hart_tcp` | `hart_steam_flow_meter` | 4 | flow | 0 | float32 | m³/h | 85.0 | 0.2 |
| `hart_tcp` | `hart_steam_flow_meter` | 4 | consumption | 2 | float32 | m³ | 400.0 | 1.0 |
| `hart_tcp` | `hart_water_flow_meter` | 5 | flow | 0 | float32 | m³/h | 18.0 | 0.2 |
| `hart_tcp` | `hart_water_flow_meter` | 5 | consumption | 2 | float32 | m³ | 500.0 | 1.0 |
| `pulse_tcp` | `pulse_source` | 1 | pulse_count | 0 | uint32 | pulses | 10000 | 1.0 |
| `pulse_tcp` | `pulse_source` | 1 | pulse_rate | 2 | float32 | Hz | 10.0 | 0.2 |
| `pulse_tcp` | `pulse_source` | 1 | consumption | 4 | float32 | m³ | 10.0 | 1.0 |
| `rtu_tcp` | `rtu_instrument_1` | 11 | temperature | 0 | float32 | °C | 25.0 | 0.5 |
| `rtu_tcp` | `rtu_instrument_2` | 12 | pressure | 0 | float32 | bar | 4.5 | 1.0 |
| `rtu_tcp` | `rtu_instrument_3` | 13 | flow | 0 | float32 | m³/h | 8.0 | 0.2 |
| `hart_mux_tcp` | `mux_instrument_1` | 21 | temperature | 0 | float32 | °C | 35.0 | 0.5 |
| `hart_mux_tcp` | `mux_instrument_2` | 22 | pressure | 0 | float32 | bar | 6.0 | 1.0 |
| `hart_mux_tcp` | `mux_instrument_3` | 23 | flow | 0 | float32 | m³/h | 15.0 | 0.2 |
| `rsg45_tcp` | `rsg45_gas_instrument` | 1 | flow | 0 | float32 | m³/h | 45.0 | 0.2 |
| `rsg45_tcp` | `rsg45_gas_instrument` | 1 | consumption | 2 | float32 | m³ | 100.0 | 1.0 |
| `rsg45_tcp` | `rsg45_compressed_air` | 2 | flow | 0 | float32 | m³/h | 120.0 | 0.2 |
| `rsg45_tcp` | `rsg45_compressed_air` | 2 | consumption | 2 | float32 | m³ | 200.0 | 1.0 |
| `rsg45_tcp` | `rsg45_gas_flow_meter` | 3 | flow | 0 | float32 | m³/h | 60.0 | 0.2 |
| `rsg45_tcp` | `rsg45_gas_flow_meter` | 3 | consumption | 2 | float32 | m³ | 300.0 | 1.0 |
| `rsg45_tcp` | `rsg45_steam_flow_meter` | 4 | flow | 0 | float32 | m³/h | 85.0 | 0.2 |
| `rsg45_tcp` | `rsg45_steam_flow_meter` | 4 | consumption | 2 | float32 | m³ | 400.0 | 1.0 |
| `rsg45_tcp` | `rsg45_water_flow_meter` | 5 | flow | 0 | float32 | m³/h | 18.0 | 0.2 |
| `rsg45_tcp` | `rsg45_water_flow_meter` | 5 | consumption | 2 | float32 | m³ | 500.0 | 1.0 |

## Measurement behaviour

`model.yaml` supplies deterministic periodic signals with ±0.5% variation and
30-second periods, or non-decreasing counters; no process physics or controls.
Existing temperature/pressure/flow definitions sample at 0.5/1.0/0.2 seconds with
small bounded instrument noise. New reusable flow-total, thermal-energy and pulse
instruments sample rates at 0.2 or 0.5 seconds and totals at 1 second without noise.
All sources and samples run on the existing engine, independently of polling.
Source timing, baseline, amplitude, counter rate and seed are configurable in the
model; instrument sample intervals reside in reusable device YAML definitions.

Flow totals rise at the nominal flow / 3600, thermal energy at 279 / 3600 kWh/s,
and pulse count at 10 pulses/s, with consumption at 0.01 m³/s. Rates are deliberately
constant and do not integrate instantaneous periodic variations. Gas and steam
volumes are illustrative m³ without reference-condition or density compensation.
Totals resume on start and reset to their documented representative initial values,
not zero. Float32 totals lose fine precision at very large values; uint32 pulse
count has finite capacity (about 13.6 years at 10 pulses/s from its initial count).
No overflow/rollover behaviour or persistence is added.

## External acquisition

With the installation running, use the existing tools from another terminal:

```bash
.venv/bin/python scripts/read_modbus.py --simulation simulations/installations/endress-hauser-topology/simulation.yaml --interface rh33_tcp --device rh33_thermal
.venv/bin/python scripts/read_modbus.py --simulation simulations/installations/endress-hauser-topology/simulation.yaml --interface rtu_tcp --device rtu_instrument_2
.venv/bin/python scripts/monitor_modbus.py --simulation simulations/installations/endress-hauser-topology/simulation.yaml --interface pulse_tcp --device pulse_source --interval 0.2 --raw
```

Use any interface/device pair from the table; repeat for RTU units 11, 12 and 13.
The reader chooses unit IDs and maps from YAML. Run monitors in parallel for
concurrent acquisition. Disable one interface in the dashboard: its monitor reports
connection/acquisition failures and retries, while others continue. Re-enable it
to observe successful reconnection and advanced counts. No utility reads live
values from the web API or simulator engine.

The SVG binds one representative source value per row; the dashboard instrument
cards show actual sampled device values (including probe noise), sample ages and
revisions. Interface cards expose endpoint status, toggles and every register map.

For automated real TCP acquisition, lifecycle, configuration and browser checks:

```bash
.venv/bin/pytest -q tests/integration/test_endress_hauser.py
.venv/bin/pytest -q tests/browser/test_simulation_selection_browser.py
```

See the [implementation report](reviews/2026-12-11-endress-hauser-topology-implementation-report.md)
for executed validation and limits. Docker port publishing remains unchanged;
local execution provides the six listeners without any Docker changes.
