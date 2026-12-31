"""Runtime policy, calendar periods and provider registry. No discovery on import."""
import argparse
import datetime as dt
import os
from pathlib import Path
import re
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from support import (UTC, EN_MONTHS, MONTHS, Invalid, normalized, safe_text,
                     read_bytes, state_dir, digest, data_path)

LOCAL = {
    'claude_code': 'Claude Code', 'codex': 'Codex', 'antigravity': 'Antigravity',
    'gemini_cli': 'Gemini CLI', 'workbuddy': 'WorkBuddy', 'qwen_code': 'Qwen Code',
    'kimi_cli': 'Kimi CLI', 'qoder': 'Qoder', 'qoderwork': 'QoderWork', 'orca': 'Orca',
    'trae': 'Trae', 'trae_cn': 'Trae CN', 'codebuddy': 'CodeBuddy', 'lingma': 'Lingma',
    'openclaw': 'OpenClaw', 'copaw': 'CoPaw',
}
WEB = {
    'doubao': 'Doubao', 'yuanbao': 'Yuanbao', 'deepseek': 'DeepSeek', 'kimi_web': 'Kimi Web',
    'zhipu': 'Zhipu Qingyan', 'ernie': 'Ernie', 'chatgpt_web': 'ChatGPT Web',
    'claude_web': 'Claude Web', 'other': 'Other',
}
NAMES = {**LOCAL, **WEB}
AG = frozenset(('antigravity', 'orca'))
CORE = {'claude_code', 'codex', 'antigravity', 'gemini_cli'}
ALIASES = {'通义灵码': 'lingma', '通义千问': 'qwen_code', 'qwen': 'qwen_code',
           'kimicode': 'kimi_cli', 'kimiapp': 'kimi_web', '豆包': 'doubao',
           '腾讯元宝': 'yuanbao', '元宝': 'yuanbao', '深度求索': 'deepseek',
           '智谱清言': 'zhipu', '清言': 'zhipu', '文心一言': 'ernie', 'chatgpt': 'chatgpt_web',
           'gemini': 'gemini_cli', 'localimports': 'imports', 'imports': 'imports',
           'gitcommits': 'git', 'git': 'git'}


def key(name):
    return re.sub(r'[\s_-]+', '', normalized(name).casefold())


for _id, _display in NAMES.items():
    ALIASES[key(_id)] = ALIASES[key(_display)] = _id


def resolve(name, directory=False):
    k = key(name)
    if k in ('claude', 'kimi'):
        if directory and k == 'kimi':
            return 'kimi_web'
        raise Invalid('ambiguous_name_use_claude-code_claude-web_kimi-cli_or_kimi-web')
    return ALIASES.get(k)


def csv(value):
    return [v.strip(" \t`'\"") for v in value.split(',') if v.strip(" \t`'\"").casefold()
            not in ('', 'none', 'nothing', 'n/a', '-')]


def segments(value):
    return tuple(x for x in normalized(value.replace('\\', '/')).casefold().split('/')
                 if x not in ('', '.', '~'))


def matches(path, exclusions):
    parts = segments(path)
    return any(needle and any(parts[i:i+len(needle)] == needle for i in range(len(parts)))
               for needle in exclusions)


class Policy:
    def __init__(self, state, args):
        self.config = state / 'config.md'
        try:
            raw = read_bytes(self.config, 256 << 10).decode('utf-8-sig')
            self.exists = True
        except FileNotFoundError:
            raw, self.exists = '', False
        self.allowlist = bool(re.search(r'^\s*##\s+Sources\s*$', raw, re.I | re.M))
        self.fields, self.allow, self.deny = {}, set(), set()
        self.work, self.work_sources, self.actors = [], set(), {}
        self.skip = csv(args.skip_projects)
        for line in raw.splitlines():
            row = re.match(r'^\s*[-*]\s+\[([ xX])\]\s+(.+)$', line)
            if row:
                head = row[2].partition('(')[0].strip()
                kind = 'log'
                if key(head) not in ('localimports', 'imports'):
                    match = re.search(r'\s+(memory|memories|记忆|imports|导入|sessions|logs|日志)$', head, re.I)
                    if match:
                        suffix = match[1].casefold()
                        kind = ('memory' if suffix in ('memory', 'memories', '记忆')
                                else 'import' if suffix in ('imports', '导入') else 'log')
                        head = head[:match.start()].strip()
                source = resolve(head)
                if source:
                    if source in WEB or source == 'imports':
                        kind = 'import'
                    (self.deny if row[1] == ' ' else self.allow).add((source, kind))
                continue
            k, sep, value = line.partition(':')
            if not sep:
                continue
            k, value = k.strip().casefold(), value.strip()
            if k == 'skip folders':
                self.skip.extend(csv(value))
            elif k == 'work folder' and value:
                self.work.append(data_path(value))
            elif k == 'work source':
                self.work_sources.add(resolve(value))
            elif k.startswith('self actor '):
                self.actors[k[11:]] = value
            else:
                self.fields[k] = value
        self.skip_segments = [segments(p) for p in self.skip]
        if any(not p or '..' in p for p in self.skip_segments):
            raise Invalid('invalid_skip_folder')
        self.off = set()
        for item in csv(args.skip_tools):
            source = resolve(item)
            if not source:
                raise Invalid('unknown_tool')
            self.off.add(source)
        self.zone = self.fields.get('time zone')
        self.scope = self.fields.get('scope', 'work and personal').lower()
        self.name = safe_text(self.fields.get('name'), 40) or 'You'
        self.people = self.fields.get('people', 'none').lower()
        if self.scope not in ('work only', 'work and personal') or self.people not in ('none', 'first names'):
            raise Invalid('invalid_scope')
        self.git = (args.git or ('git', 'log') in self.allow) and self.enabled('git')

    def enabled(self, source, kind='log'):
        if source in self.off or (source, kind) in self.deny:
            return False
        if kind == 'memory':
            return (source, kind) in self.allow
        if kind == 'import':
            if ('imports', 'import') in self.deny or 'imports' in self.off:
                return False
            if source in LOCAL and (source, 'log') in self.deny:
                return False
            return not self.allowlist or (source, kind) in self.allow or ('imports', kind) in self.allow
        return not self.allowlist or (source, kind) in self.allow

    def skipped(self, path):
        return bool(path and matches(path, self.skip_segments))

    def allowed(self, source, cwd):
        if self.skipped(cwd) or (not cwd and self.skip and source in LOCAL):
            return False
        if self.scope != 'work only' or source in self.work_sources:
            return True
        return bool(cwd and any(root == Path(cwd) or root in Path(cwd).parents for root in self.work))


def computer_timezone():
    return os.environ.get('TZ') or os.path.realpath('/etc/localtime').partition('zoneinfo/')[2] or None


def month_after(date):
    return date.replace(year=date.year + (date.month == 12), month=date.month % 12 + 1, day=1)


def month_label(value):
    return EN_MONTHS[value.month] + ' ' + str(value.year)


def period_key(value, today):
    value = (value or 'month').strip().casefold()
    if value == 'auto':
        value = ('year' if today.month == 12 else '去年' if today.month == 1
                 else '上月' if today.day <= 7 else 'month')
    if value in ('year', 'ytd', '今年', '去年'):
        return str(today.year - (value == '去年'))
    if value in ('month', 'mtd', '本月', '上月'):
        day = today.replace(day=1) - dt.timedelta(days=int(value == '上月'))
        return day.isoformat()[:7]
    if value in MONTHS:
        m = MONTHS[value]
        return '%04d-%02d' % (today.year - (m > today.month), m)
    zh = re.fullmatch(r'(\d{4})年(?:(\d{1,2})月)?', value)
    if zh:
        return zh[1] + ('-%02d' % int(zh[2]) if zh[2] else '')
    if not re.fullmatch(r'[0-9]{4}(-[0-9]{2})?', value):
        raise Invalid('invalid_period')
    return value


class Period:
    def __init__(self, value, zone, clock=None):
        self.zone = zone or computer_timezone() or 'system-local'
        try:
            self.tz = UTC if self.zone == 'UTC' else ZoneInfo(self.zone)
        except (ZoneInfoNotFoundError, ValueError, OSError):
            if zone:
                raise Invalid('unknown_timezone')
            self.zone, self.tz = 'system-local', None
        self.now = (clock or dt.datetime.now(UTC)).astimezone(UTC)
        self.key = period_key(value, self.now.astimezone(self.tz).date())
        self.yearly = len(self.key) == 4
        self.first = dt.date.fromisoformat(self.key + ('-01-01' if self.yearly else '-01'))
        self.next = self.first.replace(year=self.first.year+1) if self.yearly else month_after(self.first)
        self.start = self.midnight(self.first)
        self.stop = self.midnight(self.next)
        if self.start > self.now:
            raise Invalid('future_period')
        self.end = min(self.stop, self.now)
        self.last = ((self.end-dt.timedelta(microseconds=1)).astimezone(self.tz).date()
                     if self.end > self.start else None)

    def midnight(self, date):
        return dt.datetime.combine(date, dt.time(), self.tz).astimezone(UTC)

    def parse(self, value):
        """Return an instant in UTC or a calendar day. Reject imaginary wall times."""
        if type(value) in (int, float):
            if 1e12 <= value < 1e13:
                value /= 1000
            elif not 1e9 <= value < 1e10:
                raise Invalid('invalid_timestamp')
            return dt.datetime.fromtimestamp(value, UTC)
        if not isinstance(value, str):
            raise Invalid('missing_timestamp')
        value = value.strip()
        if re.fullmatch(r'\d{10}|\d{13}', value):
            return self.parse(int(value))
        if re.fullmatch(r'\d{4}-\d\d-\d\d', value):
            return dt.date.fromisoformat(value)
        if not re.match(r'^\d{4}-\d\d-\d\d[T ]\d\d:\d\d', value):
            raise Invalid('invalid_timestamp')
        if re.fullmatch(r'.{10}[ T]\d\d:\d\d(?:Z|[+-]\d\d:\d\d)?', value):
            value = value[:16] + ':00' + value[16:]
        stamp = dt.datetime.fromisoformat(re.sub('Z$', '+00:00', value))
        if stamp.tzinfo is not None:
            return stamp.astimezone(UTC)
        possible = {stamp.replace(tzinfo=self.tz, fold=fold).astimezone(UTC) for fold in (0, 1)}
        actual = [x for x in possible if x.astimezone(self.tz).replace(tzinfo=None) == stamp]
        if not actual:
            raise Invalid('nonexistent_local_time')
        return actual[0] if len(actual) == 1 else stamp.date()

    def day(self, value):
        return value.astimezone(self.tz).date() if isinstance(value, dt.datetime) else value

    def includes(self, value):
        if isinstance(value, dt.datetime):
            return self.start <= value < self.end
        return self.first <= value < self.next and self.midnight(value+dt.timedelta(days=1)) <= self.end

    def months(self):
        start = self.first
        while self.midnight(start) < self.end:
            yield start.isoformat()[:7]
            start = month_after(start)

    def info(self):
        return dict(kind='year' if self.yearly else 'month', key=self.key,
                    label=self.key if self.yearly else month_label(self.first),
                    start=self.first.isoformat(), end=self.last.isoformat() if self.last else None,
                    end_exclusive=self.end.isoformat(), as_of=self.now.isoformat(),
                    days_in_period=(self.last-self.first).days+1 if self.last else 0,
                    timezone=self.zone, to_date=self.end < self.stop)


class Context:
    def __init__(self, args, clock=None):
        data_path(Path.home())
        self.args, self.state = args, data_path(state_dir())
        self.policy = Policy(self.state, args)
        self.period = Period(args.period, args.timezone or self.policy.zone, clock)
        self.imports = data_path(args.imports_dir or os.environ.get('WRAPPED_IMPORTS_DIR') or self.state / 'imports')
        self.inputs = {self.policy.config}
        self.roots = {}
        self.notes = set()

    def scope_id(self):
        p = self.policy
        return digest('wrapped4', self.period.zone, p.scope, sorted(p.skip_segments),
                      sorted(map(str, p.work)), sorted(filter(None, p.work_sources)), p.actors)

    def plan_id(self):
        return digest(self.scope_id(), sorted((s, k) for s in NAMES for k in ('log', 'import')
                                              if self.policy.enabled(s, k)),
                      str(self.imports), {s: list(map(str, r)) for s, r in self.roots.items()},
                      self.args.sqlite, self.sql_root, self.policy.people)


def common_cli():
    ap = argparse.ArgumentParser(description='Offline Wrapped · 本地回顾', allow_abbrev=False)
    ap.add_argument('--period', default='2026', help='YYYY or YYYY-MM (default: 2026)')
    ap.add_argument('--timezone')
    ap.add_argument('--no-save', action='store_true')
    ap.add_argument('--live-only', action='store_true')
    ap.add_argument('--git', action='store_true')
    ap.add_argument('--sqlite', action='store_true', help='opt into approved static SQLite formats')
    ap.set_defaults(detect=False)
    ap.add_argument('--skip-tools', default='')
    ap.add_argument('--skip-projects', default='')
    ap.add_argument('--imports-dir')
    return ap
