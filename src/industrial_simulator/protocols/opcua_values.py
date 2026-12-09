"""OPC UA scalar contract; static validation has no server/library dependency."""
import math


def scalar_value(value, dtype):
    if dtype == 'bool':
        if type(value) is not bool:
            raise ValueError('OPC UA Boolean requires a boolean')
        return value
    if type(value) not in (int, float):
        raise ValueError('OPC UA numeric value required')
    if dtype == 'int':
        if isinstance(value, float) and (not math.isfinite(value) or not value.is_integer()):
            raise ValueError('OPC UA Int64 requires an integral finite value')
        if not -(2**63) <= value <= 2**63-1:
            raise ValueError('OPC UA Int64 value outside representable bounds')
        return int(value)
    if dtype != 'float':
        raise ValueError(f'Unsupported OPC UA scalar type: {dtype}')
    try:
        result = float(value)
    except OverflowError as exc:
        raise ValueError('OPC UA Double value outside representable bounds') from exc
    if not math.isfinite(result):
        raise ValueError('OPC UA Double requires a finite value')
    return result
