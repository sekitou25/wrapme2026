"""Versioned private monthly totals. A live source group always wins as a unit."""
from collections import Counter, defaultdict
import contextlib
import datetime as dt
import re
import os

from adapters.discovery import SQL, walk
from adapters.records import SLASH_RE
from context import AG, CORE, LOCAL, NAMES, WEB, resolve
from support import Invalid, digest, obj, read_json, save_json, safe_text, private_dir


def project(cwd):
    if not cwd or re.search(r'/Documents/Codex/\d{4}-\d\d-\d\d/|/Claude/(?:scratch-workspaces|local-agent-mode-sessions)/', cwd):
        return 'Chats without a project'
    cwd = cwd.split('/.claude/worktrees/')[0]
    return safe_text(cwd.rstrip('/').rsplit('/', 1)[-1], 72) or 'Private project'


def bucket():
    return dict(agents=Counter(), days=Counter(), hours=[0]*24, skills=Counter(), models=defaultdict(set),
                sessions={}, projects={}, unknown=0, legacy_sessions=0, longest=None)


def add_session(b, sid, n, first, last, name, agent):
    if not sid:
        b['unknown'] += n
        return
    entry = b['sessions'].setdefault(sid, [0, first, last, name, agent])
    entry[0] += n
    entry[1] = min(entry[1], first)
    entry[2] = max(entry[2], last)


def add_project(b, name, n, days):
    p = b['projects'].setdefault(name, [0, set()])
    p[0] += n
    p[1].update(days)


def merge(b, part):
    for key in ('agents', 'days', 'skills'):
        b[key].update(part[key])
    b['hours'] = [a+c for a, c in zip(b['hours'], part['hours'])]
    for k, ids in part['models'].items():
        b['models'][k].update(ids)
    for sid, info in part['sessions'].items():
        add_session(b, sid, *info)
    for name, data in part['projects'].items():
        add_project(b, name, *data)
    b['unknown'] += part['unknown']
    b['legacy_sessions'] += part['legacy_sessions']
    if part.get('longest') and part['longest']['prompts'] > (b['longest'] or {}).get('prompts', 0):
        b['longest'] = part['longest']


def current(collector):
    period = collector.period
    result = defaultdict(bucket)
    skills = set()
    by_session = set()
    for e in collector.selected:
        if e.kind != 'prompt':
            continue
        sid, agent, name = e.session, NAMES[e.source], project(e.cwd)
        day = period.day(e.when).isoformat()
        b = result[(day[:7], e.group)]
        b['agents'][agent] += 1
        b['days'][day] += 1
        if isinstance(e.when, dt.datetime):
            b['hours'][e.when.astimezone(period.tz).hour] += 1
        add_project(b, name, 1, [day])
        add_session(b, sid, 1, day, day, name, agent)
        by_session.add((day[:7], sid))
        m = SLASH_RE.match(e.text)
        if m and e.source in ('claude_code', 'orca', 'antigravity') and e.mode != 'import':
            skill = m[1].split(':')[-1]
            b['skills'][skill] += 1
            skills.add((sid, skill))
    for e in collector.selected:
        month = period.day(e.when).isoformat()[:7]
        if not e.session or not e.text or (month, e.session) not in by_session or e.kind == 'prompt':
            continue
        b = result[(month, e.group)]
        if e.kind == 'model':
            b['models'][e.text].add(e.session)
        else:
            skill = e.text.lstrip('/')
            if e.kind == 'skill_read' and (e.session, skill) in skills:
                continue
            b['skills'][skill] += 1
            skills.add((e.session, skill))
    return result


def alias(name):
    return 'Project '+digest(name)[:10]


def freeze(b):
    return dict(agents=b['agents'], days=b['days'], hours=b['hours'], skills={},
                projects={alias(k): [n, sorted(days)] for k, (n, days) in b['projects'].items()},
                sessions={k: [n, first, last, alias(name), tool]
                          for k, (n, first, last, name, tool) in b['sessions'].items()},
                unknown=b['unknown'], models={})


def number(x):
    if type(x) is not int or not 0 <= x <= 10**10:
        raise Invalid('bad_snapshot')
    return x


def count_table(table):
    if not isinstance(table, dict):
        raise Invalid('bad_snapshot')
    return Counter({k: number(v) for k, v in table.items()})


def restore(raw, month, permitted, modern=False):
    b = bucket()
    b['agents'], b['days'] = count_table(raw['agents']), count_table(raw['days'])
    total = sum(b['agents'].values())
    if not total or not set(b['agents']) <= permitted or total != sum(b['days'].values()):
        raise Invalid('snapshot_scope')
    for day in b['days']:
        if dt.date.fromisoformat(day).isoformat()[:7] != month:
            raise Invalid('snapshot_month')
    b['hours'] = [number(n) for n in raw['hours']]
    if len(b['hours']) != 24 or sum(b['hours']) > total:
        raise Invalid('bad_hours')
    if not modern and 'weekdays' in raw and (len(raw['weekdays']) != 7 or
                                            sum(map(number, raw['weekdays'])) != total):
        raise Invalid('bad_weekdays')
    if number(raw.get('prompts', total)) != total:
        raise Invalid('bad_total')
    for key, v in count_table(raw.get('skills', {})).items():
        if re.fullmatch(r'[\w.:-]{1,96}', key) and safe_text(key):
            b['skills'][key] = v
    for k, v in obj(raw.get('models')).items():
        if isinstance(v, list) and safe_text(k) and re.fullmatch(r'[\w.:-]{1,96}', k):
            b['models'][k].update(v if modern else [digest('legacy', x) for x in v])
    if modern:
        b['unknown'] = number(raw['unknown'])
        for sid, (n, start, end, name, agent) in raw['sessions'].items():
            if not re.fullmatch('[0-9a-f]{64}', sid) or start not in b['days'] or end not in b['days'] or start>end:
                raise Invalid('bad_session')
            if agent not in b['agents'] or name not in raw['projects']:
                raise Invalid('bad_session')
            add_session(b, sid, number(n), start, end, name, agent)
        for name, (n, days) in raw['projects'].items():
            if not re.fullmatch(r'Project [a-f0-9]{10}', name) or not set(days) <= b['days'].keys():
                raise Invalid('bad_project')
            add_project(b, name, number(n), days)
        if (sum(i[0] for i in b['sessions'].values()) + b['unknown'] != total or
                sum(i[0] for i in b['projects'].values()) != total):
            raise Invalid('bad_session_total')
    else:
        # Never read back phrases, preview text, or full paths from old summaries.
        ids = raw['sessions']
        if isinstance(ids, list):
            for old in ids:
                tool, _, value = old.partition(':')
                if tool not in b['agents']:
                    raise Invalid('bad_session')
                s = resolve(tool)
                b['sessions'][digest('s4', 'agy' if s in AG else s, value)] = [0, min(b['days']), max(b['days']), '', tool]
        else:
            b['legacy_sessions'] = number(ids)
    return b


BAD = (ValueError, KeyError, TypeError, OSError, IndexError, AttributeError, OverflowError, RecursionError)


class History:
    def __init__(self, ctx):
        self.ctx, self.p = ctx, ctx.period
        self.hist = ctx.state / 'history'
        self.folder = self.hist / 'sessions-v4' / ctx.scope_id()
        self.policy = ctx.policy
        self.enabled = {s for s in LOCAL if self.policy.enabled(s)}
        self.pending = defaultdict(dict)
        self.written = 0
        self.used = {}
        self.as_of = {}
        self.tool_sessions = defaultdict(set)
        self.linked = Counter()

    def signature(self, group):
        members = sorted(AG & self.enabled) if group == 'agy' else [group]
        if not set(members) <= self.enabled or not members:
            return None
        return digest({s: list(map(str, self.ctx.roots[s])) for s in members},
                      bool(group in SQL and self.ctx.args.sqlite), self.ctx.sql_root if group in SQL else None)

    def load(self, path):
        try:
            return read_json(path)
        except FileNotFoundError:
            return None
        except BAD:
            self.ctx.notes.add('unreadable_snapshot')
            return None

    def saved(self, month):
        result = {}
        if self.ctx.args.live_only or self.p.zone == 'system-local':
            return result
        data = self.load(self.folder/(month+'.json'))
        if data:
            if (obj(data).get('v') != 4 or data.get('policy') != self.ctx.scope_id()
                    or data.get('timezone') != self.p.zone or data.get('month') != month):
                self.ctx.notes.add('incompatible_snapshot')
                return result
            for group, entry in obj(data.get('groups')).items():
                if group not in (self.enabled-AG) | {'agy'} or not self.signature(group):
                    continue
                try:
                    if entry['roots'] != self.signature(group):
                        self.ctx.notes.add('snapshot_group_changed')
                        continue
                    stamp = self.p.parse(entry['as_of'])
                    if not isinstance(stamp, dt.datetime) or stamp > self.p.now:
                        continue
                    allowed = {NAMES[s] for s in AG & self.enabled} if group=='agy' else {NAMES[group]}
                    result[group] = restore(entry['bucket'], month, allowed, True)
                    cutoff = self.p.day(stamp).isoformat()
                    if max(result[group]['days']) > cutoff:
                        del result[group]
                        raise Invalid('bad_as_of')
                    self.as_of[(month,group)] = cutoff
                except BAD:
                    self.ctx.notes.add('invalid_snapshot')
        legacy = self.load(self.hist/'sessions'/(month+'.json'))
        if not legacy:
            return result
        # Old snapshots cannot prove a filtered project scope or an enabled mirror set.
        if self.policy.skip or self.policy.scope == 'work only' or self.policy.actors:
            self.ctx.notes.add('legacy_scope_unknown')
            return result
        try:
            v = legacy.get('v', 1)
            if v == 3:
                for tool, entry in legacy['tools'].items():
                    src = resolve(tool)
                    if src not in self.enabled or src not in CORE:
                        continue
                    group = 'agy' if src in AG else src
                    if group in result or (group == 'agy' and not AG <= self.enabled):
                        continue
                    if entry.get('timezone') != self.p.zone:
                        self.ctx.notes.add('legacy_timezone_unknown')
                        continue
                    part = bucket()
                    for project_name, b in entry['projects'].items():
                        if b.get('prompts', 0):
                            block = restore(b, month, {tool})
                            add_project(block, alias(project_name), sum(block['agents'].values()), block['days'])
                            merge(part, block)
                    if part['agents']:
                        result[group] = part
            elif v in (1, 2) and not result and legacy.get('timezone') == self.p.zone:
                part = bucket()
                allowed = {NAMES[s] for s in self.enabled & CORE if s not in AG or AG <= self.enabled}
                for b in legacy['projects'].values() if v == 2 else [legacy]:
                    merge(part, restore(b, month, allowed))
                if part['agents']:
                    result['legacy'] = part
            else:
                self.ctx.notes.add('legacy_incompatible')
        except BAD:
            self.ctx.notes.add('legacy_incompatible')
        return result

    def reusable(self, group, collector):
        blocked = {g for g, _ in collector.blocked}
        if group in blocked or (group == 'legacy' and blocked):
            return False
        members = AG if group == 'agy' else self.enabled if group == 'legacy' else {group}
        return not any(collector.cov[s]['rejected'] or collector.cov[s]['reasons'] for s in members)

    def available(self, collector=None):
        if self.ctx.args.live_only:
            return [], []
        months, plans = set(), []
        try:
            for root in ((self.folder, self.hist/'sessions') if collector else ()):
                for f in walk(root, '*-*.json'):
                    if (re.fullmatch(r'\d{4}-(?:0[1-9]|1[0-2])', f.stem) and
                            any(self.reusable(g, collector) for g in self.saved(f.stem))):
                        months.add(f.stem)
            for f in walk(self.hist, '*.json'):
                if not re.fullmatch(r'\d{4}(?:-\d\d)?', f.stem) or f.stem == self.p.key:
                    continue
                page = obj(self.load(f))
                meta, plan = obj(page.get('reportMeta')), obj(page.get('plan'))
                target = safe_text(plan.get('nextLabel'), 32)
                if target and meta.get('policyId') == self.ctx.plan_id():
                    plans.append({'for': target, 'file': 'history/'+f.name})
        except BAD:
            self.ctx.notes.add('history_unavailable')
        return sorted(months), plans

    def combine(self, collector):
        live, totals, monthly = current(collector), bucket(), {}
        for month in self.p.months():
            using = {g: b for (m, g), b in live.items() if m == month}
            saved = self.saved(month)
            received = []
            for group, old in saved.items():
                if group in using or (group == 'legacy' and using):
                    continue
                if not self.reusable(group, collector):
                    self.ctx.notes.add('snapshot_not_reused')
                    continue
                using[group] = old
                received.extend(old['agents'])
                as_of = self.as_of.get((month,group))
                if as_of and as_of[:7] == month:
                    self.ctx.notes.add('partial_snapshot_as_of_'+as_of)
            if not using:
                continue
            self.used[month] = ('saved summary: '+', '.join(sorted(received))) if received else 'logs'
            for group, part in using.items():
                # Count addressable sessions within each tool before cross-month merging.
                # Old aggregate-only session counts have no dependable tool assignment.
                for sid, (n, _, _, _, tool) in part['sessions'].items():
                    if n:
                        self.tool_sessions[tool].add(sid)
                        self.linked[tool] += n
                merge(totals, part)
                if (month, group) not in live or group in WEB or (group, month) in collector.imported:
                    continue
                if group in saved and sum(saved[group]['agents'].values()) > sum(part['agents'].values()):
                    self.ctx.notes.add('fewer_live_records')
                    continue
                if any(collector.cov[s]['rejected'] or set(collector.cov[s]['reasons']) - {'duplicate_file', 'redacted'}
                       for s in (AG if group=='agy' else (group,))):
                    continue
                self.pending[month][group] = dict(roots=self.signature(group), as_of=self.p.now.isoformat(),
                                                  bucket=freeze(part))
            monthly[month] = sum(sum(part['agents'].values()) for part in using.values())
        return totals, monthly

    def commit(self):
        if self.ctx.args.no_save or self.p.zone == 'system-local':
            return
        for month, groups in self.pending.items():
            target = self.folder/(month+'.json')
            private_dir(self.folder)
            lock = self.folder/(month+'.lock')
            fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            try:
                previous = self.load(target)
                if target.exists() and (obj(previous).get('v') != 4 or not isinstance(previous.get('groups'), dict)
                                        or previous.get('policy') != self.ctx.scope_id()
                                        or previous.get('month') != month or previous.get('timezone') != self.p.zone):
                    self.ctx.notes.add('snapshot_preserved')
                    continue
                data = previous or dict(v=4, month=month, timezone=self.p.zone, policy=self.ctx.scope_id(), groups={})
                for name, part in groups.items():
                    if obj(data['groups'].get(name)).get('as_of', '') <= part['as_of']:
                        data['groups'][name] = part
                save_json(target, data)
                self.written += 1
            finally:
                os.close(fd)
                with contextlib.suppress(FileNotFoundError):
                    lock.unlink()
