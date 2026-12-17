"""Question files (questions/*.md): read them as a list, change one thing, keep every other line as it was.

A file named <date>-<who>.md belongs to a conversation on that day. Without a date it belongs to the
next conversation whose day is not set; workspace.visit_files treats it as pending until it gets a date
(`set_date`) or all its questions are answered.
"""
import hashlib
import re
from datetime import date

from tools import workspace
from tools.live.analysis_common import ApiError

NAME_RE = re.compile(r'^[\w][\w .-]{0,100}\.md$')
DATED_RE = re.compile(r'^(\d{4}-\d{2}-\d{2})-?')
FIELD_RE = re.compile(r'^(\s*-\s*)(?:\*\*)?([^:*\n]{2,40}?)(?:\*\*)?:(?:\*\*)?\s*(.*)$')
TITLE_RE = re.compile(r'^(# .*?)(?:\s+[—–-]\s+(.*?))?\s*$')
NUMBER_RE = re.compile(r'^(###\s+)(\d+)\.\s*')
PARTS = {'deepen': ('deepen', 'pogłęb'), 'widen': ('widen', 'poszerz'), 'documents': ('documents', 'dokument')}
HEADINGS = {'deepen': '## Deepen', 'widen': '## Widen', 'documents': '## Ask for documents'}
FIELDS = ('if vague', 'closes when', 'gap', 'why it matters', 'technique', 'status')
NO_DATE = {'pl': 'data nieustalona', 'en': 'no date yet'}


def rev(text):
    return hashlib.sha1(text.encode()).hexdigest()[:10]


def split(text):
    """The file as blocks of lines; each block after the first starts with a `##` or `###` heading."""
    blocks = [[]]
    for line in text.splitlines(keepends=True):
        if re.match(r'^###?\s', line):
            blocks.append([])
        blocks[-1].append(line)
    return blocks


def part_of(heading):
    low = heading.lower()
    return next((key for key, words in PARTS.items() if any(w in low for w in words)), None)


def parse(text):
    """Title, goal, questions (id = block number) and the documents to ask for."""
    out, part = {'title': '', 'who': '', 'goal': '', 'questions': [], 'documents': []}, None
    for i, block in enumerate(split(text)):
        head = block[0].strip() if block else ''
        if i == 0:
            for line in block:
                if line.startswith('# '):
                    out['title'], out['who'] = line[2:].strip(), TITLE_RE.match(line).group(2) or ''
                elif re.match(r'^(goal|cel)\b[^:]*:', line, re.I):
                    out['goal'] = line.split(':', 1)[1].strip()
        elif head.startswith('### '):
            fields = {m.group(2).strip().lower(): m.group(3).strip() for line in block[1:] if (m := FIELD_RE.match(line))}
            out['questions'].append({
                'id': i, 'part': part, 'text': re.sub(r'^###\s+(?:\d+\.\s*)?', '', head), 'fields': fields,
                'closed': workspace.open_questions(''.join(block)) == 0})
        else:
            part = part_of(head)
            if part == 'documents':
                out['documents'] = [line.strip()[2:].strip() for line in block[1:] if line.strip().startswith('- ')]
    return out


def _clean(value, limit=1000):
    return re.sub(r'\s+', ' ', str(value or '')).strip()[:limit]


def _question_block(text, fields):
    lines = [f'### {text}\n']
    lines += [f'- {key}: {_clean(fields[key])}\n' for key in FIELDS if _clean(fields.get(key))]
    return lines + ['\n']


def _renumber(blocks):
    n = 0
    for block in blocks:
        if block and block[0].startswith('### '):
            n += 1
            block[0] = re.sub(r'^###\s+(?:\d+\.\s*)?', f'### {n}. ', block[0])


def _part_end(blocks, part):
    """Index after the last block of a part; the part is created before the documents when missing."""
    start = next((i for i, b in enumerate(blocks) if b and b[0].startswith('## ') and part_of(b[0]) == part), None)
    if start is None:
        docs = next((i for i, b in enumerate(blocks) if b and b[0].startswith('## ') and part_of(b[0]) == 'documents'), len(blocks))
        start = docs if part != 'documents' else len(blocks)
        if blocks[start - 1] and not blocks[start - 1][-1].endswith('\n'):
            blocks[start - 1][-1] += '\n'
        blocks.insert(start, [HEADINGS[part] + '\n', '\n'])
    end = start + 1
    while end < len(blocks) and blocks[end][0].startswith('### '):
        end += 1
    return end


def apply(text, ops):
    """Apply operations to one version of a file; ids are those of `parse` for this very text."""
    if not isinstance(ops, list) or not ops:
        raise ApiError(400, 'ops', 'Give a list of changes.')
    blocks = split(text)
    by_id = dict(enumerate(blocks))

    def block(op):
        found = by_id.get(op.get('id')) if isinstance(op.get('id'), int) else None
        if not found or not found[0].startswith('### ') or not any(found is b for b in blocks):
            raise ApiError(400, 'question', 'This question is not in the file.')
        return found

    def index(b):
        return next(i for i, x in enumerate(blocks) if x is b)
    order = False
    for op in ops:
        op = op if isinstance(op, dict) else {}
        kind = op.get('op')
        if kind == 'edit':
            b = block(op)
            if 'text' in op:
                if not _clean(op['text']):
                    raise ApiError(400, 'empty', 'A question cannot be empty.')
                number = NUMBER_RE.match(b[0])
                b[0] = f'### {number.group(2) + ". " if number else ""}{_clean(op["text"])}\n'
            for key, value in (op.get('fields') or {}).items():
                if key not in FIELDS:
                    raise ApiError(400, 'field', f'Unknown field: {key}')
                _set_field(b, key, _clean(value))
        elif kind == 'add':
            if op.get('part') not in ('deepen', 'widen') or not _clean(op.get('text')):
                raise ApiError(400, 'question', 'A new question needs its text and a part: deepen or widen.')
            at = _part_end(blocks, op['part'])
            if blocks[at - 1] and blocks[at - 1][-1].strip():
                blocks[at - 1][-1] = blocks[at - 1][-1].rstrip('\n') + '\n'
                blocks[at - 1].append('\n')
            blocks.insert(at, _question_block(_clean(op['text']), op.get('fields') or {}))
            order = True
        elif kind == 'remove':
            del blocks[index(block(op))]
            order = True
        elif kind == 'move':
            b, before = block(op), op.get('before')
            target = block({'id': before}) if before is not None else None
            if target is b:
                continue
            if b[-1].strip():
                b[-1] = b[-1].rstrip('\n') + '\n'
                b.append('\n')
            del blocks[index(b)]
            if target is not None:
                blocks.insert(index(target), b)
            else:
                if op.get('part') not in ('deepen', 'widen'):
                    raise ApiError(400, 'part', 'Give the question to move before, or the part to move to.')
                blocks.insert(_part_end(blocks, op['part']), b)
            order = True
        elif kind == 'who':
            at = next((i for i, line in enumerate(blocks[0]) if line.startswith('# ')), None)
            if at is None:
                blocks[0].insert(0, '# Visit\n')
            head, who = TITLE_RE.match(blocks[0][at or 0]).group(1), _clean(op.get('who'), 120)
            blocks[0][at or 0] = f'{head} — {who}\n' if who else f'{head}\n'
        elif kind == 'document':
            if not _clean(op.get('text')):
                raise ApiError(400, 'empty', 'Give the name of the document.')
            b = blocks[_part_end(blocks, 'documents') - 1]
            while b and not b[-1].strip() and len(b) > 1:
                b.pop()
            b[-1] = b[-1].rstrip('\n') + '\n'
            b += [f'- {_clean(op["text"])}\n']
        else:
            raise ApiError(400, 'op', f'Unknown change: {kind}')
    if order:
        _renumber(blocks)
    return ''.join(line for b in blocks for line in b)


def _set_field(block, key, value):
    for i, line in enumerate(block[1:], 1):
        m = FIELD_RE.match(line)
        if m and m.group(2).strip().lower() == key:
            if value:
                block[i] = f'- {key}: {value}\n'
            else:
                del block[i]
            return
    if value:
        end = len(block)
        while end > 1 and not block[end - 1].strip():
            end -= 1
        block[end - 1] = block[end - 1].rstrip('\n') + '\n'
        block.insert(end, f'- {key}: {value}\n')


class QuestionFiles:
    def __init__(self, app):
        self.app, self.dir = app, app.client / 'questions'

    def path(self, name):
        if not isinstance(name, str) or not NAME_RE.match(name) or name.lower() == 'readme.md':
            raise ApiError(400, 'name', 'Invalid question file name.')
        return self.dir / name

    def _text(self, name):
        path = self.path(name)
        if not path.is_file():
            raise ApiError(404, 'no_questions', 'This question file does not exist.')
        return path.read_text(encoding='utf-8')

    def list(self):
        out = []
        for f in sorted(self.dir.glob('*.md')) if self.dir.is_dir() else []:
            if f.name.lower() == 'readme.md' or not NAME_RE.match(f.name):
                continue
            text, m = f.read_text(encoding='utf-8', errors='replace'), DATED_RE.match(f.name)
            data = parse(text)
            if data['questions'] or m or re.match(r'(visit|wizyta)\b', data['title'], re.I):
                out.append({'name': f.name, 'date': m.group(1) if m else None, 'title': data['title'],
                            'total': len(data['questions']), 'open': sum(not q['closed'] for q in data['questions'])})
        return sorted(out, key=lambda q: (q['date'] is None, q['date'] or '', q['name']), reverse=True)

    def read(self, name):
        text = self._text(name)
        m = DATED_RE.match(name)
        return {'name': name, 'date': m.group(1) if m else None, 'rev': rev(text), **parse(text)}

    def edit(self, name, version, ops):
        with self.app.lock:
            text = self._text(name)
            if version != rev(text):
                raise ApiError(409, 'stale', 'The questions changed in the meantime. Reload them.', rev=rev(text))
            self.path(name).write_text(apply(text, ops), encoding='utf-8')
        return self.read(name)

    def create(self, who='', day=None, goal=''):
        """A new list: <date>-<who>.md, or <who>.md while the day is not set."""
        if day is not None:
            check_date(day)
        who, lang = _clean(who, 60), self.app.lang if self.app.lang in NO_DATE else 'en'
        slug = re.sub(r'[^\w]+', '-', who.lower()).strip('-') or 'next-conversation'
        stem = f'{day}-{slug}' if day else slug
        with self.app.lock:
            self.dir.mkdir(parents=True, exist_ok=True)
            path, n = self.path(f'{stem}.md'), 2
            while path.exists():
                path, n = self.path(f'{stem}-{n}.md'), n + 1
            path.write_text(f'# Visit {day or f"({NO_DATE[lang]})"}{f" — {who}" if who else ""}\n'
                            f'Goal of this visit: {_clean(goal)}\n\n## Deepen\n\n## Widen\n\n## Ask for documents\n', encoding='utf-8')
        return self.read(path.name)

    def set_date(self, name, day):
        """Give the conversation a day, change it, or take it back (None) by renaming the file."""
        if day is not None:
            check_date(day)
        with self.app.lock:
            text, old = self._text(name), DATED_RE.match(name)
            rest = DATED_RE.sub('', name) if old else name
            rest = rest if rest != '.md' else 'conversation.md'
            target = self.path(f'{day}-{rest}' if day else rest)
            if target.name != name:
                if target.exists():
                    raise ApiError(409, 'exists', 'A question file with this name already exists.')
                lang = self.app.lang if self.app.lang in NO_DATE else 'en'
                lines = text.splitlines(keepends=True)
                for i, line in enumerate(lines[:3]):
                    if line.startswith('# '):
                        marks = [f'({v})' for v in NO_DATE.values()] + ([old.group(1)] if old else [])
                        for mark in marks:
                            line = line.replace(mark, day or f'({NO_DATE[lang]})')
                        lines[i] = line
                        break
                self.path(name).rename(target)
                target.write_text(''.join(lines), encoding='utf-8')
        return self.read(target.name)

    def pending(self):
        """The list for the next conversation, as the stage sees it, or None."""
        name = self.app.stage().get('pending_questions')
        return name.rsplit('/', 1)[-1] if name else None


def check_date(value):
    try:
        if date.fromisoformat(value).isoformat() == value:
            return
    except (TypeError, ValueError):
        pass
    raise ApiError(400, 'date', 'The date must be YYYY-MM-DD.')
