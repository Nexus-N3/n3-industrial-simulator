# Simulation configuration (version 1)

This documents the retained unversioned schema. For reusable equipment/device/installation
composition and multiple interfaces see [Version 2 configuration](configuration-v2.md).
Both formats use safe loading with duplicate/merge-key rejection.

See [the complete chiller YAML](../simulations/chiller/simulation.yaml) and [a small generic example](../simulations/test-bench/simulation.yaml). Unknown fields, invalid types, non-finite numeric values, invalid control ranges and references fail startup with the configuration filename and Pydantic field path.

Top level: `id`, `name`, `description`, `interval` (engine seconds, 0.01–10), `seed` (integer), `controls`, `measurements`, `modbus` and optional `visualisation`.

Controls have `label`, `dtype` (`bool`, `int`, `float`), `initial` and optional `minimum` / `maximum`. Measurements have the same identity/type/unit/initial fields, an `interval` in seconds (no faster than the engine), optional bounds and a `behaviour`. `interval: null` means deterministic on-change evaluation every tick and immediately after controls. Only `constant` and `state` with zero noise support this mode. Numeric bounds clamp results after noise. Measurement initial values must already satisfy their bounds.

References use `{ref: variable_name}`. Control names and measurement names must be distinct. Declare measurements in dependency order: a measurement may reference controls or earlier measurements. This prevents cycles and makes updates predictable. References must agree on boolean versus numeric type. Integer results are rounded; use float counters for fractional increments.

All behaviours support `value` (literal or reference), `rules` (ordered first-match overrides), and nonnegative uniform `noise`. Rules have `when: {variable: expected_value}` and `value`. All conditions must match by equality. Empty conditions always match. No expressions or executable code are accepted.

| Kind | Calculation / parameters |
| --- | --- |
| constant | `value` or first matching rule |
| state | `value` or first matching rule, used for state-dependent values |
| random | target + uniform(-`amplitude`, `amplitude`) |
| periodic | target + `amplitude` × sin(2π × elapsed / `period`) |
| transition | target + (previous − target) × exp(−dt / `tau`) |
| counter | previous + `rate` × dt when `when` matches; otherwise unchanged |

`period` and `tau` are positive seconds. `rate` is units per second. Noise is added after behaviour evaluation; clamp numeric quantities with `minimum` if negatives are invalid. Counter gating uses the condition at its evaluation time, so state changes inside an interval are represented at that sample's resolution.

Modbus has `host`, `port`, `unit_id` (1–247), `enabled`, and `mappings`. Each mapping supplies `measurement`, `table` (`input`, `holding`, `discrete`), zero-based `address`, `encoding` (`bool`, `uint16`, `int16`, `uint32`, `float32`), positive `scale` and `word_order` (`big` or `little`). Discrete inputs require bool encoding. Numeric registers use big-endian bytes inside each 16-bit word. Encode `raw = engineering_value / scale`; integers round to nearest (ties to even). Decode `engineering_value = raw × scale`. `little` reverses the order of 16-bit words only. No swapped bytes are supported. Initial values must fit the encoding; runtime overflow returns a device-failure exception instead of wrapping. Keep configured operating ranges inside the selected encoding.

Visualisation has optional `svg` (relative file within the simulation directory), `bindings`, and `charts` (measurement names). A binding supplies `element` (SVG id), `variable`, `mode` (`text`, `active`, `fault`), `precision` and `suffix`. Text uses decimal formatting; active/fault toggle CSS classes on truthy values. SVG assets are trusted local configuration, not untrusted uploads. Without an SVG, the measurement cards and configured charts provide a generic view.
