# Add an equipment simulation

1. Copy `simulations/test-bench` to a new directory and choose an identity and engine interval.
2. Define typed operator controls and initial values with suitable limits.
3. Declare dependent measurements after their dependencies. Combine the existing behaviours and first-match conditions to describe the equipment. Use a fixed seed for repeatable test sequences.
4. Assign unique zero-based addresses within each Modbus table and explicit encoding, scaling and word order. Addresses can overlap between different tables, but not within one table.
5. Optionally add a trusted local SVG, bind element IDs to variables, and list chart measurements. Keep equipment-specific animation CSS in the SVG.
6. Run `SIMULATION_PATH=simulations/your-equipment/simulation.yaml industrial-simulator` and verify `/api/config`, `/api/state` and decoded Modbus values.

The included test bench uses random and periodic behaviour with no custom SVG, demonstrating a second equipment configuration without engine changes. No graphical editor, expressions or Python plugins are needed to define equipment using the six supplied behaviours.
