import re
from datetime import date

from ..enums import TYPES
from .base import Node


SOURCE_KINDS = {'interview', 'fde_note', 'document', 'data'}
SOURCE_CONTENT = {'body', 'provenance', 'date', 'kind', 'consent'}


def normalize_quote(text):
    text = re.sub(r'[„”“"«»]', '"', text).replace('’', "'").replace('–', '-').replace('—', '-')
    return ' '.join(text.replace('|', ' ').split()).casefold()


def quote_found(body, quote):
    return (isinstance(body, str) and isinstance(quote, str)
            and bool(normalize_quote(quote)) and normalize_quote(quote) in normalize_quote(body))


class SourceNode(Node):
    type = TYPES.SOURCE
    fixed_type = True

    @classmethod
    def validate_properties(cls, properties):
        errors = super().validate_properties(properties)
        if not isinstance(properties.get('kind'), str) or properties['kind'] not in SOURCE_KINDS:
            errors.append('source kind must be interview, fde_note, document or data')
        for key in ('body', 'provenance'):
            if not isinstance(properties.get(key), str) or not properties[key].strip():
                errors.append(f'source {key} must be a nonempty string')
        try:
            value = properties.get('date')
            if not isinstance(value, str) or date.fromisoformat(value).isoformat() != value:
                raise ValueError()
        except (ValueError, TypeError):
            errors.append('source date must be YYYY-MM-DD')
        if properties.get('kind') == 'interview' and properties.get('consent') is not True:
            errors.append('interview consent must be true')
        return errors

    @classmethod
    def integrity_errors(cls, properties, facts):
        return []

    def matches_quote(self, quote):
        return quote_found(self.properties.get('body'), quote)

    def validate_evidence(self, quote):
        if not self.matches_quote(quote):
            raise ValueError('Evidence needs an existing source and a quote found in its body')
        errors = self.validate_properties(self.properties)
        if errors:
            raise ValueError('; '.join(errors))

    def content_changed(self, properties):
        return any(properties.get(key) != self.properties.get(key) for key in SOURCE_CONTENT)

    def validate_content_change(self, properties, *, cited):
        if cited and self.content_changed(properties):
            raise ValueError('Cited source content and provenance are immutable')

    @staticmethod
    def _creation_evidence(source, quote):
        if source is not None or quote is not None:
            raise ValueError('Sources cannot cite other nodes')


class CitationRelation:
    @staticmethod
    def valid_endpoints(relation, starts, ends):
        return TYPES.SOURCE not in starts and TYPES.SOURCE in ends

    @staticmethod
    def evidence_id(target, source_id, quote, first_hand):
        if source_id is not None or first_hand:
            raise ValueError('Citation evidence is its target; first_hand belongs to domain links')
        return target

    @classmethod
    def errors(cls, row):
        errors = []
        if not cls.valid_endpoints(row['relation'], row['start'], row['end']):
            errors.append('invalid SOURCED_FROM endpoints')
        quote = row['properties'].get('quote')
        if not quote_found(row['body'], quote):
            errors.append(f'quote not found in {row["target"]}: {str(quote)[:60]!r}')
        return errors


def validate_evidence(source, quote):
    if not isinstance(source, SourceNode):
        raise ValueError('Evidence needs an existing source and a quote found in its body')
    source.validate_evidence(quote)


