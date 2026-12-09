"""Discovery of existing v1 entry files; no configuration inheritance or hot reload."""
from dataclasses import dataclass
import hashlib
from pathlib import Path
import xml.etree.ElementTree as ET

import yaml

from industrial_simulator.configuration import Simulation, load
from industrial_simulator.configuration.yaml_io import read_yaml
from industrial_simulator.configuration.installation import resolve


@dataclass(frozen=True)
class PreparedSimulation:
    path: Path
    config: Simulation
    svg: bytes | None
    fingerprint: str


def prepare(path: Path, root: Path) -> PreparedSimulation:
    """Validate and capture a definition and its asset within the trusted root."""
    path, root = path.resolve(), root.resolve()
    if not path.is_relative_to(root):
        raise ValueError('Configuration path is outside the simulation root')
    document = read_yaml(path)
    origin = path
    if 'schema_version' in document:
        if document['schema_version'] != 2 or document.get('kind') != 'installation':
            raise ValueError(f'{path}: unsupported version or document kind')
        config, origin = resolve(path, root)
    else:
        config = load(path)
    svg = None
    if config.visualisation.svg:
        asset = (origin.parent / config.visualisation.svg).resolve()
        if not asset.is_relative_to(root) or (not hasattr(config, 'schema_version') and not asset.is_relative_to(path.parent)):
            raise ValueError('SVG path is outside the simulation directory')
        svg = asset.read_bytes()
        # Validate the captured bytes too: the live file is never served later.
        try:
            document = ET.fromstring(svg)
        except ET.ParseError as exc:
            raise ValueError(f"Invalid SVG: {exc}") from exc
        ids = {e.attrib['id'] for e in document.iter() if 'id' in e.attrib}
        if document.tag != '{http://www.w3.org/2000/svg}svg' or any(
                binding.element not in ids for binding in config.visualisation.bindings):
            raise ValueError('Invalid SVG document or missing binding elements')
    fingerprint = hashlib.sha256(config.model_dump_json().encode() + (svg or b'')).hexdigest()
    return PreparedSimulation(path, config, svg, fingerprint)


class SimulationCatalogue:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.entries = []
        self.error = None
        self.refresh()

    def refresh(self):
        entries = []
        self.error = None
        try:
            if not self.root.is_dir():
                raise ValueError(f'Simulation root is not a directory: {self.root}')
            for path in sorted(self.root.rglob('simulation.yaml')):
                entry = {'id': None, 'name': path.parent.name, 'description': '',
                         'path': str(path.relative_to(self.root)), 'available': False, 'error': None}
                try:
                    if not path.resolve().is_relative_to(self.root):
                        raise ValueError('Configuration path is outside the simulation root')
                    # Recover identity even when the remaining configuration is invalid.
                    metadata = read_yaml(path)
                    if metadata.get('kind') not in (None, 'installation'):
                        continue
                    if isinstance(metadata, dict):
                        for key in ('id', 'name', 'description'):
                            if isinstance(metadata.get(key), str):
                                entry[key] = metadata[key]
                    prepared = prepare(path, self.root)
                    if not prepared.config.id:
                        raise ValueError('Simulation identity must not be empty')
                    entry.update(id=prepared.config.id, name=prepared.config.name,
                                 description=prepared.config.description, available=True, schema_version=getattr(prepared.config, 'schema_version', 1))
                except (ValueError, OSError, yaml.YAMLError, ET.ParseError, ArithmeticError, TypeError) as exc:
                    entry['error'] = str(exc)
                entries.append(entry)
        except (ValueError, OSError) as exc:
            self.error = str(exc)
        counts = {}
        for entry in entries:
            if entry['id'] is not None:
                counts[entry['id']] = counts.get(entry['id'], 0) + 1
        for entry in entries:
            if entry['id'] is not None and counts[entry['id']] > 1:
                entry.update(available=False, error=f'Duplicate simulation identity: {entry["id"]}')
        self.entries = sorted(entries, key=lambda e: (e['id'] or '', e['path']))
        return self.snapshot()

    def snapshot(self):
        return {'entries': [e.copy() for e in self.entries], 'error': self.error}

    def resolve(self, identity):
        # Selection always rediscovers/revalidates, including newly introduced duplicates.
        self.refresh()
        matches = [e for e in self.entries if e['id'] == identity]
        if not matches:
            raise ValueError(f'Unknown simulation identity: {identity}')
        if len(matches) != 1 or not matches[0]['available']:
            raise ValueError(matches[0]['error'])
        return prepare(self.root / matches[0]['path'], self.root)

    def identity_for_path(self, path):
        path = Path(path).resolve()
        if not path.is_relative_to(self.root):
            raise ValueError('Initial configuration is outside the simulation root')
        matches = [e for e in self.entries if (self.root / e['path']).resolve() == path]
        if not matches:
            raise ValueError(f'Initial configuration is not a discovered simulation.yaml: {path}')
        if not matches[0]['available']:
            raise ValueError(matches[0]['error'])
        return matches[0]['id']
