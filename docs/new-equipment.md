# Add an equipment simulation

1. Copy `simulations/test-bench` to a new directory and choose an identity and engine interval.
2. Define typed operator controls and initial values with suitable limits.
3. Declare dependent measurements after their dependencies. Combine the existing behaviours and first-match conditions to describe the equipment. Use a fixed seed for repeatable test sequences.
4. Assign unique zero-based addresses within each Modbus table and explicit encoding, scaling and word order. Addresses can overlap between different tables, but not within one table.
5. Optionally add a trusted local SVG, bind element IDs to variables, and list chart measurements. Keep equipment-specific animation CSS in the SVG.
6. Place the entry at `simulations/your-equipment/simulation.yaml`, refresh the web catalogue, and select its unique YAML `id`. Verify `/api/config`, `/api/state` and decoded Modbus values. Alternatively use `SIMULATION_PATH=simulations/your-equipment/simulation.yaml industrial-simulator` to select it at startup. Invalid/duplicate IDs appear unavailable; they do not prevent selecting other valid entries.

The included test bench uses random and periodic behaviour with no custom SVG, demonstrating a second equipment configuration without engine changes. No graphical editor, expressions or Python plugins are needed to define equipment using the six supplied behaviours.

## Composed equipment and installations

For a new reusable model, create an `equipment` document under the simulation root
with the existing ordered signal/behaviour fields. Create explicit PLC aliases or
reusable sampled instrument definitions, bind their inputs to compatible model
signals in an installation, and attach protocol mappings. Reference presentation
assets directly. See [v2 examples and validation](configuration-v2.md).

Adding a supported instrument instance needs YAML only. It samples independently
of clients and other instruments. Do not copy model behaviours into protocol files,
add implicit unit conversions or expose every signal with a wildcard. New protocol
types still require deliberate code and integration tests; no unsupported network
interface is implied by a template.
