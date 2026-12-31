"""Read each approved artifact once and reconcile event streams before aggregation."""
from collections import Counter, defaultdict
from dataclasses import dataclass
import datetime as dt
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import tempfile
import unicodedata

from adapters import discovery, imports, records, sqlite_ro
from context import AG, LOCAL, NAMES, WEB
from partners import CONFLICT
from support import (MAX_FILE, MAX_JSON, MAX_LINE, Invalid, decode, digest, obj,
                     read_bytes, read_json, reader, safe_text)

ERRORS = (OSError, ValueError, TypeError, UnicodeError, OverflowError, RecursionError,
          sqlite3.Error, subprocess.SubprocessError, EOFError)
FORMAT_LIMIT = 250000


def reason(exc):
    if isinstance(exc, Invalid):
        return str(exc)
    if isinstance(exc, PermissionError):
        return 'permission_denied'
    if isinstance(exc, sqlite3.Error):
        return 'sqlite_busy_or_invalid'
    if isinstance(exc, OSError):
        return 'io_error'
    return 'malformed'


def coverage():
    return dict(state='absent', files=0, read=0, valid=0, in_period=0, accepted=0, duplicates=0,
                undated=0, from_history=0, rejected=0, reasons=Counter(), format_ids=[],
                earliest=None, latest=None, matched_sessions=0)


def rows(f, lines, note):
    if not lines:
        value = decode(f.read(MAX_JSON+1))
        if isinstance(value, dict):
            yield value
        elif isinstance(value, list):
            for item in value:
                if isinstance(item, dict):
                    yield item
                else:
                    note('invalid_record')
        else:
            note('invalid_document')
        return
    count = 0
    while True:
        raw = f.readline(MAX_LINE+1)
        if not raw:
            break
        count += len(raw)
        if count > MAX_FILE:
            raise Invalid('file_limit')
        if len(raw) > MAX_LINE:
            note('long_line')
            while raw and not raw.endswith(b'\n'):
                raw = f.readline(MAX_LINE+1)
                count += len(raw)
                if count > MAX_FILE:
                    raise Invalid('file_limit')
            continue
        if not raw.strip():
            continue
        try:
            item = decode(raw)
            if not isinstance(item, dict):
                raise Invalid('invalid_record')
        except ERRORS:
            note('malformed_line')
            continue
        yield item


def compressed(f, note, external=True):
    try:
        from compression import zstd
    except ImportError:
        # File descriptor input, bounded output. No installer, shell or remote fetch.
        binary = shutil.which('zstd') if external else None
        if not binary:
            raise Invalid('missing_zstd')
        import selectors
        import os
        import time
        with tempfile.TemporaryFile() as output, selectors.DefaultSelector() as selector:
            child = subprocess.Popen([binary, '-dc'], stdin=f, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            try:
                deadline = time.monotonic()+60
                selector.register(child.stdout, selectors.EVENT_READ)
                while selector.select(max(0, deadline-time.monotonic())):
                    block = os.read(child.stdout.fileno(), 65536)
                    if not block:
                        break
                    if output.tell()+len(block) > MAX_FILE or time.monotonic() >= deadline:
                        raise Invalid('decompression_limit')
                    output.write(block)
                else:
                    raise Invalid('decompression_timeout')
                if child.wait(timeout=2):
                    raise Invalid('decompression_failed')
                output.seek(0)
                yield from rows(output, True, note)
            finally:
                if child.poll() is None:
                    child.kill()
                child.stdout.close()
                child.wait()
    else:
        with zstd.open(f, 'rb') as stream:
            yield from rows(stream, True, note)


@dataclass
class Event:
    source: str
    sid: str
    mid: str
    kind: str
    when: object
    text: str
    fingerprint: str
    cwd: str
    mode: str
    file: int
    parent: str = ''
    copied_at: object = None
    literal: bool = True
    recipient: tuple = ()

    def reconcile_recipient(self, other):
        # A carrier with no name is not a vote against an exact, named copy.
        if self.weak != other.weak or (self.recipient and other.recipient and self.recipient != other.recipient):
            self.recipient = CONFLICT
        elif other.recipient:
            self.recipient = other.recipient

    @property
    def group(self):
        return 'agy' if self.source in AG else self.source

    @property
    def session(self):
        return digest('s4', self.group, self.sid) if self.sid else ''

    @property
    def weak(self):
        return self.kind, self.when, self.fingerprint


def metadata(ctx, source):
    """Only typed retention values are returned, never settings objects."""
    if source not in ('claude_code', 'gemini_cli') or not ctx.policy.enabled(source):
        return {}
    path = ctx.roots[source][0]/'settings.json'
    ctx.inputs.add(path)
    try:
        discovery.check_root(path.parent)
        settings = obj(read_json(path, 65536))
    except ERRORS:
        settings = {}
    if source == 'claude_code':
        days = settings.get('cleanupPeriodDays')
        days = days if type(days) is int and 0 <= days <= 100000 else None
        return dict(cleanupPeriodDays=days, keeps_a_year=days >= 366 if days is not None else None)
    age = obj(obj(settings.get('general')).get('sessionRetention')).get('maxAge')
    return {'sessionRetention': age if isinstance(age, str) and re.fullmatch(r'\d{1,5}[dhwmy]', age) else None}


class Collector:
    def __init__(self, ctx):
        discovery.roots(ctx)
        self.ctx = ctx
        self.period, self.policy = ctx.period, ctx.policy
        self.cov = {s: coverage() for s in list(NAMES)+['imports']}
        self.retention = {}
        self.groups = defaultdict(list)
        self.full = set()
        self.pending_full = set()
        self.blocked = set()
        self.seen_files, self.sessions = set(), defaultdict(set)
        self.imported = set()
        self.index = self.total = self.n = self.kept_bytes = 0
        self.history_since = {}
        self.selected = []

    def note(self, source, code):
        self.cov[source]['reasons'][code] += 1

    def read_local(self, source, mode, path, note):
        if mode == 'sql':
            if not self.ctx.args.sqlite and not (self.ctx.sql_root and path.name == 'messages.db'):
                raise Invalid('sqlite_opt_in')
            yield from records.local_messages(sqlite_ro.read_sql(path, source), source, mode, '', None, note)
            return
        cwd = ''
        if mode in ('gemini', 'history') and source in ('gemini_cli', 'qwen_code'):
            side = (path.parent if mode == 'history' else path.parent.parent)/'.project_root'
            self.ctx.inputs.add(side)
            try:
                cwd = read_bytes(side, 4096).decode().strip()
            except FileNotFoundError:
                pass
        with reader(path, MAX_JSON if path.suffix == '.json' else MAX_FILE) as f:
            it = (compressed(f, note, external=not getattr(self.ctx.args, 'standalone', False))
                  if path.suffix == '.zst' else rows(f, path.suffix == '.jsonl', note))
            if mode == 'claude':
                for d in it:
                    yield from records.claude(d, path.stem)
            elif mode == 'codex':
                yield from records.codex(it)
            elif mode.startswith('agy'):
                yield from records.agy(it, path.parents[2].name, source)
            elif mode == 'gemini':
                yield from records.gemini(it, path.stem, cwd)
            elif mode == 'history':
                yield from records.history(it, source, cwd)
            else:
                yield from records.local_messages(it, source, mode, path.parent.name,
                                                  self.policy.actors.get(source), note)

    def record(self, raw, source, mode):
        if not isinstance(raw.text, str) or not raw.text.strip():
            return
        if len(raw.text) > MAX_LINE:
            self.note(source, 'long_message')
            return
        text = records.cleaned(raw.text) if raw.kind == 'prompt' else raw.text.strip()
        if not text:
            return
        cwds = raw.cwd if isinstance(raw.cwd, tuple) else (raw.cwd,)
        cwds = [c.replace('\\', '/') for c in cwds if isinstance(c, str) and c]
        cwd = cwds[0] if cwds else ''
        group = 'agy' if source in AG else source
        if (not self.policy.allowed(source, cwd) or any(self.policy.skipped(c) for c in cwds)
                or any('..' in Path(c).parts for c in cwds)):
            if raw.sid:
                self.blocked.add((group, raw.sid))
            return
        try:
            stamp = self.period.parse(raw.stamp)
            day = self.period.day(stamp).isoformat()
        except ERRORS:
            if raw.kind == 'prompt':
                self.cov[source]['undated'] += 1
                self.note(source, 'undated')
            return
        if mode != 'history' and raw.sid and raw.kind == 'prompt':
            self.pending_full.add((source, raw.sid, mode))
        if raw.kind != 'prompt' and not re.fullmatch(r'[\w.:-]{1,96}', text.lstrip('/')):
            return
        if not self.period.includes(stamp) and not self.ctx.args.detect:
            if raw.kind == 'prompt':
                self.update(source, raw.sid, day, mode)
                if not isinstance(stamp, dt.datetime) and self.period.last == stamp:
                    self.note(source, 'partial_day_unknown')
            return
        fingerprint = digest(unicodedata.normalize('NFC', text.replace('\r\n', '\n')))
        body = safe_text(text)
        if not body:
            self.note(source, 'redacted')
            if raw.kind != 'prompt':
                return
        if self.ctx.args.detect:
            body = ''
        self.n += 1
        self.kept_bytes += len(body.encode())
        if self.n > FORMAT_LIMIT or self.kept_bytes > (128 << 20):
            raise Invalid('event_limit')
        target = raw.recipient
        if target and target != CONFLICT:
            name = target[1].casefold()
            hidden = any(k and (k.casefold() == name or len(k) >= 8 and k.casefold() in name)
                         for k in (raw.sid,raw.mid))
            target = CONFLICT if hidden else (source, *target)
        return Event(source, raw.sid, raw.mid, raw.kind, stamp, body, fingerprint, cwd, mode, self.index,
                     raw.parent, raw.copied_at, raw.literal and body == raw.text.strip(), target)

    def update(self, source, sid, day, mode):
        cov = self.cov[source]
        cov['valid'] += 1
        cov['earliest'] = min(day, cov['earliest'] or day)
        cov['latest'] = max(day, cov['latest'] or day)
        if sid:
            self.sessions[source].add(sid)
        if mode == 'history':
            self.history_since[source] = min(day, self.history_since.get(source, day))

    def consume(self, source, path, mode):
        import_file = mode == 'import'
        target = source or 'imports'
        self.index += 1
        self.ctx.inputs.add(path)
        self.cov[target]['files'] += 1
        if import_file and source:
            self.cov['imports']['files'] += 1
        try:
            st = path.lstat()
            identity = (st.st_dev, st.st_ino)
            if identity in self.seen_files:
                self.note(target, 'duplicate_file')
                return
            self.seen_files.add(identity)
            self.total += st.st_size
            if self.total > (2 << 30):
                raise Invalid('size_limit')
            def note(code):
                self.note(target, code)
            fmt = mode
            if import_file:
                with reader(path, MAX_JSON) as f:
                    if path.suffix.lower() in ('.json', '.jsonl'):
                        source, fmt, incoming = imports.structured(rows(f, path.suffix.lower()=='.jsonl', note), source)
                    else:
                        source, fmt, incoming = imports.transcript(f.read(MAX_JSON+1).decode('utf-8-sig'),
                                                                    source, self.period, note)
                if not self.policy.enabled(source, 'import'):
                    return
                if target == 'imports':
                    self.cov[source]['files'] += 1
                target = source
                self.cov['imports']['read'] += 1
            else:
                incoming = self.read_local(source, mode, path, note)
            self.pending_full.clear()
            found, events = False, []
            for raw in incoming:
                if raw.kind == 'prompt' and isinstance(raw.text, str) and raw.text.strip():
                    found = True
                event = self.record(raw, source, mode)
                if event:
                    events.append(event)
            self.full.update(self.pending_full)
            c = self.cov[source]
            c['read'] += 1
            if not found:
                if st.st_size:
                    self.note(source, 'no_recognized_input')
                return
            if fmt not in c['format_ids']:
                c['format_ids'].append(fmt)
            # Refuse to commit partial files if a change or SQL error occurred.
            for event in events:
                self.groups[(event.group if event.sid else event.source, event.sid)].append(event)
                if event.kind == 'prompt':
                    self.update(source, event.sid, self.period.day(event.when).isoformat(), mode)
                    if self.period.includes(event.when):
                        c['in_period'] += 1
                        if import_file:
                            self.imported.add((event.group, self.period.day(event.when).isoformat()[:7]))
        except ERRORS as exc:
            self.cov[target]['rejected'] += 1
            self.note(target, reason(exc))

    def scan(self):
        for s in LOCAL:
            if self.policy.enabled(s):
                self.retention[s] = metadata(self.ctx, s)
                try:
                    for i, (path, mode) in enumerate(discovery.candidates(self.ctx, s)):
                        if i >= 10000:
                            raise Invalid('file_limit')
                        self.consume(s, path, mode)
                except ERRORS as e:
                    self.note(s, reason(e))
            else:
                self.cov[s]['state'] = 'disabled'
        try:
            for i, (s, path) in enumerate(discovery.import_files(self.ctx)):
                if i >= 10000:
                    raise Invalid('file_limit')
                self.consume(s, path, 'import')
        except ERRORS as exc:
            self.note('imports', reason(exc))
        self.reconcile()
        for s, c in self.cov.items():
            if (s in WEB or s == 'imports') and not self.policy.enabled(s, 'import') and not c['files']:
                c['state'] = 'disabled'
            elif c['files'] or c['reasons']:
                c['matched_sessions'] = len(self.sessions[s])
                c['state'] = ('partial' if c['valid'] and c['reasons'] else
                              'matched' if c['valid'] and (self.ctx.args.detect or c['accepted']) else
                              'no_period_data' if c['valid'] else 'unsupported' if c['read'] else 'error')
        if self.cov['imports']['read']:
            self.cov['imports']['state'] = 'matched' if self.imported else 'no_period_data'
        return self

    def reconcile(self):
        for address, events in sorted(self.groups.items()):
            group, sid = address
            if address in self.blocked:
                continue
            usable = []
            for e in events:
                if e.mode == 'history' and sid and any((e.source, sid, m) in self.full
                        for m in ('claude', 'codex', 'gemini', 'local')):
                    continue
                if e.mode == 'context' and (e.source, sid, 'wire') in self.full:
                    continue
                if e.parent and e.copied_at and isinstance(e.when, dt.datetime):
                    try:
                        born = self.period.parse(e.copied_at)
                        if e.when <= born + dt.timedelta(seconds=3):
                            parent = self.groups.get((group, e.parent), ())
                            if not parent:
                                self.note(e.source, 'ambiguous_copy')
                                continue
                            if any(p.fingerprint == e.fingerprint and p.kind == e.kind for p in parent):
                                continue
                    except ERRORS:
                        self.note(e.source, 'ambiguous_copy')
                        continue
                usable.append(e)
            if not usable:
                continue
            if group == 'agy':
                usable = self.mirrors(usable)
            retained = self.unique(usable) if sid else self.no_session(usable)
            prompts = [e for e in retained if e.kind == 'prompt']
            if not prompts:
                continue
            owner = ('orca' if group == 'agy' and any(e.source == 'orca' and e.kind == 'prompt'
                     and e.mode != 'import' for e in usable) else prompts[0].source)
            if group == 'agy' and owner != 'orca' and any(e.source == 'antigravity' for e in prompts):
                owner = 'antigravity'
            for e in retained:
                if not self.period.includes(e.when):
                    continue
                e.source = owner
                self.selected.append(e)
                if e.kind == 'prompt':
                    self.cov[owner]['accepted'] += 1
                    if e.mode == 'history':
                        self.cov[owner]['from_history'] += 1
        self.selected.sort(key=lambda e: (self.period.day(e.when), e.when.isoformat(), e.source, e.sid, e.mid))

    def no_session(self, events):
        # A shared line is insufficient proof that two unlabelled transcripts are copies.
        files, output, known, overlap = defaultdict(list), [], set(), set()
        for e in events:
            files[e.file].append(e)
        for stream in files.values():
            key = tuple(e.weak for e in stream)
            if key in known:
                self.cov[stream[0].source]['duplicates'] += len(stream)
                self.note(stream[0].source, 'duplicate_transcript')
                continue
            if not overlap.isdisjoint(key):
                self.note(stream[0].source, 'possible_duplicate')
            overlap.update(key)
            known.add(key)
            output.extend(stream)
        return output

    def mirrors(self, events):
        """Only a shared prompt can connect two independent AG directories."""
        subsets = defaultdict(set)
        for e in events:
            if e.kind == 'prompt':
                subsets[e.file].add(e.weak)
        if len(subsets) < 2:
            return events
        primary = max(subsets, key=lambda f: (len(subsets[f]), -f))
        keys = set(subsets[primary])
        linked = {primary}
        # Require direct overlap with the anchor, not a transitive chain of guesses.
        for f in subsets:
            if keys.intersection(subsets[f]):
                linked.add(f)
        if len(linked) < len(subsets):
            for e in events:
                if e.file not in linked:
                    self.note(e.source, 'ambiguous_mirror')
                    break
        return [e for e in events if e.file in linked]

    def unique(self, events):
        # Pair occurrences across carriers. Never suppress repeats in a single stream.
        by_id, buckets, accepted = {}, defaultdict(list), []
        order = {'history': 4, 'import': 3, 'context': 2, 'agy_full': 1}
        for e in sorted(events, key=lambda e: (order.get(e.mode, 0), e.file)):
            strong = (e.kind, e.mid) if e.mid and e.sid else None
            if strong and strong in by_id:
                known = by_id[strong]
                known.reconcile_recipient(e)
                if known.weak != e.weak:
                    self.note(e.source, 'id_conflict')
                self.cov[e.source]['duplicates'] += int(e.kind == 'prompt')
                continue
            match = None
            for prior, carriers in buckets[e.weak]:
                if e.file not in carriers and not (e.mid and prior.mid and e.mid != prior.mid):
                    match = prior
                    carriers.add(e.file)
                    break
            if match:
                match.reconcile_recipient(e)
                self.cov[e.source]['duplicates'] += int(e.kind == 'prompt')
                if strong:
                    by_id[strong] = match
                    match.mid = e.mid
                continue
            if strong:
                by_id[strong] = e
            buckets[e.weak].append((e, {e.file}))
            accepted.append(e)
        return accepted
