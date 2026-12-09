"""Static installation selection for external clients; no server/runtime imports."""
from pathlib import Path
from industrial_simulator.configuration.installation import resolve, infer_root

def select_attachment(path, protocol, interface=None, device=None, root=None):
    path = Path(path).resolve()
    config, _ = resolve(path, Path(root).resolve() if root else infer_root(path))
    choices = {key: value for key, value in config.interfaces.items()
               if (value.type.startswith('modbus') if protocol == 'modbus' else value.type == protocol)}
    if interface is not None:
        if interface not in choices:
            raise ValueError(f'No {protocol} interface named {interface}')
        selected = choices[interface]
    else:
        if len(choices) != 1:
            raise ValueError('Interface selection is ambiguous or unavailable; specify --interface')
        interface, selected = next(iter(choices.items()))
    attachments = [a for a in selected.devices if device is None or a.device == device]
    if len(attachments) != 1:
        raise ValueError('Device selection is ambiguous or unavailable; specify --device')
    return config, interface, selected, attachments[0]
