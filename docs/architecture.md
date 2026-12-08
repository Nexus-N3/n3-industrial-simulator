# Architecture

`configuration` loads YAML with `safe_load` and strict Pydantic models, rejects unknown fields, resolves reference validity and checks register ranges/overlaps. Configuration contains all chiller-specific relationships, protocol mappings and SVG bindings.

`behaviours` contains six pure numerical behaviours. `engine` owns controls, values, simulated time, independent measurement deadlines and a seeded random generator. It imports neither web nor protocol code. It can be exercised synchronously with `advance(dt)` or run continuously as an asyncio task.

The single event loop replaces the values dictionary after a complete tick. No mutation of published dictionaries and no awaits occur during evaluation or register encoding. Readers see a complete revision; an individual multi-register Modbus read encodes one captured revision. Different requests may observe different revisions. Controls validate their entire change set before applying it.

`protocols/modbus` adapts the authoritative state to PyModbus device-context methods. PyModbus owns framing, TCP sessions, request processing and concurrent connections. FC02/03/04 read live state, including partial-register requests; unmapped gaps return exception 02. Every external write is rejected with exception 01, including read/write multiple registers. There is no separate protocol value cache to become stale.

`web` owns FastAPI lifecycle, API controls, static frontend and WebSockets. The browser receives latest snapshots at up to 5 Hz. Chart history has a 300-point limit per configured chart. Browser disconnects do not affect simulation. SVG bindings control text and active/fault CSS classes without equipment-specific JavaScript.

Run exactly one worker per simulator. Multiple workers would create separate simulation states and contend for the same Modbus port. A future protocol adapter should read the engine snapshot and own its lifecycle; no future protocol abstraction is implemented now.

Timing uses monotonic elapsed wall time while running. At most one sample is generated per due measurement per tick; delayed ticks skip historical deadlines rather than replaying missed samples. Seeds reproduce runs with the same sequence of time steps and control events. Live OS scheduling means two wall-clock runs are not bit-identical.
