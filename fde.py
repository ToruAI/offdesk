#!/usr/bin/env python3
"""Odwracalna próba FDE. Python >=3.10, wyłącznie biblioteka standardowa."""
import argparse
import difflib
import hashlib
import html
import json
import math
import re
import sys
import unicodedata
import warnings
from collections import deque
from datetime import datetime, timezone
from os.path import relpath
from pathlib import Path, PurePosixPath
from typing import Any, NoReturn

FOLDERS = ('sources', 'company', 'problems', 'solutions', 'projects')
LEGACY_FOLDERS = dict(zip(FOLDERS, ('źródła', 'firma', 'problemy', 'rozwiązania', 'projekty')))
LEGACY_FILES = {'CARD.md': 'KARTA.md', 'view.html': 'widok.html',
                'company.md': 'firma.md', 'result.json': 'wynik.json',
                'verdicts.json': 'werdykty.json'}
MODEL_FILE_LOCATIONS = (('', 'CARD.md'), ('', 'view.html'),
                        ('company', 'company.md'))
STATES = {'z materiału pochodnego', 'hipoteza', 'otwarte', 'propozycja', 'potwierdzone u źródła', 'artefakt danych'}
RULES = Path(__file__).parent / 'rules' / 'questions.json'


def load_yaml(text: str) -> Any:
    """Parse the documented YAML subset; never silently interpret other YAML."""
    def fail(line, message) -> NoReturn:
        raise ValueError(f'YAML line {line}: {message}')

    def scan(raw, line, flow_items=False):
        # Quotes delimit a scalar only at its start, never inside plain text.
        quote, escaped, positions = None, False, []
        value_start, in_flow = True, flow_items
        i = 0
        while i < len(raw):
            char = raw[i]
            if quote:
                if quote == '"' and char == '\\' and not escaped:
                    escaped = True; i += 1; continue
                if char == quote and not escaped:
                    if quote == "'" and i + 1 < len(raw) and raw[i + 1] == "'":
                        i += 2; continue
                    quote = None
                escaped = False
            elif char in "\"'" and value_start:
                quote, value_start = char, False
            elif char == '#' and (i == 0 or raw[i - 1].isspace()):
                return raw[:i].rstrip(), positions
            else:
                positions.append((i, char))
                if char == '[' and value_start:
                    in_flow, value_start = True, True
                elif char == ',' and in_flow:
                    value_start = True
                elif char == ':' and (i + 1 == len(raw) or raw[i + 1].isspace()):
                    value_start = True
                elif char == '-' and value_start and (i + 1 == len(raw) or raw[i + 1].isspace()):
                    value_start = True
                elif not char.isspace():
                    value_start = False
                    if char == ']':
                        in_flow = False
            i += 1
        if quote:
            fail(line, 'unterminated quote or multiline string')
        return raw.rstrip(), positions

    def scalar(raw, line):
        raw = raw.strip()
        if not raw:
            return None
        _, positions = scan(raw, line)
        if raw[0] == '"':
            try:
                value = json.loads(raw)
            except ValueError:
                fail(line, 'invalid double-quoted scalar (use JSON escapes)')
            if not isinstance(value, str):
                fail(line, 'expected quoted string')
            return value
        if raw[0] == "'":
            if not re.fullmatch(r"'(?:[^']|'')*'", raw):
                fail(line, 'invalid single-quoted scalar')
            return raw[1:-1].replace("''", "'")
        if raw[0] == '[':
            if not raw.endswith(']'):
                fail(line, 'unclosed flow list')
            inner = raw[1:-1].strip()
            if not inner:
                return []
            _, marks = scan(inner, line, flow_items=True)
            if any(c in '[]{}' for _, c in marks):
                fail(line, 'nested flow collections are not supported')
            cuts = [-1] + [i for i, c in marks if c == ','] + [len(inner)]
            parts = [inner[a + 1:b].strip() for a, b in zip(cuts, cuts[1:])]
            if not all(parts):
                fail(line, 'empty flow list item')
            return [scalar(part, line) for part in parts]
        if any(c in '&*' and (i == 0 or raw[i - 1].isspace()) for i, c in positions):
            fail(line, 'anchors and aliases are not supported')
        if raw == '-' or raw.startswith('- '):
            fail(line, 'nested sequence markers are not supported')
        if raw[0] in '|>':
            fail(line, 'multiline strings are not supported')
        if raw[0] in '!%@`?,{}[]' or raw in ('---', '...'):
            fail(line, 'unsupported YAML syntax')
        if any(c in '{}[]' or (c == ':' and (i + 1 == len(raw) or raw[i + 1].isspace())) for i, c in positions):
            fail(line, 'unsupported scalar or flow mapping')
        if raw in ('true', 'false'):
            return raw == 'true'
        if raw in ('null', '~'):
            return None
        if re.fullmatch(r'-?(0|[1-9][0-9]*)', raw):
            return int(raw)
        # Keep ambiguous YAML implicit scalars out of this deliberately small grammar.
        if re.match(r'^[+\-]?[0-9.]', raw) or raw.lower() in ('yes', 'no', 'on', 'off', 'true', 'false', 'null', '.inf', '.nan'):
            fail(line, 'unsupported scalar; quote this value as a string')
        return raw

    lines = []
    for number, raw in enumerate(text.removeprefix('\ufeff').splitlines(), 1):
        if '\t' in raw:
            fail(number, 'tabs are not supported')
        clean, _ = scan(raw, number)
        if clean.strip():
            indent = len(clean) - len(clean.lstrip(' '))
            if indent % 2:
                fail(number, 'indentation must use multiples of two spaces')
            lines.append((indent, clean.strip(), number))
    if not lines:
        return {}

    def pair(raw, line):
        _, marks = scan(raw, line)
        split = next((i for i, c in marks if c == ':' and (i + 1 == len(raw) or raw[i + 1].isspace())), None)
        if split is None:
            fail(line, 'expected a block mapping entry')
        key = scalar(raw[:split], line)
        if not isinstance(key, str) or not key or key == '<<':
            fail(line, 'mapping keys must be nonempty strings; merge keys are not supported')
        return key, raw[split + 1:].strip()

    def block(index, indent):
        sequence = lines[index][1] == '-' or lines[index][1].startswith('- ')
        result: Any = [] if sequence else {}
        while index < len(lines) and lines[index][0] == indent:
            _, raw, line = lines[index]
            is_item = raw == '-' or raw.startswith('- ')
            if is_item != sequence:
                fail(line, 'cannot mix block mapping and sequence')
            index += 1
            if sequence:
                rest = raw[1:].strip()
                _, marks = scan(rest, line)
                is_mapping = any(c == ':' and (i + 1 == len(rest) or rest[i + 1].isspace()) for i, c in marks)
                if is_mapping:
                    # A compact mapping begins two columns after the sequence marker.
                    lines.insert(index, (indent + 2, rest, line))
                    value, index = block(index, indent + 2)
                elif rest:
                    value = scalar(rest, line)
                elif index < len(lines) and lines[index][0] == indent + 2:
                    value, index = block(index, indent + 2)
                else:
                    value = None
                result.append(value)
            else:
                key, rest = pair(raw, line)
                if key in result:
                    fail(line, f'duplicate key: {key}')
                if rest:
                    value = scalar(rest, line)
                elif index < len(lines) and lines[index][0] == indent + 2:
                    value, index = block(index, indent + 2)
                else:
                    value = None
                result[key] = value
            if index < len(lines) and lines[index][0] > indent:
                fail(lines[index][2], 'unexpected indentation or multiline scalar')
        return result, index

    if lines[0][0] != 0:
        fail(lines[0][2], 'root must start at column one')
    value, end = block(0, 0)
    if end != len(lines):
        fail(lines[end][2], 'unexpected indentation')
    return value


ONTOLOGY = Path(__file__).parent / 'ontology' / 'core.yaml'


def load_ontology():
    ontology = load_yaml(ONTOLOGY.read_text(encoding='utf-8'))
    concepts = {c['name']: c for c in ontology['concepts']}
    if len(concepts) != len(ontology['concepts']):
        raise ValueError('Ontology: duplicate concept name')
    for alias, name in ontology['legacy_aliases']['types'].items():
        if name not in concepts:
            raise ValueError(f'Ontology: unknown type alias target: {alias} -> {name}')
    return ontology


def canonical_type(name, ontology):
    return ontology['legacy_aliases']['types'].get(name, name) if isinstance(name, str) else None


def type_warnings(data):
    """Keep accepted legacy type spellings visible without changing cards."""
    ontology = load_ontology()
    notices = []
    for card in data:
        original = card.get('type')
        name = canonical_type(original, ontology)
        if isinstance(original, str) and original != name:
            notices.append(f"{card.get('id')}: WARNING legacy type '{original}' -> use '{name}'")
    return notices


def save_card(path, meta, body):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    # JSON jest podzbiorem YAML; celowo nie implementujemy całego YAML.
    path.write_text('---\n' + json.dumps(meta, ensure_ascii=False, indent=2) + '\n---\n\n' + body.rstrip() + '\n', encoding='utf-8')


def load_card(path):
    text = path.read_text(encoding='utf-8')
    parts = text.split('---\n', 2)
    if len(parts) != 3 or parts[0]:
        raise ValueError(f'{path}: wymagany blok metadanych JSON między ---')
    meta = json.loads(parts[1])
    meta['_body'] = parts[2].strip()
    return meta


def model_folder(root, folder, emit_warning=True):
    legacy = LEGACY_FOLDERS[folder]
    paths = sorted(p for p in Path(root).iterdir()
                   if p.is_dir() and unicodedata.normalize('NFC', p.name) == legacy) if Path(root).is_dir() else []
    if len(paths) > 1:
        raise ValueError(f'Conflicting folders: multiple Unicode variants of legacy "{legacy}" (NFC/NFD); '
                         f'keep only one or rename it to "{folder}".')
    if paths:
        path = paths[0]
        if (Path(root) / folder).exists():
            raise ValueError(f'Conflicting folders: "{folder}" and legacy "{legacy}" both exist.')
        if emit_warning:
            warnings.warn(f'Legacy folder "{path.name}"; use "{folder}" instead.',
                          UserWarning, stacklevel=2)
        return path
    return Path(root) / folder


def unknown_folder_notices(root):
    known = set(FOLDERS) | set(LEGACY_FOLDERS.values()) | {'__pycache__'}
    return [f'Unknown model folder "{p.name}"; its contents are not loaded.'
            for p in sorted(Path(root).iterdir())
            if p.is_dir() and not p.name.startswith('.')
            and unicodedata.normalize('NFC', p.name) not in known] if Path(root).is_dir() else []


def model_file_locations(root):
    """Scenario results belong beside the scenario's models, not inside them."""
    root = Path(root).resolve()
    scenario = (root.name in {'model', 'before', 'after'}
                and (root.parent / 'PRZEBIEG.md').is_file())
    return MODEL_FILE_LOCATIONS + ((('..', 'result.json'),) if scenario else ())


def model_file_base(root, folder):
    return (Path(root) / folder if folder in ('', '..')
            else model_folder(root, folder, emit_warning=False))


def path_diagnostics(root):
    errors, notices = [], unknown_folder_notices(root)
    for folder in FOLDERS:
        try:
            path = model_folder(root, folder, emit_warning=False)
        except ValueError as error:
            errors.append(str(error))
            continue
        if not path.is_dir():
            errors.append(f'Missing folder: {folder}')
        elif path.name != folder:
            notices.append(f'Legacy folder "{path.name}"; use "{folder}" instead.')
    for folder, name in model_file_locations(root) + (('sources', 'verdicts.json'),):
        try:
            base = model_file_base(root, folder)
            path = file_path(base, name, emit_warning=False)
            if path.name != name:
                notices.append(f'Legacy file "{path.name}"; use "{name}" instead.')
        except ValueError as error:
            if str(error) not in errors:
                errors.append(str(error))
    return errors, notices


def cards(root):
    result = []
    for notice in unknown_folder_notices(root):
        warnings.warn(notice, UserWarning, stacklevel=2)
    for folder, name in model_file_locations(root):
        base = model_file_base(root, folder)
        file_path(base, name)
    for folder in FOLDERS:
        for p in sorted(model_folder(root, folder).rglob('*.md')):
            if p.name == 'index.md':
                continue
            c = load_card(p)
            c['_path'] = p.relative_to(root).as_posix()
            result.append(c)
    return result


def fingerprint(claim):
    """Treść, zakres i zależności są jedną wersją twierdzenia."""
    payload = {k: claim.get(k) for k in ('text', 'kind', 'scope', 'sources', 'limitations')}
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def file_path(folder, name, emit_warning=True):
    """Resolve a generated filename for reading without migrating user files."""
    path = Path(folder) / name
    legacy_name = LEGACY_FILES[name]
    legacy = Path(folder) / legacy_name
    if legacy.exists() or legacy.is_symlink():
        # The read-only external start-page builder still links to widok.html.
        # Only this exact relative link is a compatibility alias, not a second file.
        if (name == 'view.html' and legacy.is_symlink()
                and legacy.readlink() == Path(name) and path.is_file() and not path.is_symlink()):
            return path
        if path.exists() or path.is_symlink():
            raise ValueError(f'Conflicting files: "{name}" and legacy "{legacy_name}" both exist.')
        if emit_warning:
            warnings.warn(f'Legacy file "{legacy_name}"; use "{name}" instead.',
                          UserWarning, stacklevel=2)
        return legacy
    return path


def verdict_path(root, emit_warning=True):
    folder = model_folder(root, 'sources', emit_warning=emit_warning)
    return file_path(folder, 'verdicts.json', emit_warning=emit_warning)


def verdicts(root):
    p = verdict_path(root)
    return json.loads(p.read_text()) if p.exists() else {}


def confirmed(claim, records, now=None):
    v = records.get(claim['id'], {})
    required = ('source_locator', 'query', 'evidence', 'verifier', 'author', 'skeptic', 'checked_at', 'valid_until')
    if v.get('verdict') != 'potwierdzone u źródła' or v.get('fingerprint') != fingerprint(claim):
        return False
    if not all(isinstance(v.get(k), str) and v[k].strip() for k in required):
        return False
    if len({v['author'], v['verifier'], v['skeptic']}) != 3:
        return False
    try:
        checked = datetime.fromisoformat(v['checked_at'])
        until = datetime.fromisoformat(v['valid_until'])
        now = now or datetime.now(timezone.utc)
        if checked.tzinfo is None or until.tzinfo is None or not (checked <= now < until):
            return False
    except (ValueError, TypeError):
        return False
    return True


def concept_errors(card, byid):
    """Kontrola części concept wzoru, nie całego kontraktu metryki ani dowodu."""
    errors = []
    def fail(message):
        errors.append(f'{card.get("id")}: concept: {message}')
    def text(value):
        return isinstance(value, str) and bool(value.strip())
    def reference(value, key='card_id'):
        return (isinstance(value, dict) and text(value.get(key))
                and value[key] in card.get('sources', [])
                and byid.get(value[key], {}).get('type') in ('źródło', 'source')
                and text(value.get('selector')))
    present = [k for k in ('concept', 'semantic_mapping') if k in card]
    if len(present) > 1:
        fail('użyj jednego zapisu: concept albo semantic_mapping')
    template = None
    for alias in present:
        value = card[alias]
        if not isinstance(value, dict):
            fail(f'{alias} musi być obiektem'); continue
        if template is None:
            template = json.loads((Path(__file__).parent / 'templates/metric.json').read_text())['concept']
        for key, example in template.items():
            if key == 'conventions':
                continue
            if key not in value:
                fail(f'brak {key}')
            elif isinstance(example, dict):
                if not isinstance(value[key], dict) or not example.keys() <= value[key].keys():
                    fail(f'brak pól obiektu {key}')
        if value.get('metric_card_id') != card.get('id'):
            fail('metric_card_id różni się od id karty')
        identity = value if alias == 'semantic_mapping' else card
        if not text(identity.get('concept_id')):
            fail('brak concept_id')
        source = identity.get('source')
        if not reference(source):
            fail('brak źródła w sources lub selektora')
        if not isinstance(source, dict) or not text(source.get('version_or_digest')):
            fail('brak wersji lub odcisku źródła')
        status = value.get('source_status')
        if not isinstance(status, dict) or status.get('literal') not in ('agreed', 'demo', 'open'):
            fail('source_status.literal musi zachować agreed/demo/open')
        elif status.get('note') is not None and not isinstance(status['note'], str):
            fail('source_status.note musi być tekstem albo null')
        agreement = value.get('agreement_evidence')
        if not isinstance(agreement, dict) or not text(agreement.get('state')):
            fail('brak osobnego stanu akceptacji')
        elif agreement['state'] not in ('nie_sprawdzono', 'otwarte') and (
                not reference(agreement, 'source_id')
                or (isinstance(source, dict) and agreement.get('source_id') == source.get('card_id'))):
            fail('akceptacja wymaga osobnego źródła i selektora')
        mapping = value.get('mapping')
        if not isinstance(mapping, dict) or not text(mapping.get('definition')):
            fail('brak definicji')
        for key in ('evidence_level', 'data_origin'):
            if not text(value.get(key)):
                fail(f'brak {key}')
        review = value.get('review')
        if not isinstance(review, dict) or not text(review.get('verdict')):
            fail('brak werdyktu recenzji')
        elif review['verdict'] != 'otwarte' and not all(text(review.get(k)) for k in ('scope', 'report_ref')):
            fail('recenzja wymaga zakresu i odnośnika do raportu')
        imported_source = (isinstance(source, dict)
                           and byid.get(source.get('card_id'), {}).get('provenance') == 'import')
        if value.get('provenance') == 'import' or imported_source:
            if agreement != {'state': 'nie_sprawdzono', 'source_id': None, 'selector': None}:
                fail('szkic importu nie nadaje akceptacji')
            if not isinstance(source, dict) or not re.fullmatch(r'sha256:[0-9a-f]{64}', str(source.get('version_or_digest', ''))):
                fail('import wymaga SHA-256 pliku źródłowego')
    return errors


def taxonomy_errors(root, ontology):
    path = Path(root) / 'taxonomy.yaml'
    if not path.exists():
        return []
    try:
        document = load_yaml(path.read_text(encoding='utf-8'))
    except ValueError as exc:
        return [f'taxonomy.yaml: {exc}']
    schema = load_yaml((ONTOLOGY.parent / 'taxonomy.schema.yaml').read_text(encoding='utf-8'))
    if not isinstance(document, dict):
        return ['taxonomy: expected a block mapping']
    errors = [f'taxonomy: missing {key}' for key in schema['root_required'] if key not in document]
    def unknown_keys(record, fields, prefix):
        if isinstance(record, dict):
            errors.extend(prefix + f'unknown key: {key}' for key in record if key not in fields)
    unknown_keys(document, schema['root_fields'], 'taxonomy: ')
    def text(value):
        return isinstance(value, str) and bool(value.strip())
    if 'source_root' in document and not text(document['source_root']):
        errors.append('taxonomy: source_root must be a nonempty string')
    if 'notes' in document and (not isinstance(document['notes'], list) or not all(text(n) for n in document['notes'])):
        errors.append('taxonomy: notes must be a list of nonempty strings')
    for key in ('concept_scheme', 'language'):
        if not text(document.get(key)):
            errors.append(f'taxonomy: {key} must be a nonempty string')
    terms = document.get('terms')
    if not isinstance(terms, list) or not all(isinstance(t, dict) for t in terms):
        return errors + ['taxonomy: terms must be a list of records']
    ids = [term.get('id') for term in terms if text(term.get('id'))]
    if len(ids) != len(set(ids)):
        errors.append('taxonomy: duplicate term id')
    concepts = {c['name'] for c in ontology['concepts'] if c['layer'] == 'ontology'}
    for term in terms:
        prefix = f'taxonomy {term.get("id")}: '
        unknown_keys(term, schema['fields'], prefix)
        for key in ('definition', 'scope_note'):
            if key in term and not text(term[key]):
                errors.append(prefix + f'{key} must be a nonempty string')
        for key in schema['term_required']:
            if key not in term:
                errors.append(prefix + f'missing {key}')
        for key in ('id', 'prefLabel'):
            if not text(term.get(key)):
                errors.append(prefix + f'{key} must be a nonempty string')
        concept = term.get('maps_to')
        if not isinstance(concept, str) or concept not in concepts:
            errors.append(prefix + f'unknown ontology concept: {concept}')
        if term.get('status') not in schema['statuses']:
            errors.append(prefix + f'invalid status: {term.get("status")}')
        for key in ('altLabel', 'broader', 'narrower'):
            values = term.get(key)
            if not isinstance(values, list) or not all(text(v) for v in values):
                errors.append(prefix + f'{key} must be a list of nonempty strings')
            elif key != 'altLabel':
                for target in values:
                    if target not in ids:
                        errors.append(prefix + f'{key} references missing term: {target}')
        systems = term.get('system_terms')
        if isinstance(systems, list):
            for system in systems:
                unknown_keys(system, schema['system_term_fields'], f'taxonomy {term.get("id")} system_terms: ')
        if not isinstance(systems, list) or not all(isinstance(s, dict) and text(s.get('system')) and text(s.get('label')) for s in systems):
            errors.append(prefix + 'system_terms must contain system and label records')
        source = term.get('source')
        unknown_keys(source, schema['source_fields'], f'taxonomy {term.get("id")} source: ')
        if isinstance(source, dict):
            for key in ('revision', 'selector'):
                if key in source and not text(source[key]):
                    errors.append(prefix + f'source {key} must be a nonempty string')
        if not isinstance(source, dict) or not all(text(source.get(k)) for k in ('path', 'entry_id')):
            errors.append(prefix + 'source requires path and entry_id')
    return errors


def field_diagnostics(data, ontology=None):
    """Validate declared fields in knowledge and existing top-level metadata."""
    ontology = ontology if ontology is not None else load_ontology()
    concepts = {c['name']: c for c in ontology['concepts']}
    byid = {c.get('id'): c for c in data}
    errors, notices = [], []

    def check(value, rule, path):
        if value is None:
            if not rule['nullable']:
                errors.append(f'{path} is required and cannot be null')
            return
        kind = rule['type']
        if rule.get('legacy_type') == 'string' and isinstance(value, str):
            identifier, field = path.split(': ', 1)
            notices.append(f'{identifier}: WARNING {field} uses legacy string; use a record')
            return
        if kind in ontology['embedded_records']:
            if not isinstance(value, dict):
                errors.append(f'{path} must be a record of type {kind}')
                return
            fields = ontology['embedded_records'][kind]['fields']
            for key in value:
                if key not in fields:
                    errors.append(f'{path} unknown key: {key}')
            for key, child in fields.items():
                check(value.get(key), child, f'{path}.{key}')
            if kind == 'cause' and value.get('status') in ontology['rules']['cause']['sources_when']:
                if not isinstance(value.get('sources'), list) or not value['sources']:
                    errors.append(f'{path}.sources requires at least one source for status {value["status"]}')
            if kind == 'estimate':
                estimate_rule = ontology['rules']['estimate']
                lower, upper = estimate_rule['bounds']
                low, high = value.get(lower), value.get(upper)
                if low is not None or high is not None:
                    for key in estimate_rule['required_with_bounds']:
                        member = value.get(key)
                        if member is None or member == [] or (isinstance(member, str) and not member.strip()):
                            errors.append(f'{path}.{key} is required when an estimate bound is set')
                if (isinstance(low, (int, float)) and not isinstance(low, bool)
                        and isinstance(high, (int, float)) and not isinstance(high, bool) and low > high):
                    errors.append(f'{path}.{lower} must be <= {upper}')
        elif kind == 'string':
            choices = ontology['enums'][rule['enum_ref']] if 'enum_ref' in rule else rule.get('enum')
            if not isinstance(value, str):
                errors.append(f'{path} must be a string')
            elif rule.get('nonempty') and not value.strip():
                errors.append(f'{path} must be a nonempty string')
            elif choices is not None and value not in choices:
                errors.append(f'{path} must be one of: {", ".join(choices)}')
        elif kind == 'decimal':
            if type(value) not in (int, float) or (isinstance(value, float) and not math.isfinite(value)):
                errors.append(f'{path} must be a decimal')
        elif kind == 'date':
            try:
                if not isinstance(value, str) or not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', value):
                    raise ValueError
                datetime.strptime(value, '%Y-%m-%d')
            except ValueError:
                errors.append(f'{path} must be an ISO date (YYYY-MM-DD)')
        elif kind == 'source_reference_list':
            if not isinstance(value, list):
                errors.append(f'{path} must be a list of source card ids')
            else:
                for index, identifier in enumerate(value):
                    check(identifier, {'type': 'card_reference', 'target': 'source', 'nullable': False},
                          f'{path}[{index}]')
        elif kind == 'card_reference':
            target = byid.get(value) if isinstance(value, str) else None
            if target is None or canonical_type(target.get('type'), ontology) != rule['target']:
                errors.append(f'{path} must reference an existing {rule["target"]} card: {value}')
        else:
            errors.append(f'{path} has unsupported declared field type: {kind}')

    for card in data:
        concept = concepts.get(canonical_type(card.get('type'), ontology))
        if concept is None:
            continue
        knowledge = card.get('knowledge', {})
        if not isinstance(knowledge, dict):
            errors.append(f'{card.get("id")}: knowledge must be a record')
            knowledge = {}
        aliases = knowledge_aliases(card, ontology)
        used_aliases = sorted(name for name in knowledge if name in aliases)
        if used_aliases:
            mapping = ', '.join(f'{name} -> {aliases[name]}' for name in used_aliases)
            notices.append(f'{card.get("id")}: WARNING legacy aliases in knowledge: {mapping}; '
                           'migrate values to schema types')
        for name in used_aliases:
            legacy = knowledge[name]
            target = aliases[name]
            for container in (card, knowledge):
                current = field_value(container, target)
                if legacy is not None and legacy != '' and current is not None and current != '' and legacy != current:
                    errors.append(f'{card.get("id")}: conflicting legacy alias knowledge.{name} and {target}')
                    break
        for name in knowledge:
            if name not in concept['fields'] and name not in aliases:
                nearest = difflib.get_close_matches(name, concept['fields'], n=1, cutoff=0.8)
                hint = f'; did you mean {nearest[0]}?' if nearest else ''
                notices.append(f'{card.get("id")}: WARNING unknown domain field knowledge.{name}{hint}')
        for name, rule in concept['fields'].items():
            if name in card and name in knowledge and card[name] != knowledge[name]:
                errors.append(f'{card.get("id")}: conflicting {name} in card and knowledge')
            for container, prefix in ((card, ''), (knowledge, 'knowledge.')):
                if name in container:
                    check(container[name], rule, f'{card.get("id")}: {prefix}{name}')
        values = {**card, **knowledge}
        if concept['name'] == 'source':
            try:
                stated_text, processed_text = values.get('stated_at'), values.get('processed_at')
                if not isinstance(stated_text, str) or not isinstance(processed_text, str):
                    raise ValueError
                stated = datetime.strptime(stated_text, '%Y-%m-%d')
                processed = datetime.strptime(processed_text, '%Y-%m-%d')
            except (TypeError, ValueError):
                pass  # Missing dates are optional; malformed dates are reported above.
            else:
                if stated > processed:
                    errors.append(f'{card.get("id")}: stated_at must be <= processed_at')
        if concept['name'] == 'problem':
            value = values.get('value')
            annual = value.get('annual_value_lost') if isinstance(value, dict) else None
            if not isinstance(annual, dict) or not all(
                    type(annual.get(key)) in (int, float)
                    and (not isinstance(annual[key], float) or math.isfinite(annual[key]))
                    for key in ontology['rules']['estimate']['bounds']):
                notices.append(f'{card.get("id")}: WARNING missing value.annual_value_lost; money value remains unknown')
            rule = ontology['rules']['problem']
            if values.get('kind') in rule['unsolved_kinds'] and values.get('lifecycle') == rule['forbidden_lifecycle']:
                errors.append(f'{card.get("id")}: lifecycle {values["lifecycle"]} is not allowed for kind {values["kind"]}')
        if concept['name'] == 'project' and values.get('trial_status') in ontology['rules']['project']['complete_criteria_when']:
            criteria = values.get('acceptance_criteria')
            fields = ontology['rules']['project']['required_criteria']
            if not isinstance(criteria, dict) or not all(
                    isinstance(criteria.get(key), str) and criteria[key].strip() for key in fields):
                errors.append(f'{card.get("id")}: no criteria, no trial: {values["trial_status"]} '
                              'requires complete acceptance_criteria record')
        if concept['name'] == 'system':
            stage_owner = ontology['rules']['system']['stage_owner']
            owner = values.get('owner')
            owner = owner.strip().lower() if isinstance(owner, str) else owner
            if owner == stage_owner and not values.get('stage'):
                errors.append(f'{card.get("id")}: owner {stage_owner} requires stage')
            elif owner != stage_owner and values.get('stage') is not None:
                errors.append(f'{card.get("id")}: stage is only allowed when owner is {stage_owner}')
    return errors, notices


def source_root_errors(root, data):
    """Check portable locators without opening or expanding machine paths."""
    errors, roots = [], {}
    path = Path(root) / 'roots.yaml'
    if path.exists():
        try:
            roots = load_yaml(path.read_text(encoding='utf-8'))
            if not isinstance(roots, dict) or not roots or any(
                    not re.fullmatch(r'[a-z][a-z0-9_]*', name)
                    or not isinstance(base, str) or not base.strip()
                    for name, base in roots.items()):
                raise ValueError('expected a nonempty mapping of root names to nonempty base paths')
        except (ValueError, OSError) as exc:
            errors.append(f'roots.yaml: {exc}')
            roots = {}

    def machine_path(value):
        return isinstance(value, str) and (
            PurePosixPath(value.replace('\\', '/')).is_absolute() or value.startswith('~')
            or re.match(r'^[A-Za-z]:[\\/]|^\\\\', value) is not None
            or value.lower().startswith('file://'))

    def check(value, label, allow_suffix=False):
        if value is None:
            return
        if machine_path(value):
            errors.append(f'{label} must use a name from roots.yaml, not an absolute or ~ path')
            return
        name, separator, suffix = value.partition(':') if isinstance(value, str) else ('', '', '')
        if not re.fullmatch(r'[a-z][a-z0-9_]*', name) or (separator and not allow_suffix):
            errors.append(f'{label} must be a root name from roots.yaml')
        elif name not in roots:
            errors.append(f'{label} references undeclared root {name!r} in roots.yaml')
        elif separator and (not suffix.strip() or machine_path(suffix)):
            errors.append(f'{label} suffix must be a nonempty relative path')
        elif separator and '..' in PurePosixPath(suffix.replace('\\', '/')).parts:
            errors.append(f"{label} suffix must not contain '..' segments")

    for card in data:
        ref = card.get('local_ref')
        if isinstance(ref, dict):
            check(ref.get('root'), f'{card.get("id")}: local_ref.root')
            if machine_path(ref.get('path')):
                errors.append(f'{card.get("id")}: local_ref.path must be relative; use a name from roots.yaml for its base')
            if (ref.get('root') is not None and isinstance(ref.get('path'), str)
                    and '..' in PurePosixPath(ref['path'].replace('\\', '/')).parts):
                errors.append(f"{card.get('id')}: local_ref.path must not contain '..' segments with a named root")
        check(card.get('usage_chain_root'), f'{card.get("id")}: usage_chain_root', allow_suffix=True)
    taxonomy = Path(root) / 'taxonomy.yaml'
    if taxonomy.exists():
        try:
            document = load_yaml(taxonomy.read_text(encoding='utf-8'))
        except ValueError:
            pass  # taxonomy_errors reports malformed YAML.
        else:
            if isinstance(document, dict):
                check(document.get('source_root'), 'taxonomy: source_root', allow_suffix=True)
                terms = document.get('terms')
                for term in terms if isinstance(terms, list) else []:
                    ref = term.get('source') if isinstance(term, dict) else None
                    if not isinstance(ref, dict):
                        continue  # taxonomy_errors reports malformed terms/sources.
                    label = f'taxonomy {term.get("id")}: source.path'
                    if machine_path(ref.get('path')):
                        errors.append(f'{label} must be relative; use a name from roots.yaml for its base')
                    if (document.get('source_root') is not None and isinstance(ref.get('path'), str)
                            and '..' in PurePosixPath(ref['path'].replace('\\', '/')).parts):
                        errors.append(f"{label} must not contain '..' segments with a named root")

    def check_project_values(value, label):
        if isinstance(value, dict):
            for key, item in value.items():
                check_project_values(item, f'{label}.{key}')
        elif isinstance(value, list):
            for index, item in enumerate(value):
                check_project_values(item, f'{label}[{index}]')
        elif machine_path(value):
            errors.append(f'{label} must not be an absolute or ~ path; use a name from roots.yaml')

    for project_path in sorted(Path(root).rglob('*.projekt.json')):
        label = project_path.relative_to(root).as_posix()
        try:
            document = json.loads(project_path.read_text(encoding='utf-8'))
        except json.JSONDecodeError as exc:
            errors.append(f'{label}: invalid JSON: {exc.msg}')
        except (OSError, UnicodeError) as exc:
            errors.append(f'{label}: {exc}')
        else:
            check_project_values(document, f'{label}: $')
    return errors


def validate(root, data: list[dict] | None = None):
    root = Path(root)
    data = data if data is not None else cards(root)
    ontology = load_ontology()
    concept_names = {c['name'] for c in ontology['concepts']}
    errors = (relation_errors(data, ontology) + taxonomy_errors(root, ontology)
              + field_diagnostics(data, ontology)[0])
    # Work on copies: alias resolution must not migrate client files or caller data.
    data = [dict(c, type=canonical_type(c.get('type'), ontology)) for c in data]
    for card in data:
        if canonical_type(card.get('type'), ontology) not in concept_names:
            errors.append(f'{card.get("id")}: unknown ontology type: {card.get("type")}')
    errors.extend(path_diagnostics(root)[0])
    errors.extend(source_root_errors(root, data))
    ids = [c.get('id') for c in data]
    known = set(ids)
    if len(ids) != len(known):
        errors.append('Powtórzone identyfikatory kart')
    claim_ids = set()
    concept_ids = set()
    byid = {c.get('id'): c for c in data}
    for c in data:
        for k in ('id', 'type', 'title', 'state', 'summary', 'sources', 'links', 'claims'):
            if k not in c:
                errors.append(f'{c.get("id")}: brak {k}')
        if not re.fullmatch(r'[a-z0-9_-]+:[a-z0-9_-]+:[a-z0-9_-]+', c.get('id', '')):
            errors.append(f'Nieprawidłowy identyfikator: {c.get("id")}')
        if c.get('state') not in STATES:
            errors.append(f'{c.get("id")}: nieznany stan')
        if c.get('type') != 'source' and not c.get('sources'):
            errors.append(f'{c.get("id")}: brak pochodzenia')
        for s in c.get('sources', []):
            if s not in byid or byid[s].get('type') != 'source':
                errors.append(f'{c.get("id")}: brak źródła {s}')
        for link in c.get('links', []):
            if not link.get('relation') or link.get('target') not in known:
                errors.append(f'{c.get("id")}: zerwana lub nieopisana relacja {link}')
        for cl in c.get('claims', []):
            if not cl.get('id') or cl['id'] in claim_ids:
                errors.append('Brak albo duplikat identyfikatora twierdzenia')
            claim_ids.add(cl.get('id'))
            if not all(cl.get(k) for k in ('text', 'kind', 'scope', 'sources', 'limitations')):
                errors.append(f'{c.get("id")}: twierdzenie bez zakresu/pochodzenia/zastrzeżeń')
            for s in cl.get('sources', []):
                if s not in byid or byid[s].get('type') != 'source':
                    errors.append(f'{cl.get("id")}: nieznane źródło {s}')
        if c.get('type') == 'metric':
            errors.extend(concept_errors(c, byid))
            identity = c.get('semantic_mapping', c)
            concept_id = identity.get('concept_id') if isinstance(identity, dict) else None
            if isinstance(concept_id, str) and concept_id.strip():
                if concept_id in concept_ids:
                    errors.append(f'Powtórzone concept_id: {concept_id}')
                concept_ids.add(concept_id)
        if c.get('state') == 'potwierdzone u źródła':
            if not c.get('claims') or not all(confirmed(x, verdicts(root)) for x in c['claims']):
                errors.append(f'{c["id"]}: karta nie ma ważnego potwierdzenia')
        if c.get('type') == 'source':
            ref = c.get('local_ref', {})
            if not isinstance(ref, dict) or not ref.get('path') or not ref.get('selector'):
                errors.append(f'{c["id"]}: brak ścieżki/selektora źródła')
    return errors


def ontology_relations(ontology, include_legacy=False):
    """Flatten per-concept declarations without inventing cross-product pairs."""
    relations = {}
    declarations = [(c['name'], r) for c in ontology['concepts'] for r in c['relations']]
    if include_legacy:
        declarations += [(start, r) for r in ontology['legacy_compatibility']['relations'] for start in r['from_types']]
    concepts = {c['name'] for c in ontology['concepts']}
    for start, rule in declarations:
        for target in rule['target']:
            if start not in concepts or target not in concepts:
                raise ValueError(f'Ontology: unknown relation endpoint: {start} -> {target}')
            relations.setdefault(rule['name'], set()).add((start, target))
    return relations


def relation_diagnostics(data, ontology=None):
    """Keep historical exceptions visible without widening the base ontology."""
    ontology = ontology if ontology is not None else load_ontology()
    base = ontology_relations(ontology)
    compatible = ontology_relations(ontology, include_legacy=True)
    errors, warnings = [], []
    byid = {c.get('id'): c for c in data}
    legacy_aliases = ontology['legacy_compatibility']['aliases']
    aliases = {**ontology['legacy_aliases']['relations'], **legacy_aliases}
    for card in data:
        for link in card.get('links', []):
            original = link.get('relation')
            name = aliases.get(original, original) if isinstance(original, str) else None
            target = byid.get(link.get('target'))
            if original in ('supports', 'obsługuje'):
                errors.append(f'{card.get("id")}: obsługuje/supports removed: use uses from the process side')
            elif name not in compatible:
                errors.append(f'{card.get("id")}: unknown ontology relation: {original}')
            elif target is not None:
                pair = (canonical_type(card.get('type'), ontology), canonical_type(target.get('type'), ontology))
                detail = f'{pair[0]} -> {name} -> {pair[1]} (input: {original})'
                if pair not in compatible[name]:
                    if name == 'concerns_company' and pair == ('person', 'company'):
                        detail += "; use has_role_in for a person's role in a company"
                    errors.append(f'{card.get("id")}: disallowed ontology relation pair: {detail}')
                elif original in legacy_aliases or pair not in base.get(name, set()):
                    warnings.append(f'{card.get("id")}: WARNING legacy-compatibility pair: {detail}')
                elif original != name:
                    warnings.append(f'{card.get("id")}: WARNING legacy relation alias: {detail}')
    return errors, warnings


def relation_errors(data, ontology=None):
    return relation_diagnostics(data, ontology)[0]


def relation_warnings(data):
    """Alias and historical compatibility warnings; invalid links remain errors."""
    return relation_diagnostics(data)[1]


def field_value(values, path):
    """Read a schema path without interpreting legacy prose as a record."""
    for part in path.split('.'):
        if not isinstance(values, dict):
            return None
        values = values.get(part)
    return values


def knowledge_aliases(card, ontology):
    concept = canonical_type(card.get('type'), ontology)
    return ontology['legacy_aliases'].get('knowledge_fields', {}).get(concept, {})


def question_value_missing(value):
    """Treat blank text and recursively empty records as unanswered, not zero or false."""
    if value is None:
        return True
    if isinstance(value, str):
        return not value.strip()
    if isinstance(value, dict):
        return all(question_value_missing(item) for item in value.values())
    return isinstance(value, list) and not value


def question_value(card, path, ontology):
    """Schema fields may live at card level or under knowledge; aliases only under knowledge."""
    knowledge = card.get('knowledge', {})
    candidates = [field_value(knowledge, path), field_value(card, path)]
    candidates.extend(field_value(knowledge, old) for old, target in knowledge_aliases(card, ontology).items()
                      if target == path)
    return next((value for value in candidates if not question_value_missing(value)), None)


def questions(data, rules=None):
    rules = rules if rules is not None else json.loads(RULES.read_text())
    ontology = load_ontology()
    result = []
    for c in data:
        for r in rules:
            if canonical_type(c.get('type'), ontology) != canonical_type(r['type'], ontology):
                continue
            if any(question_value_missing(question_value(c, path, ontology))
                   for path in r.get('when_present', [])):
                continue
            field = r.get('question_field')
            if field:
                question = question_value(c, field, ontology)
                if isinstance(question, str) and question.strip():
                    result.append({'card': c['id'], 'title': c['title'], 'rule': r['id'],
                                   'missing': [], 'question_field': field,
                                   'question': question, 'purpose': r['purpose']})
                continue
            missing = []
            for path in r['missing_any']:
                value = question_value(c, path, ontology)
                allowed = r.get('satisfied_when', {}).get(path)
                satisfied = value in allowed if allowed is not None else not question_value_missing(value)
                if not satisfied:
                    missing.append(path)
            if missing:
                result.append({'card': c['id'], 'title': c['title'], 'rule': r['id'], 'missing': missing, 'question': r['question'], 'purpose': r['purpose']})
    return result


def graph(data):
    # To projekcja, nie drugie miejsce ręcznego wpisywania wiedzy.
    return {'nodes': [{k: c[k] for k in ('id', 'type', 'title', '_path')} for c in data],
            'edges': [{'source': c['id'], **l} for c in data for l in c.get('links', [])] +
                     [{'source': c['id'], 'relation': 'derived_from', 'target': s} for c in data for s in c.get('sources', [])]}


def nearby(data, identifier, depth=1):
    known = {c['id']: c for c in data}
    if identifier not in known:
        raise ValueError(f'Nieznana karta {identifier}')
    if not 0 <= depth <= 10:
        raise ValueError('Głębokość musi być od 0 do 10')
    edges = graph(data)['edges']
    seen, q = {identifier}, deque([(identifier, 0)])
    while q:
        node, distance = q.popleft()
        if distance == depth:
            continue
        for e in edges:
            target = e['target'] if e['source'] == node else e['source'] if e['target'] == node else None
            if target and target not in seen:
                seen.add(target)
                q.append((target, distance + 1))
    return [known[k] for k in sorted(seen)]


def render(root, output, mode='review'):
    root, output = Path(root), Path(output)
    data = cards(root)
    errors = validate(root, data)
    if errors:
        raise ValueError('\n'.join(errors))
    from visualization import overview, STYLE
    records = verdicts(root)
    claims = [cl for c in data for cl in c['claims']]
    # Pełny widok zawiera również opisowe metadane i relacje. Nie udajemy,
    # że potwierdzenie samych zdań potwierdza je automatycznie.
    if mode == 'verified':
        raise ValueError('Widok potwierdzony jest celowo zablokowany w szkicu: brak walidacji wszystkich metadanych i relacji. Użyj review. Żaden import nie jest nowym potwierdzeniem.')
    byid = {c['id']: c for c in data}
    ask = questions(data)
    esc = lambda x: html.escape(str(x), quote=True)
    def link(identifier):
        return f'<a href="#{esc(identifier)}">{esc(byid[identifier]["title"])}</a>'
    def detail(c):
        clhtml = ''
        for cl in c['claims']:
            status = 'Independent review recorded; inspect its evidence.' if confirmed(cl, records) else 'Unconfirmed in this draft.'
            clhtml += f'<li><strong>{esc(cl["kind"])}</strong>: {esc(cl["text"])}<br><small>{esc(status)} Scope: {esc(cl["scope"])} Limitations: {esc(cl["limitations"])}<br>Sources: {", ".join(link(s) for s in cl["sources"])}<br>Identifier: {esc(cl["id"])}</small></li>'
        rels = ''.join(f'<li>{esc(l["relation"])} → {link(l["target"])}</li>' for l in c['links'])
        qs = ''.join(f'<li>{esc(q["question"])} <small>({esc(q["purpose"])})</small></li>' for q in ask if q['card'] == c['id'])
        ref = c.get('local_ref', {})
        locator = '/'.join(str(ref[k]) for k in ('root', 'path') if ref.get(k))
        refhtml = f'<p>Local source, not sent to the network: <code>{esc(locator)}</code><br>Selector: <code>{esc(ref.get("selector", ""))}</code><br>{esc(c.get("access_note", ""))}</p>' if ref else ''
        extra = ''.join(f'<p><strong>{esc(k)}:</strong> {esc(v)}</p>' for k, v in c.get('knowledge', {}).items() if v)
        return f'<details id="{esc(c["id"])}"><summary>{esc(c["title"])} <span>{esc(c["state"])}</span></summary><div class="inside"><p>{esc(c["summary"])}</p>{refhtml}<details><summary>Claims, evidence and limitations</summary><ul>{clhtml or "<li>No claims about the company. This card organizes the work.</li>"}</ul><p>Provenance: {", ".join(link(s) for s in c["sources"])}</p><pre>{esc(c["_body"])}</pre></details><details><summary>Relationships and open questions</summary><ul>{rels}</ul>{extra}<ul>{qs}</ul></details></div></details>'
    sections = []
    displayed = set()
    ontology = load_ontology()
    for title, types in [('Problem cards', {'problem'}), ('Possible changes', {'solution'}), ('Company model', {'company', 'system', 'process', 'service', 'person', 'metric', 'building'}), ('Projects and trial scope', {'project'}), ('Sources and provenance', {'source'})]:
        selected = [c for c in data if canonical_type(c['type'], ontology) in types]
        displayed.update(c['id'] for c in selected)
        sections.append('<section><h2>' + title + '</h2>' + ''.join(detail(c) for c in selected) + '</section>')
    remaining = [c for c in data if c['id'] not in displayed]
    if remaining:
        sections.append('<section><h2>Other cards</h2>' + ''.join(detail(c) for c in remaining) + '</section>')
    header, overview_html = overview(data, graph(data), ontology)
    page = '''<!doctype html><html lang="pl"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'none'; img-src 'none'; base-uri 'none'; form-action 'none'"><title>FDE Framework - client review</title><style>
    :root{font-family:system-ui,sans-serif;color:#192b35;background:#f2f5f1;line-height:1.55}body{max-width:1060px;margin:auto;padding:24px}header{padding:28px;background:#173f3b;color:#fff;border-radius:18px}h1{font-size:clamp(28px,5vw,45px);line-height:1.15;margin:0 0 16px}.warning{border-left:5px solid #ad6c13;background:#fff1d6;padding:16px;margin:20px 0}.flow{display:flex;flex-wrap:wrap;gap:8px;margin:18px 0}.flow b{background:white;border:1px solid #ced8d1;border-radius:9px;padding:10px}section{margin:26px 0}details{background:white;border:1px solid #cad5cf;border-radius:10px;margin:10px 0}summary{padding:15px;cursor:pointer;font-weight:650}summary span{display:block;font-size:12px;color:#765623;font-weight:400}.inside{padding:0 18px 16px}.inside details{background:#f8faf7}a{color:#14574d}pre,code{white-space:pre-wrap;overflow-wrap:anywhere;font-size:12px}small{color:#52616a}li{margin:12px 0}input{width:100%;box-sizing:border-box;padding:13px;border:1px solid #98aaa0;border-radius:8px;font:inherit}a:focus-visible,summary:focus-visible,input:focus-visible{outline:3px solid #ad6c13;outline-offset:3px}footer{font-size:13px;margin:30px 0}.counts{margin-top:16px}details:target{border:3px solid #ad6c13}
    __VIEW_STYLE__</style>__HEADER__<div class="warning"><strong>Working model, not a confirmed diagnosis.</strong><br>Check evidence, scope and dates in the source cards. Titles, descriptions and relationships remain provisional.</div>__OVERVIEW__<label for="search">Find a card or question</label><input id="search" type="search" placeholder="Search the model"><p class="counts">__COUNTS__</p>__SECTIONS__<footer>Offline view. No external libraries, fonts or network requests. Graph and value cards are projections of the same model; no estimates are invented.</footer><script>
    const all=[...document.querySelectorAll('section>details')];document.querySelector('#search').addEventListener('input',e=>{const q=e.target.value.toLocaleLowerCase('pl');all.forEach(d=>{d.hidden=!d.textContent.toLocaleLowerCase('pl').includes(q)})});function reveal(){const el=document.getElementById(decodeURIComponent(location.hash.slice(1)));if(el){el.hidden=false;el.open=true;el.scrollIntoView()}}addEventListener('hashchange',reveal);reveal();
    </script></html>'''
    page = page.replace('__VIEW_STYLE__', STYLE).replace('__HEADER__', header).replace('__OVERVIEW__', overview_html)
    page = page.replace('__COUNTS__', f'{len(data)} cards · {len(claims)} claims · {len(ask)} open questions.').replace('__SECTIONS__', ''.join(sections))
    page = page.replace('—', '-').replace('–', '-')
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(page, encoding='utf-8')
    return {'cards': len(data), 'claims': len(claims), 'questions': len(ask), 'output': str(output)}


def init_client(root, slug, name):
    if not re.fullmatch(r'[a-z0-9_-]+', slug):
        raise ValueError('Identyfikator klienta: małe litery ASCII, cyfry, _ i -')
    root = Path(root)
    if root.exists() and any(root.iterdir()):
        raise ValueError('Odmowa nadpisania niepustego katalogu klienta')
    for f in FOLDERS:
        (root / f).mkdir(parents=True, exist_ok=True)
        (root / f / 'index.md').write_text(f'# {f.capitalize()}\n\nTu jeszcze nie ma ustaleń. Brak wiedzy nie jest faktem.\n')
    source_id = f'{slug}:zrodlo:start'
    save_card(root / 'sources' / 'start.md', {
        'id': source_id, 'type': 'source', 'title': 'Punkt startu', 'state': 'otwarte',
        'summary': 'Nie zebrano jeszcze źródeł o firmie.', 'sources': [], 'links': [], 'claims': [],
        'local_ref': {'path': 'CARD.md', 'selector': 'Zakres'},
        'access_note': 'To karta organizacji pracy, nie dowód o firmie.',
        'kind': None, 'speaker_role': None, 'stated_at': None, 'processed_at': None, 'reliability': None,
    }, 'Do uzupełnienia po pierwszej rozmowie lub researchu publicznym.')
    save_card(root / 'company' / 'company.md', {'id': f'{slug}:firma:glowna', 'type': 'company', 'title': name, 'state': 'otwarte', 'summary': 'Nie wiemy jeszcze, jak firma zarabia ani jaki problem badamy.', 'sources': [source_id], 'links': [], 'claims': [], 'knowledge': {'business_model': None, 'scope': None}}, 'Nie uzupełniaj domysłów faktami. Zacznij od źródła, zakresu i rozmówcy.')
    (root / 'CARD.md').write_text(f'# {name} - karta projektu\n\nFirma: jeszcze nieustalone.\n\n## Zakres\nTo agree with the human steward.\n\nTeraz: pierwsza rozmowa i inwentarz źródeł.\n\nDalej: company/company.md, sources/start.md.\n', encoding='utf-8')
    (root / 'sources' / 'verdicts.json').write_text('{}\n')
    (root / 'roots.yaml').write_text(
        '# This is the only machine-specific file; edit it after cloning.\n'
        'client_repo: "~/Documents/client-repository"\n', encoding='utf-8')


# Celowo mały podzbiór TS, bez eval, importów modułów i uruchamiania kodu.
# Detailed scope and omitted fields: STRUCTURE.md, Definition import.
TS_TOKEN = re.compile(r"//[^\n]*|/\*[\s\S]*?\*/|'(?:\\.|[^'\\])*'|\"(?:\\.|[^\"\\])*\"|`(?:\\.|[^`\\])*`")


def ts_mask(text, comments_only=False):
    def mask(match):
        token = match.group()
        if comments_only and not token.startswith(('/',)):
            return token
        return ''.join('\n' if c == '\n' else ' ' for c in token)
    return TS_TOKEN.sub(mask, text)


def ts_parts(text):
    """Podział po przecinkach wyłącznie na poziomie zerowym."""
    masked, stack, start, parts = ts_mask(text), [], 0, []
    for i, char in enumerate(masked):
        if char in '([{':
            stack.append(char)
        elif char in ')]}':
            if not stack or stack.pop() != {')': '(', ']': '[', '}': '{'}[char]:
                raise ValueError('niezrównoważony zapis TS')
        elif char == ',' and not stack:
            parts.append((text[start:i].strip(), start)); start = i + 1
    if stack:
        raise ValueError('niezrównoważony zapis TS')
    if text[start:].strip():
        parts.append((text[start:].strip(), start))
    return parts


def ts_string(raw, constants):
    raw = raw.strip()
    if raw in constants:
        return constants[raw]
    if not TS_TOKEN.fullmatch(raw) or raw[0] not in "'\"`":
        raise ValueError('pole tekstowe poza podzbiorem TS')
    inner = raw[1:-1]
    escapes = {'n': '\n', 'r': '\r', 't': '\t', '\\': '\\', "'": "'", '"': '"', '`': '`'}
    def unescape(match):
        if match.group(1) not in escapes:
            raise ValueError('nieobsługiwana sekwencja ucieczki TS')
        return escapes[match.group(1)]
    if raw[0] != '`':
        return re.sub(r'\\(.)', unescape, inner)
    escapes['$'] = '$'
    result, start = [], 0
    # Sekwencje ucieczki zużywamy przed interpolacją, również \\${...}.
    for match in re.finditer(r'\\(.)|\$\{([^}]*)\}|\$\{', inner):
        result.append(inner[start:match.start()])
        if match.group(1) is not None:
            result.append(unescape(match))
        else:
            name = match.group(2)
            if name is None:
                raise ValueError('złożona interpolacja TS')
            if name not in constants or not re.fullmatch(r'[A-Za-z_][A-Za-z_0-9]*', name):
                raise ValueError('interpolacja spoza lokalnych stałych tekstowych')
            result.append(constants[name])
        start = match.end()
    result.append(inner[start:])
    return ''.join(result)


def read_concept_entries(path):
    raw = path.read_bytes()
    text = ts_mask(raw.decode('utf-8'), comments_only=True)
    masked = ts_mask(text)
    arrays = list(re.finditer(r'(?m)^(?:export\s+)?const\s+\w+\s*:\s*Entry\[\]\s*=\s*\[', masked))
    if len(arrays) != 1:
        raise ValueError('Wskaż plik z jedną jawną tablicą const NAME: Entry[] = [...]')
    declaration = arrays[0]
    start = declaration.end()
    depth, end = 1, None
    for i in range(start, len(masked)):
        if masked[i] == '[': depth += 1
        if masked[i] == ']': depth -= 1
        if depth == 0:
            end = i; break
    if end is None or not re.match(r'\s*;', masked[end + 1:]):
        raise ValueError('Tablica musi kończyć się ]; bez przekształceń')
    constants = {}
    # Tylko samodzielne lokalne literały przed tablicą, nie importy ani aliasy.
    for match in re.finditer(r'(?m)^const\s+(\w+)\s*=\s*([^\n]+);\s*$', text[:declaration.start()]):
        if not masked[match.start():].startswith('const '):
            continue  # Deklaracja napisana wewnątrz tekstu nie jest stałą TS.
        try:
            constants[match[1]] = ts_string(match[2], {})
        except ValueError:
            pass
    entries, skipped = [], []
    for index, (part, offset) in enumerate(ts_parts(text[start:end]), 1):
        values, label = {}, None
        selector = f'Entry[] wpis {index}; linia {text.count(chr(10), 0, start + offset) + 1}; lokalne stałe przed tablicą'
        try:
            if not part.startswith('{') or not part.endswith('}'):
                raise ValueError('wpis nie jest jawnym obiektem')
            for member, _ in ts_parts(part[1:-1]):
                match = re.fullmatch(r'\s*([A-Za-z_][A-Za-z_0-9]*)\s*:\s*([\s\S]+)', member)
                if not match or match[1] in values:
                    raise ValueError('spread, metoda lub powtórzone pole')
                values[match[1]] = match[2]
            label = ts_string(values.get('status', ''), constants)
            if label not in ('agreed', 'demo', 'open'):
                raise ValueError('nieznana etykieta źródłowa')
            if ts_string(values.get('section', ''), constants) != 'measures':
                raise ValueError('sekcja inna niż measures')
            entry = {k: ts_string(values.get(k, ''), constants) for k in ('id', 'term', 'summary')}
            if not re.fullmatch(r'[a-z0-9_-]+', entry['id']) or not all(v.strip() for v in entry.values()):
                raise ValueError('brak id, nazwy lub definicji; id nie jest bezpiecznym identyfikatorem')
            entry.update(status=label, statusNote=ts_string(values['statusNote'], constants) if 'statusNote' in values else None, selector=selector)
            entries.append(entry)
        except ValueError as exc:
            skipped.append({'selector': selector, 'source_status': label, 'reason': str(exc)})
    ids = [entry['id'] for entry in entries]
    if len(ids) != len(set(ids)):
        raise ValueError('Powtórzone id wpisów; odmowa niejednoznacznego importu')
    return entries, skipped, 'sha256:' + hashlib.sha256(raw).hexdigest()


def import_concepts(source, model, write=False):
    source, model = Path(source).expanduser().resolve(), Path(model).resolve()
    if source.is_dir():
        candidates = sorted(p for p in source.glob('*.ts') if not p.name.endswith('.test.ts') and p.name not in ('index.ts', 'types.ts'))
        if len(candidates) != 1:
            raise ValueError('Katalog musi zawierać jeden plik słownika TS; wskaż konkretny plik')
        source = candidates[0]
    data = cards(model)
    errors = validate(model, data)
    if errors:
        raise ValueError('Niepoprawny model: ' + '; '.join(errors))
    ontology = load_ontology()
    namespaces = {c['id'].split(':')[0] for c in data
                  if canonical_type(c['type'], ontology) == 'company'}
    if len(namespaces) != 1:
        raise ValueError('Model musi wskazywać jednego klienta przez kartę firmy')
    slug = namespaces.pop()
    entries, skipped, digest = read_concept_entries(source)
    token = digest.removeprefix('sha256:')[:12]
    source_id = f'{slug}:zrodlo:import-{token}'
    source_card = {'id': source_id, 'type': 'source', 'title': 'Słownik definicji: import',
                   'state': 'otwarte', 'summary': 'Statyczny odczyt deklaracji, nie akceptacja ani wykonanie.',
                   'sources': [], 'links': [], 'claims': [],
                   'local_ref': {'path': Path(relpath(source, model)).as_posix(),
                                 'selector': 'tablica Entry[] i lokalne stałe tekstowe przed nią'},
                   'version_or_digest': digest, 'provenance': 'import'}
    drafts = []
    for entry in entries:
        identifier = f'{slug}:metryka:import-{token}-{entry["id"]}'
        concept = {'metric_card_id': identifier, 'source_status': {'literal': entry['status'], 'note': entry['statusNote']},
                   'agreement_evidence': {'state': 'nie_sprawdzono', 'source_id': None, 'selector': None},
                   'evidence_level': 'deklaracja_slownika', 'data_origin': 'nie_sprawdzono', 'provenance': 'import',
                   'mapping': {'entity': None, 'field': None, 'definition': entry['summary'], 'execution_ref': None},
                   'review': {'verdict': 'otwarte', 'scope': None, 'report_ref': None}}
        drafts.append({'id': identifier, 'type': 'metric', 'title': entry['term'], 'state': 'otwarte',
                       'summary': entry['summary'], 'sources': [source_id], 'links': [], 'claims': [],
                       'concept_id': f'{slug}:pojecie:{entry["id"]}', 'concept': concept,
                       'source': {'card_id': source_id, 'selector': entry['selector'], 'version_or_digest': digest},
                       'knowledge': {'next_question': 'Kto akceptuje tę definicję i gdzie jest zapis decyzji?'}})
    errors = validate(model, data + ([source_card] + drafts if drafts else []))
    if errors:
        raise ValueError('Niepoprawny szkic importu: ' + '; '.join(errors))
    labels = {label: sum(c['concept']['source_status']['literal'] == label for c in drafts) for label in ('agreed', 'demo', 'open')}
    written = []
    if write and drafts:
        targets = [(model_folder(model, 'sources') / f'import-{token}.md', source_card)] + [
            (model_folder(model, 'company') / (card['id'].split(':')[-1] + '.md'), card) for card in drafts]
        for path, _ in targets:
            if path.exists() or path.is_symlink() or path.parent.resolve().parent != model:
                raise ValueError(f'Odmowa nadpisania lub zapisu przez dowiązanie: {path}')
        try:
            for path, card in targets:
                # Tryb x chroni również przed kolizją powstałą po preflight.
                with path.open('x', encoding='utf-8') as stream:
                    written.append(path)
                    stream.write('---\n' + json.dumps(card, ensure_ascii=False, indent=2)
                                 + '\n---\n\nSzkic importu deklaracji. Wymaga ręcznej recenzji i akceptacji.\n')
        except OSError:
            for path in written:
                path.unlink()
            raise
    return {'recognized': len(drafts), 'skipped': len(skipped), 'labels': labels,
            'skipped_entries': skipped, 'written': len(written), 'source': source_card, 'drafts': drafts}


def main(argv=None):
    p = argparse.ArgumentParser(description="FDE Framework: validate client models and build offline views.")
    p.add_argument('--client', type=Path, default=Path.cwd())
    sub = p.add_subparsers(dest='command', required=True)
    sub.add_parser('check')
    sub.add_parser('ontology', help='Print concepts, base relation pairs, legacy compatibility and draft Ossie mapping hints')
    sub.add_parser('questions')
    sub.add_parser('graph')
    s = sub.add_parser('search'); s.add_argument('text')
    n = sub.add_parser('neighbors'); n.add_argument('id'); n.add_argument('--depth', type=int, default=1)
    b = sub.add_parser('build'); b.add_argument('--output', type=Path); b.add_argument('--mode', choices=['review', 'verified'], default='review')
    i = sub.add_parser('init'); i.add_argument('--slug', required=True); i.add_argument('--name', required=True)
    imp = sub.add_parser('import-concepts', help='Szkice concept z podzbioru TS; domyślnie tylko podgląd')
    imp.add_argument('source', type=Path); imp.add_argument('model', type=Path)
    imp.add_argument('--write', action='store_true', help='Zapis nowych kart, nigdy nadpisanie')
    a = p.parse_args(argv)
    try:
        if a.command == 'ontology':
            out = load_ontology()
            out['relations'] = {name: [list(pair) for pair in sorted(pairs)]
                                for name, pairs in sorted(ontology_relations(out).items())}
        elif a.command == 'import-concepts':
            out = import_concepts(a.source, a.model, a.write)
        elif a.command == 'init':
            init_client(a.client, a.slug, a.name); out = {'created': str(a.client)}
        elif a.command == 'check':
            data = cards(a.client)
            errors = validate(a.client, data)
            out = {'ok': not errors, 'cards': len(data),
                   'claims': sum(len(c.get('claims', [])) for c in data),
                   'questions': len(questions(data)), 'errors': errors,
                   'warnings': (path_diagnostics(a.client)[1] + type_warnings(data) + relation_warnings(data)
                                + field_diagnostics(data)[1])}
            print(json.dumps(out, ensure_ascii=False, indent=2)); return int(bool(errors))
        elif a.command == 'build':
            out = render(a.client, a.output or file_path(a.client, 'view.html', emit_warning=False), a.mode)
        else:
            data = cards(a.client)
            errors = validate(a.client, data)
            if errors:
                raise ValueError('\n'.join(errors))
            if a.command == 'graph': out = graph(data)
            elif a.command == 'questions': out = questions(data)
            elif a.command == 'neighbors': out = nearby(data, a.id, a.depth)
            elif a.command == 'search': out = [c for c in data if a.text.casefold() in json.dumps(c, ensure_ascii=False).casefold()]
        print(json.dumps(out, ensure_ascii=False, indent=2)); return 0
    except (ValueError, KeyError, OSError, TypeError) as e:
        print(str(e), file=sys.stderr); return 1


if __name__ == '__main__':
    raise SystemExit(main())
