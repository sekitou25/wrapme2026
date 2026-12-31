#!/usr/bin/env python3
"""Count approved local human inputs. See reference.md for format boundaries."""
from collections import Counter
import datetime as dt
import json
import sys

from adapters.discovery import memory_files, roots
from context import Context, LOCAL, NAMES, WEB, common_cli, computer_timezone
from history import History
from pipeline import Collector, ERRORS, reason
from statistics_io import (count_from, git_commits, phrase, prompts, text_stats, theme_shares,
                           manifest_path)
from support import Invalid, local_path, safe_text


def guard_output(ctx, path):
    p = local_path(path)
    roots = [r for group in ctx.roots.values() for r in group]+[ctx.imports, ctx.state]
    if ctx.sql_root:
        roots.append(local_path(ctx.sql_root))
    if (p in ctx.inputs or any(r in (p, *p.parents) for r in roots) or p.is_symlink()
            or p.suffix.lower() in ('.db','.sqlite','.vscdb','.jsonl','.zst')):
        raise Invalid('unsafe_output')
    return p


def detect(c, history):
    ctx = c.ctx
    months, plans = history.available(c)
    data = dict(config=c.policy.exists, computer_timezone=computer_timezone(),
                saved_timezone=c.policy.zone, saved_months=months, saved_plans=plans, coverage=c.cov)
    for source in LOCAL:
        cov = c.cov[source]
        available = []
        try:
            available = [safe_text(p.name, 60) for p in memory_files(ctx, source)]
        except ERRORS as exc:
            c.note(source, reason(exc))
        data[source] = None
        if cov['files'] or available:
            info = dict(installed=bool(cov['valid']), sessions=cov['files'], matched_sessions=cov['matched_sessions'],
                        oldest=cov['earliest'], newest=cov['latest'], memory_files_count=len(available),
                        memory_files=list(filter(None, available))[:15], **c.retention.get(source, {}))
            if source in c.history_since:
                info['typed_messages_since'] = c.history_since[source]
            if source == 'claude_code' and cov['earliest']:
                info['days_of_logs'] = (c.period.now.astimezone(c.period.tz).date()-dt.date.fromisoformat(cov['earliest'])).days
            data[source] = info
    data['imports'] = dict(files=c.cov['imports']['files'], providers={
        NAMES[s]: c.cov[s] for s in NAMES if c.cov[s]['files'] and
        (s in WEB or any(x in ('transcript','wrapped.chat.v1') for x in c.cov[s]['format_ids']))})
    data['notes'] = sorted(ctx.notes)
    return data


def streak(days):
    last, run, best = None, 0, 0
    for day in sorted(map(dt.date.fromisoformat, days)):
        run = run+1 if last and (day-last).days == 1 else 1
        best, last = max(best, run), day
    return best


def summarize(c, history):
    ctx = c.ctx
    b, monthly = history.combine(c)
    days = b['days']
    busiest = min(days, key=lambda k: (-days[k], k)) if days else None
    peak = max(b['hours'])
    weekdays = [0]*7
    for date, n in days.items():
        weekdays[dt.date.fromisoformat(date).weekday()] += n
    size = sum(b['agents'].values())
    sessions = len(b['sessions'])+b['legacy_sessions']
    longest = None
    if b['sessions']:
        n, start, end, project_name, tool = max(b['sessions'].values(), key=lambda v:v[0])
        if n:
            longest = dict(prompts=n, agent=tool, project=project_name, date=start,
                           days_open=(dt.date.fromisoformat(end)-dt.date.fromisoformat(start)).days+1)
    totals = dict(prompts_you_typed=size, sessions=sessions, active_days=len(days), by_agent=dict(b['agents'].most_common()),
                  longest_streak_days=streak(days), busiest_day=dict(date=busiest, prompts=days[busiest]) if busiest else None)
    phrases, first = Counter(), None
    for when, agent, _, body, _ in prompts(c):
        if first is None:
            first = dict(date=when[:10], agent=agent, text=body[:160])
        compact = phrase(body)
        if compact and safe_text(compact):
            phrases[compact] += 1
    sources, starts = {}, {}
    for s, cov in c.cov.items():
        if cov['state'] == 'disabled':
            sources[s] = 'turned off'
            continue
        sources[s] = {k: cov[k] for k in ('files','read','from_history')}
        sources[s].update(c.retention.get(s, {}))
        if s in NAMES and cov['accepted'] and cov['earliest'] and (
                dt.date.fromisoformat(cov['earliest'])-c.period.first).days > 7:
            starts[NAMES[s]] = cov['earliest']
        for note, count in cov['reasons'].items():
            ctx.notes.add('%s: %s (%d)' % (s, note, count))
    sources['imports'] = dict(sources['imports'], providers={NAMES[s]: sources[s] for s in WEB if c.cov[s]['files']}) \
        if isinstance(sources['imports'], dict) else 'turned off'
    result = dict(period=c.period.info(), sources=sources, coverage=c.cov, totals=totals,
                  months_from=history.used, logs_start=starts, hours_0_to_100=[
                      100 if peak and n == peak else min(99,round(n*100/(peak or 1))) for n in b['hours']],
                  peak_hour=b['hours'].index(peak) if peak else None, weekdays_mon_first=weekdays,
                  precision_counts=dict(hourly_n=sum(b['hours']), day_only=size-sum(b['hours'])),
                  unknown_session_prompts=b['unknown'], by_month=monthly if c.period.yearly else None,
                  by_day=None if c.period.yearly else dict(sorted(days.items())), longest_session=longest,
                  skills=[dict(name=k, uses=n) for k,n in b['skills'].most_common(15)],
                  projects=[dict(name=k, prompts=n, days=len(d), first=min(d,default=None), last=max(d,default=None))
                            for k,(n,d) in sorted(b['projects'].items(), key=lambda pair:-pair[1][0])[:40]],
                  models_by_sessions=dict(sorted(((k,len(v)) for k,v in b['models'].items()),
                                                key=lambda pair:-pair[1])[:6]),
                  repeated_phrases=[dict(text=k, count=n) for k,n in phrases.most_common(25) if n>=3],
                  first_prompt=first, projects_skipped=['[excluded]']*len(c.policy.skip),
                  tools_off=sorted(NAMES[s] for s in NAMES if not c.policy.enabled(s, 'import' if s in WEB else 'log')))
    if ctx.policy.git:
        try:
            result['git'] = git_commits(ctx, c.selected)
        except ERRORS as e:
            ctx.notes.add('git_'+reason(e))
    result['notes'] = sorted(ctx.notes)
    return result


def collect(ctx):
    collector = Collector(ctx).scan()
    hist = History(ctx)
    return collector, hist, summarize(collector, hist)


def cli():
    ap = common_cli()
    ap.add_argument('--detect', action='store_true')
    ap.add_argument('--count', action='append', default=[])
    ap.add_argument('--messages')
    ap.add_argument('--from', dest='saved')
    ap.add_argument('--chats')
    ap.add_argument('--themes', nargs=2)
    return ap


def execute(args, clock=None):
    ctx = Context(args, clock)
    if args.themes or args.saved:
        if args.saved and not args.count:
            raise Invalid('from_needs_count')
        roots(ctx)
        if args.themes:
            return theme_shares(*args.themes, ctx=ctx)
        return count_from(args.saved, args.count, ctx=ctx)
    c = Collector(ctx).scan()
    hist = History(ctx)
    if args.detect:
        return detect(c, hist)
    targets = [guard_output(ctx, p) for p in (args.messages, args.chats) if p]
    targets += [guard_output(ctx, manifest_path(p)) for p in targets]
    if len(set(targets)) != len(targets):
        raise Invalid('duplicate_output')
    counts = text_stats(c, args) if args.messages or args.chats or args.count else []
    if args.count:
        return dict(period=c.period.info()['label'], counts=counts,
                    notes=['Only available, safe prompts. Messages over 100 length units are excluded.'])
    res = summarize(c, hist)
    try:
        hist.commit()
    except ERRORS:
        ctx.notes.add('snapshot_write_failed')
    res['notes'] = sorted(ctx.notes)
    return res


def main():
    try:
        print(json.dumps(execute(cli().parse_args()), ensure_ascii=False, indent=1))
    except ERRORS as exc:
        sys.exit(stop(exc))


def stop(exc):
    print('wrapped:', reason(exc), file=sys.stderr)
    return 2 if isinstance(exc, ValueError) else 1


if __name__ == '__main__':
    main()
