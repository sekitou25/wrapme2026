"""Text outputs are derived only from reconciled, visible prompts."""
from collections import Counter, defaultdict
import datetime as dt
import math
import hashlib
import os
from pathlib import Path
import re
import subprocess

from context import NAMES
from history import project
from support import (HAN, UTC, Invalid, atomic, normalized, safe_text, read_bytes, units,
                     local_path, save_json, read_json)


def phrase(text):
    text = normalized(text).casefold()
    if HAN.search(text):
        compact = ''.join(re.findall(r'\w+', text))
        return compact if 2 <= len(compact) <= 18 else None
    parts = re.sub(r"[^\w\s'’-]", ' ', text).split()
    return ' '.join(parts) if 2 <= len(parts) <= 6 and not all(x.isdecimal() for x in parts) else None


class PhraseCount:
    def __init__(self, spec):
        if len(spec) > 1024 or not safe_text(spec):
            raise Invalid('invalid_phrase')
        self.spec = spec
        words = [x.strip() for x in normalized(spec).casefold().split('|') if x.strip()]
        if not words:
            raise Invalid('empty_phrase')
        self.patterns = [re.compile(r'\s+'.join(map(re.escape, s.split()))) for s in words]
        self.messages = self.whole = self.long = 0
        self.examples = []

    def add(self, day, agent, text):
        clean = normalized(text.replace('[pasted text]', ' ')).casefold().strip()
        def word(ch):
            return (ch.isalnum() or ch == '_') and not HAN.match(ch)
        for regex in self.patterns:
            for match in regex.finditer(clean):
                l, r = match.span()
                if l and word(clean[l]) and word(clean[l-1]):
                    continue
                if r < len(clean) and word(clean[r-1]) and word(clean[r]):
                    continue
                if units(clean) > 100 or len(clean) >= 4000:
                    self.long += 1
                    return
                self.messages += 1
                self.whole += any(p.fullmatch(clean.rstrip(' !?.,。？！…')) is not None for p in self.patterns)
                if len(self.examples) < 5:
                    self.examples.append(dict(date=day, agent=agent, text=text[:160]))
                return

    def result(self):
        return dict(phrase=self.spec, messages=self.messages, whole_message=self.whole,
                    left_out_long_messages=self.long, examples=self.examples)


def cell(value):
    value = value.replace('\\', '\\\\').replace('\n', '\\n').replace('\r', '\\r').replace('\t', '\\t')
    return "'"+value if value.lstrip().startswith(('=', '+', '-', '@', "'")) else value


def uncell(value):
    if value.startswith("'") and value[1:].lstrip().startswith(('=', '+', '-', '@', "'")):
        value = value[1:]
    return re.sub(r'\\([nrt\\])', lambda m: {'n':'\n','t':'\t','r':'\r','\\':'\\'}[m[1]], value)


def prompts(collector):
    for e in collector.selected:
        if e.kind == 'prompt' and e.text and e.text != '[image]':
            when = (e.when.astimezone(collector.period.tz).strftime('%Y-%m-%d %H:%M')
                    if isinstance(e.when, dt.datetime) else e.when.isoformat())
            yield when, NAMES[e.source], project(e.cwd), e.text, e.session


def manifest_path(path):
    p = local_path(path)
    return p.with_name(p.name+'.scope.json')


def write_projection(ctx, path, kind, lines):
    text = ''.join(lines)
    meta = dict(v=1, kind=kind, policy=ctx.plan_id(), sha256=hashlib.sha256(text.encode()).hexdigest())
    # Keep the legacy TSV shape. Write metadata first so a partial update fails closed.
    save_json(manifest_path(path), meta)
    atomic(path, text)


def read_projection(ctx, path, kind):
    p = ctx.policy
    try:
        meta = read_json(manifest_path(path), 2048)
    except FileNotFoundError:
        if p.allowlist or p.deny or p.off or p.skip or p.actors or p.scope == 'work only':
            raise Invalid('unscoped_export')
        meta = None  # Unrestricted CLI still accepts legacy TSV.
    else:
        if (not isinstance(meta,dict) or meta.get('v') != 1 or meta.get('kind') != kind
                or meta.get('policy') != ctx.plan_id()):
            raise Invalid('export_scope_changed')
    data = read_bytes(path)
    if meta is not None and hashlib.sha256(data).hexdigest() != meta.get('sha256'):
        raise Invalid('changed_export')
    return data.decode().splitlines()


def text_stats(collector, args):
    counters = [PhraseCount(x) for x in args.count]
    lines, chats = [], defaultdict(list)
    for when, agent, name, text, sid in prompts(collector):
        for counter in counters:
            counter.add(when[:10], agent, text)
        if args.messages:
            lines.append('\t'.join(map(cell, (when, agent, name, text)))+'\n')
        if args.chats and sid:
            chats[sid].append((when[:10], name, text))
    if args.messages:
        write_projection(collector.ctx, args.messages, 'messages', lines)
    if args.chats:
        order = sorted(chats.values(), key=lambda group: (-len(group), group[0][0]))
        total, big, n = sum(map(len, order)), [], 0
        while order and len(big) < 200 and n < total*.8:
            big.append(order.pop(0))
            n += len(big[-1])
        small = order if len(order) <= 40 else [order[int((i+.5)*len(order)/40)] for i in range(40)]
        weight = (total-n)/(sum(map(len, small)) or 1)
        lines = []
        for i, group in enumerate(big+small, 1):
            samples = group if len(group) <= 4 else [group[j*(len(group)-1)//3] for j in range(4)]
            excerpts = ' | '.join(x[2][:120] for x in samples)
            values = (str(i), '%.1f' % (len(group)*(1 if i <= len(big) else weight)), group[0][0], group[0][1], excerpts)
            lines.append('\t'.join(map(cell, values))+'\n')
        write_projection(collector.ctx, args.chats, 'chats', lines)
    return [c.result() for c in counters]


def count_from(path, specs, ctx):
    if not specs:
        raise Invalid('from_needs_count')
    counters = [PhraseCount(x) for x in specs]
    for line in read_projection(ctx, path, 'messages'):
        when, agent, _, body = map(uncell, line.split('\t', 3))
        day = dt.datetime.fromisoformat(when).date().isoformat()
        for c in counters:
            c.add(day, safe_text(agent, 40), safe_text(body))
    return dict(counts=[c.result() for c in counters], notes=['Counts use the exported projection.'])


def shares(counts):
    total = sum(counts.values())
    if not total:
        return []
    if not math.isfinite(total):
        raise Invalid('invalid_weight')
    exact = {k: v/total*100 for k,v in counts.items()}
    pct = {k:int(v) for k,v in exact.items()}
    for k in sorted(exact, key=lambda k: pct[k]-exact[k])[:100-sum(pct.values())]:
        pct[k] += 1
    return [dict(title=k, share=pct[k]) for k in sorted(counts, key=counts.get, reverse=True)]


def theme_shares(chats, labels, ctx):
    weights, used, counts = {}, set(), Counter()
    for line in read_projection(ctx, chats, 'chats'):
        idx, weight, *_ = line.split('\t')
        if not idx.isdecimal() or idx in weights or not math.isfinite(float(weight)) or float(weight) <= 0:
            raise Invalid('invalid_weight')
        weights[idx] = float(weight)
    for line in read_bytes(labels).decode().splitlines():
        idx, _, label = line.partition('\t')
        label = safe_text(label.strip(), 80)
        if label and idx in weights and idx not in used:
            used.add(idx)
            counts[label] += weights[idx]
    return dict(themes=shares(counts), chats_without_a_label=sorted(set(weights)-used, key=int))


def git_commits(ctx, selected):
    """Only inspect explicitly allowed local repositories, never paths from imports."""
    env = dict(PATH=os.environ.get('PATH', ''), GIT_TERMINAL_PROMPT='0', GIT_CONFIG_NOSYSTEM='1',
               GIT_CONFIG_GLOBAL=os.devnull, GIT_NO_LAZY_FETCH='1', GIT_ALLOW_PROTOCOL='',
               GIT_OPTIONAL_LOCKS='0', GIT_PAGER='cat')
    def git(root, *args):
        proc = subprocess.run(['git','-C',str(root),'-c','core.fsmonitor=false','--no-pager',*args],
                              capture_output=True, env=env, timeout=12, stdin=subprocess.DEVNULL)
        return proc.stdout.decode('utf8', 'replace').strip() if not proc.returncode else ''
    repos, seen, dates = {}, set(), defaultdict(list)
    for cwd in sorted({e.cwd for e in selected if e.kind == 'prompt' and e.mode not in ('import','history')
                       and e.source in ('codex','claude_code','gemini_cli') and e.cwd}):
        folder = Path(cwd)
        if not folder.is_absolute() or not any(p in (folder, *folder.parents) for p in ctx.policy.work):
            continue
        if not any(r.resolve() in (folder.resolve(), *folder.resolve().parents) for r in ctx.policy.work):
            continue
        top = git(folder, 'rev-parse', '--show-toplevel')
        common = git(folder, 'rev-parse', '--git-common-dir')
        if not top or not common or ctx.policy.skipped(top):
            continue
        common = (folder/common).resolve()
        if ctx.policy.skipped(str(common)) or not any(p.resolve() in common.parents for p in ctx.policy.work):
            continue
        repos[common] = Path(top)
    for common, top in repos.items():
        email = git(top, 'config', '--local', '--get', 'user.email')
        if not email or git(top, 'config', '--local', '--get-regexp', r'promisor|partialclone'):
            continue
        name = project(str(common.parent))
        for line in git(top, 'log', '--all', '--no-merges', '--no-show-signature', '--format=%H%x09%at%x09%ae').splitlines():
            fields = line.split('\t')
            if len(fields) != 3 or fields[2].casefold() != email.casefold() or fields[0] in seen:
                continue
            stamp = dt.datetime.fromtimestamp(int(fields[1]), UTC)
            if ctx.period.includes(stamp):
                seen.add(fields[0])
                dates[name].append(ctx.period.day(stamp))
    if not repos:
        ctx.notes.add('no_authorized_git_roots')
    days = [d for group in dates.values() for d in group]
    return dict(commits=len(days), repos=len(dates), by_month=Counter(d.isoformat()[:7] for d in days),
                by_week_starting=None if ctx.period.yearly else Counter(
                    (d-dt.timedelta(days=d.weekday())).isoformat() for d in days),
                top_repos=[dict(name=k, commits=len(v), first=min(v).isoformat(), last=max(v).isoformat())
                           for k,v in sorted(dates.items(), key=lambda pair: -len(pair[1]))[:10]])
