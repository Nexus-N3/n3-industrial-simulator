from pathlib import Path
import shutil

import pytest
import yaml

from industrial_simulator.configuration.catalogue import SimulationCatalogue

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def catalogue_root(tmp_path):
    root = tmp_path / 'simulations'
    root.mkdir()
    for legacy in ('chiller', 'test-bench'):
        shutil.copytree(ROOT / 'simulations' / legacy, root / legacy)
    return root


def test_discovery_is_ordered_and_does_not_expose_other_yaml(catalogue_root):
    (catalogue_root / 'template.yaml').write_text('not a simulation')
    catalogue = SimulationCatalogue(catalogue_root)
    assert [entry['id'] for entry in catalogue.entries] == ['test-bench', 'water-chiller-01']
    assert all(entry['available'] and entry['name'] and entry['description'] for entry in catalogue.entries)
    assert catalogue.resolve('water-chiller-01').config.modbus.port == 5020
    assert catalogue.resolve('water-chiller-01').svg.startswith(b'<svg')


def test_invalid_entries_do_not_hide_valid_entries(catalogue_root):
    broken = catalogue_root / 'broken'
    broken.mkdir()
    (broken / 'simulation.yaml').write_text('id: [broken')
    catalogue = SimulationCatalogue(catalogue_root)
    entry = next(e for e in catalogue.entries if e['path'].startswith('broken/'))
    assert not entry['available'] and entry['error']
    assert catalogue.resolve('test-bench').config.name == 'Generic Test Bench'


def test_duplicates_are_all_unavailable_even_if_one_is_invalid(catalogue_root):
    duplicate = catalogue_root / 'duplicate'
    duplicate.mkdir()
    (duplicate / 'simulation.yaml').write_text('id: water-chiller-01\nname: Broken duplicate\n')
    catalogue = SimulationCatalogue(catalogue_root)
    duplicates = [e for e in catalogue.entries if e['id'] == 'water-chiller-01']
    assert len(duplicates) == 2
    assert all(not e['available'] and 'Duplicate' in e['error'] for e in duplicates)
    with pytest.raises(ValueError, match='Duplicate'):
        catalogue.resolve('water-chiller-01')
    assert catalogue.resolve('test-bench')


def test_refresh_and_revalidation(catalogue_root):
    catalogue = SimulationCatalogue(catalogue_root)
    before = catalogue.resolve('test-bench')
    path = catalogue_root / 'test-bench/simulation.yaml'
    path.write_text(path.read_text().replace('seed: 123', 'seed: 456'))
    assert catalogue.resolve('test-bench').fingerprint != before.fingerprint
    assert before.config.seed == 123
    path.write_text('id: test-bench\nname: Invalid\n')
    with pytest.raises(ValueError, match='Configuration'):
        catalogue.resolve('test-bench')
    assert not next(e for e in catalogue.entries if e['id'] == 'test-bench')['available']


def test_symlink_entry_and_initial_path_cannot_escape_root(catalogue_root, tmp_path):
    outside = tmp_path / 'outside.yaml'
    shutil.copy(ROOT / 'simulations/test-bench/simulation.yaml', outside)
    directory = catalogue_root / 'escape'
    directory.mkdir()
    (directory / 'simulation.yaml').symlink_to(outside)
    catalogue = SimulationCatalogue(catalogue_root)
    entry = next(e for e in catalogue.entries if e['path'].startswith('escape/'))
    assert not entry['available'] and 'outside' in entry['error']
    with pytest.raises(ValueError, match='outside'):
        catalogue.identity_for_path(outside)
    with pytest.raises(ValueError, match='Unknown simulation identity'):
        catalogue.resolve(str(outside))


def test_svg_containment_and_captured_asset(catalogue_root, tmp_path):
    catalogue = SimulationCatalogue(catalogue_root)
    prepared = catalogue.resolve('water-chiller-01')
    svg = catalogue_root / 'chiller/visualisation.svg'
    captured = prepared.svg
    svg.write_text(svg.read_text().replace('CHILLER / CH-01', 'CHILLER / CH-02'))
    assert prepared.svg == captured
    assert catalogue.resolve('water-chiller-01').fingerprint != prepared.fingerprint
    svg.unlink()
    outside = tmp_path / 'outside.svg'
    outside.write_bytes(captured)
    svg.symlink_to(outside)
    with pytest.raises(ValueError, match='within|outside'):
        catalogue.resolve('water-chiller-01')


def test_missing_root_is_reported(tmp_path):
    catalogue = SimulationCatalogue(tmp_path / 'missing')
    assert catalogue.entries == [] and 'not a directory' in catalogue.error


def test_invalid_numeric_configuration_does_not_abort_discovery(catalogue_root):
    path = catalogue_root / 'test-bench/simulation.yaml'
    data = yaml.safe_load(path.read_text())
    data['measurements']['reference']['initial'] = 10**400
    path.write_text(yaml.safe_dump(data, sort_keys=False))
    catalogue = SimulationCatalogue(catalogue_root)
    invalid = next(e for e in catalogue.entries if e['id'] == 'test-bench')
    assert not invalid['available'] and invalid['error']
    assert catalogue.resolve('water-chiller-01')
