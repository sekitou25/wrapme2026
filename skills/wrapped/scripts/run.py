#!/usr/bin/env python3
"""Offline Wrapped from approved sources. No prompts or account lookups."""
from collections import Counter, defaultdict
import datetime as dt
import json
from pathlib import Path
import re
import sys

import build
from context import Context, LOCAL, NAMES, WEB, CORE, common_cli
from history import BAD
from sessions import collect, guard_output, stop
from statistics_io import shares
from support import Invalid, obj, safe_text, save_json

TOPICS = {
    '测试': (r'单元测试|回归测试|测试用例|\b(?:pytest|unittest)\b', '补齐回归测试', '列出一个还没覆盖的场景'),
    '翻译': (r'翻译|译文|\btranslat(?:e|ion)\b', '整理翻译用语', '从一份译文里选出三个需要统一的术语'),
    '写作': (r'润色|改写|精简|文案|\brewrite\b', '完善一份文稿', '选出一段需要改写的文字'),
    '数据分析': (r'数据分析|透视表|统计分析|\bpandas\b', '复核分析口径', '记录一个指标的定义和分母'),
    '设计': (r'排版|视觉设计|交互设计|\bwireframe\b', '复核界面布局', '记录一个小屏幕上的布局问题'),
}


def themes(c):
    votes, sizes = defaultdict(Counter), Counter()
    evidence = defaultdict(list)
    for e in c.selected:
        if e.kind != 'prompt' or not e.session:
            continue
        sizes[e.session] += 1
        for title, (pattern, _, _) in TOPICS.items():
            if re.search(pattern, e.text, re.I):
                votes[e.session][title] += 1
                evidence[title].append((e.session, c.period.day(e.when)))
    by_topic = Counter()
    for sid, counts in votes.items():
        top = counts.most_common(2)
        if len(top) == 1 or top[0][1] > top[1][1]:
            title = top[0][0]
            if len(evidence[title]) >= 2:
                by_topic[title] += sizes[sid]
    cards = shares(by_topic) if len(by_topic) > 1 else []
    for item in cards:
        item.update(line='按会话归类，%d 条输入，占已分类的 %d 条。' %
                    (by_topic[item['title']], sum(by_topic.values())), private=True)
    return cards, evidence


def target_label(day, annual):
    return str(day.year)+'年' if annual else '%d年%d月' % (day.year,day.month)


def plan(ctx, hist, evidence):
    period, fields = ctx.period, ctx.policy.fields
    key = period.next.isoformat()[:4 if period.yearly else 7]
    target = target_label(period.next, period.yearly)
    goal = safe_text(fields.get('goal '+key), 120)
    source, reason, task = 'you', '', ''
    old = None
    if not ctx.args.live_only:
        for entry in hist.available()[1]:
            if entry['for'] not in (target, target_label(period.first, period.yearly)):
                continue
            page = obj(hist.load(ctx.state/entry['file']))
            candidate = obj(obj(page.get('plan')).get('goal'))
            if candidate.get('source') != 'you' or obj(page.get('reportMeta')).get('policyId') != ctx.plan_id():
                continue
            if entry['for'] == target:
                goal = goal or safe_text(candidate.get('text'), 120)
            else:
                old = safe_text(candidate.get('text'), 120)
    today = period.now.astimezone(period.tz).date()
    horizon_end = period.next.replace(year=period.next.year+1) if period.yearly else (
        (period.next+dt.timedelta(days=32)).replace(day=1))
    if today >= horizon_end:
        return None, None, old
    if not goal:
        ranked = sorted(evidence.items(), key=lambda pair: -len(pair[1]))
        if ranked and (len(ranked)==1 or len(ranked[0][1])>len(ranked[1][1])):
            title, matches = ranked[0]
            days, sessions = len({d for _,d in matches}), len({s for s,_ in matches})
            if len(matches) >= 3 and days >= 2 and sessions >= 2:
                _, goal, task = TOPICS[title]
                source = 'guess'
                reason = '推断依据为 %d 天内的 %d 个会话中，有 %d 条输入涉及%s。' % (days,sessions,len(matches),title)
    gave, drained = (safe_text(fields.get(k), 100) for k in ('gives energy','drains energy'))
    energy = dict(gave=[gave] if gave else [], drained=[drained] if drained else [], private=True) if gave or drained else None
    if not goal:
        return None, energy, old
    p = dict(nextLabel=target, goal={'text':goal, 'source':source}, private=True)
    when = max(today, period.next)+dt.timedelta(days=2)
    if when < horizon_end:
        label = '%d月%d日' % (when.month,when.day)
        if task:
            p.update(theme='建议先做一个小步骤', line=reason,
                     bets=[dict(title=goal, milestone='建议在'+label+'前'+task, why=reason)])
        p['start'] = dict(label='下一步建议', steps=[dict(when=label, task=task or '为这项目标写下一条可检查的完成标准',
                                                  line='建议日期，可自行调整。')])
    if reason and 'line' not in p:
        p['line'] = reason
    return p, energy, old


def compose(ctx, c, history, stats):
    p, t = ctx.period, stats['totals']
    count = t['prompts_you_typed']
    git = stats.get('git', {})
    empty = not count and not git.get('commits')
    reasons = Counter()
    for cov in c.cov.values():
        reasons.update(cov['reasons'])
    incomplete = bool(set(reasons)-{'duplicate_file'} or ctx.notes or stats['logs_start'])
    status = 'partial' if incomplete else 'empty' if empty else 'ok'
    label = target_label(p.first, p.yearly)
    dates = stats['period']['start'] + (' 至 '+stats['period']['end'] if stats['period']['end'] else '，刚开始')
    notes = [dates+' · '+p.zone]
    if reasons['undated']:
        notes.append('%d 条记录缺少有效时间，未归期' % reasons['undated'])
    if reasons['redacted']:
        notes.append('已隐藏敏感或不可信文本')
    if reasons['ambiguous_mirror'] or 'snapshot_group_changed' in ctx.notes:
        notes.append('无法核对的镜像或旧归属已排除')
    if any(k.startswith(('sqlite','unsupported')) for k in reasons):
        notes.append('未确认的数据库或格式已跳过')
    if set(reasons)-{'duplicate_file','undated','redacted','ambiguous_mirror'}:
        notes.append('部分来源或记录无法核实')
    for n in sorted(ctx.notes):
        if n.startswith('partial_snapshot_as_of_'):
            notes.append('复用的月内摘要截至 '+n[-10:])
    if any(': ' not in n and not n.startswith('partial_snapshot_as_of_') for n in ctx.notes):
        notes.append('部分历史或可选来源不可用')
    for tool, start in stats['logs_start'].items():
        notes.append(tool+' 自 '+start+' 起可见')
    if any(x.startswith('saved') for x in history.used.values()):
        notes.append('含已保存月摘要，文字分析仅含仍可读取的输入')
    if stats['precision_counts']['day_only']:
        notes.append('%d 条仅有日期，未计入小时图' % stats['precision_counts']['day_only'])
    for source, field, unit in (('claude_code','cleanupPeriodDays',' 天'),('gemini_cli','sessionRetention','')):
        val = c.retention.get(source,{}).get(field)
        if val is not None and c.cov[source]['accepted']:
            notes.append('%s 保留设置 %s%s' % (NAMES[source], val, unit))
    sources = list(t['by_agent']) + (['Git'] if git.get('commits') else [])
    if c.imported:
        notes.append('含用户导入')
    if any(NAMES[s] in sources for s in NAMES if s not in CORE and s not in WEB) or any(
            fmt in ('chatgpt_web_tree','claude_export','deepseek_tree','agy_full')
            for v in c.cov.values() for fmt in v['format_ids']):
        notes.append('候选结构匹配，产品版本未核验')
    coverage = '。'.join(notes)+'。'
    meta = dict(version=1, periodKey=p.key, asOf=p.now.isoformat(), state=status, language='zh',
                coverageText=coverage, policyId=ctx.plan_id())
    d = dict(source='personal', scope=ctx.policy.scope, name=ctx.policy.name,
             kind=stats['period']['kind'], label=label, year=p.first.year, toDate=p.end<p.stop,
             period=dates, sources=sources, reportMeta=meta)
    if empty:
        d['tagline'] = '本期未取得可统计的输入。'
        return d
    if count:
        d['tagline'] = '%d 个活跃日，记录到 %d 条输入。' % (t['active_days'],count)
        tiles = [(count,'本人输入'), (t['sessions'],'可识别会话'), (t['active_days'],'活跃日'),
                 (t['longest_streak_days'],'最长连续天数')]
        if stats['unknown_session_prompts']:
            tiles[1] = (len(t['by_agent']), '输入来源')
        d['numbers'] = dict(tiles=[dict(value=str(n),label=k) for n,k in tiles],
                            footnote=coverage, private=True)
        if stats['peak_hour'] is not None:
            d['numbers']['hours'] = stats['hours_0_to_100']
            d['numbers']['peakNote'] = '按输入发出时间统计，共 %d 条有小时记录。' % stats['precision_counts']['hourly_n']
        d['themes'], evidence = themes(c)
        if stats['skills']:
            d['skills'] = dict(top=stats['skills'][:5],line='来自本期可核对的技能调用记录。',private=True)
        elif len(t['by_agent']) > 1:
            d['flex'] = [dict(kind='list', title='各来源的输入次数', lead='来源分布', icon='bars', private=True,
                              items=[dict(label=k,value=v) for k,v in list(t['by_agent'].items())[:5]])]
        busiest = t['busiest_day']
        if t['active_days'] >= 2:
            d['moves'] = [dict(month=busiest['date'][5:], title='输入最集中的一天',
                               line='这天记录到 %d 条输入。' % busiest['prompts'],private=True)]
        next_plan, energy, old = plan(ctx, history, evidence)
        if next_plan:
            d['plan'] = next_plan
            meta['goalProvenance'] = next_plan['goal']['source']
        if energy:
            d['energy'] = energy
        if old:
            d['unfinished'] = dict(items=[dict(title=old, status='unknown', note='没有足以判断完成情况的直接证据。')], private=True)
        d['wrap'] = dict(line='后面是下一期建议。' if next_plan else '回顾仅覆盖可核对的记录。',private=True)
    if git.get('commits'):
        d.setdefault('tagline', '本期有 %d 次可核对提交。'%git['commits'])
        values = git['by_month'] if p.yearly else git['by_week_starting']
        d['code'] = dict(title='本地仓库提交', line='只统计匹配当前仓库作者的非合并提交。',
                         commits=git['commits'],repos=git['repos'],private=True,
                         series=[dict(label=k[-2:] if p.yearly else k[5:],value=v) for k,v in sorted(values.items())])
    return d


def cli():
    ap = common_cli(True)
    ap.add_argument('--settings', action='store_true')
    ap.add_argument('--out')
    ap.add_argument('--data-out', help='optional private projected JSON for the skill editor')
    ap.add_argument('--open', action='store_true')
    return ap


def execute(args, clock=None):
    ctx = Context(args, clock)
    if args.settings:
        return dict(period=ctx.period.key, timezone=ctx.period.zone, scope=ctx.policy.scope, people=ctx.policy.people,
                    config=ctx.policy.exists, enabled=[s for s in LOCAL if ctx.policy.enabled(s)],
                    imports=[s for s in NAMES if ctx.policy.enabled(s,'import')], git=ctx.policy.git)
    c, history, stats = collect(ctx)
    data = compose(ctx, c, history, stats)
    page = guard_output(ctx, args.out or Path.home()/'wrapped'/('wrapped-'+ctx.period.key+'.html'))
    if args.data_out:
        target = guard_output(ctx, args.data_out)
        if target.suffix != '.json' or target == page:
            raise Invalid('invalid_data_output')
        save_json(target, build.validate(data)[0])
    info = build.publish(data, page if args.out else None, not args.no_save, args.open, ctx.inputs)
    try:
        history.commit()
    except BAD:
        info['warnings'].append('snapshot_write_failed')
    info['warnings'].extend(sorted(ctx.notes))
    p = data.get('plan', {})
    return dict(**info, status='partial' if info['warnings'] else data['reportMeta']['state'],
                period_key=ctx.period.key, totals=stats['totals'], peak_hour=stats['peak_hour'],
                plan_cards=sum(map(bool, (p.get('goal') or data.get('energy'), p.get('bets'), p.get('stop'), p.get('start')))),
                coverage=data['reportMeta']['coverageText'])


if __name__ == '__main__':
    try:
        print(json.dumps(execute(cli().parse_args()), ensure_ascii=False, indent=1))
    except BAD as exc:
        sys.exit(stop(exc))
