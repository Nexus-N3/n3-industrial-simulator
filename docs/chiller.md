# Representative water chiller

The default equipment starts enabled with pump and compressor enabled, no fault, a 7 °C setpoint, 12 °C supply, 15 °C return, 18 m³/h flow, 2.1 / 3.2 bar pressures, 9.2 kW electrical power and a 2900 rpm compressor.

Supply temperature approaches the setpoint exponentially with a 35-second time constant while the compressor runs. When cooling stops it approaches 24 °C. Return temperature approaches 12 °C during cooling and 25 °C otherwise, with a 45-second time constant. It is an illustrative independent trajectory, not a heat-balance model.

The pump runs only when equipment is enabled, the pump control is enabled, and fault code is zero. The compressor also requires its enable control and a running pump. Stopping either chiller or pump stops compression. Any nonzero simulated fault stops both machines and highlights the chiller in the SVG. Clearing the fault allows enabled equipment to resume.

Flow approaches 18 m³/h or zero with a 2-second time constant and is clamped nonnegative. Pressures approach running targets or 1 bar static pressure with a 3-second time constant. Power is 9.2 kW with compression, 1.2 kW with pump only, and 0.05 kW otherwise. Small configurable uniform noise is defined in YAML. Operating hours accumulate while the compressor runs, at one second of hours per simulated second.

Supply, return, pressures, power, compressor speed and hours update at 1 Hz. Flow updates at 5 Hz. Fault code, equipment running states and setpoint are evaluated on change. Slower scheduled measurements reflect controls on their next update. Reset returns the initial configuration and random seed and resumes the simulation.

These are representative values for software interface testing. No claim is made about engineering accuracy, physical protection, efficiency or process optimisation.
