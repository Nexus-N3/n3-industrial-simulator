"""Static safe YAML with duplicate/merge-key rejection and file context."""
from pathlib import Path
import yaml

class UniqueLoader(yaml.SafeLoader):
    pass

def mapping(loader, node, deep=False):
    result = {}
    for key_node, value_node in node.value:
        if key_node.tag == 'tag:yaml.org,2002:merge':
            raise yaml.constructor.ConstructorError(None, None, 'YAML merge keys are not supported', key_node.start_mark)
        key = loader.construct_object(key_node, deep=deep)
        try:
            if key in result:
                raise yaml.constructor.ConstructorError(None, None, f'Duplicate key: {key}', key_node.start_mark)
            result[key] = loader.construct_object(value_node, deep=deep)
        except TypeError as exc:
            raise yaml.constructor.ConstructorError(None, None, 'Unhashable YAML key', key_node.start_mark) from exc
    return result

UniqueLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, mapping)

def read_yaml(path):
    path = Path(path)
    try:
        data = yaml.load(path.read_text(), Loader=UniqueLoader)
        if not isinstance(data, dict):
            raise ValueError('Expected a YAML mapping document')
        return data
    except (OSError, ValueError, yaml.YAMLError) as exc:
        raise ValueError(f'{path}: {exc}') from exc
