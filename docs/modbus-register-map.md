# Chiller Modbus register map

Default endpoint: **127.0.0.1:5020**, unit **1**. All addresses below are **zero-based PDU addresses**; do not add 30001/40001 reference-number prefixes. All tables are externally read-only, including holding registers. Writes receive Modbus exception 01. Unmapped ranges receive exception 02.

Bytes within a word are big-endian. Every chiller multi-word value is IEEE754 float32 with **high word first** (`word_order: big`). Scale is 1, so values are in the listed engineering units. FC02 values occupy single bits, not 16-bit registers. Bits within Modbus response bytes use standard Modbus least-significant-bit-first packing handled by PyModbus.

| Measurement | Function / table | Start address | Width | Encoding | Scale | Word order | Units | Update |
| --- | --- | ---: | --- | --- | ---: | --- | --- | --- |
| Supply water temperature | 04 / input registers | 0 | 2 words | float32 | 1 | big | °C | 1 Hz |
| Return water temperature | 04 / input registers | 2 | 2 words | float32 | 1 | big | °C | 1 Hz |
| Water flow rate | 04 / input registers | 4 | 2 words | float32 | 1 | big | m³/h | 5 Hz |
| Inlet pressure | 04 / input registers | 6 | 2 words | float32 | 1 | big | bar | 1 Hz |
| Outlet pressure | 04 / input registers | 8 | 2 words | float32 | 1 | big | bar | 1 Hz |
| Electrical power | 04 / input registers | 10 | 2 words | float32 | 1 | big | kW | 1 Hz |
| Compressor speed | 04 / input registers | 12 | 1 words | uint16 | 1 | big | rpm | 1 Hz |
| Operating hours | 04 / input registers | 13 | 2 words | float32 | 1 | big | h | 1 Hz |
| Equipment fault code | 04 / input registers | 15 | 1 words | uint16 | 1 | big | — | On change |
| Temperature setpoint | 03 / holding registers | 0 | 2 words | float32 | 1 | big | °C | On change |
| Compressor running | 02 / discrete inputs | 0 | 1 bit | bool | 1 | big | — | On change |
| Pump running | 02 / discrete inputs | 1 | 1 bit | bool | 1 | big | — | On change |

Examples: supply 12.0 °C encodes as `0x4140 0x0000`; setpoint 7.0 °C as `0x40E0 0x0000`; speed 2900 rpm as `0x0B54`. Operating hours at input addresses 13–14 is float32 hours, not seconds. Fault zero means no fault; 1–999 are illustrative operator-injected fault codes. Discrete true means the equipment component is running.

One request for input addresses 0–15 reads every input register in a consistent snapshot. Holding setpoint and discrete states are separate requests and may reflect a later revision. Partial float reads are supported, but read both words together to avoid mixing revisions across requests. No coils are mapped. FC02 responses can contain padding bits; request and interpret only configured bits.

Latest values are returned on demand. Poll rates do not drive simulation execution or guarantee receipt of every generated sample. The web API controls setpoint and equipment states; external industrial clients cannot write them.
