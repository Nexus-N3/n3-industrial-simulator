"""Pure observation transforms shared by sampling and initial-value validation.

No random draws or equipment evaluation take place here. Initial bounds describe
all allowed initial noise draws, not the equipment's future trajectory.
"""


def instrument_value(value, measurement, noise=0.):
    if measurement.alias:
        return value
    if measurement.noise:
        value += noise
    if measurement.minimum is not None:
        value = max(value, measurement.minimum)
    if measurement.maximum is not None:
        value = min(value, measurement.maximum)
    return (bool(value) if measurement.dtype == 'bool' else
            int(round(value)) if measurement.dtype == 'int' else float(value))


def initial_values(source, measurement):
    """Endpoints of the monotone noise/clamp/cast transform, without RNG use."""
    if measurement.alias:
        return (source,)
    return tuple(instrument_value(source, measurement, offset)
                 for offset in (-measurement.noise, measurement.noise))
