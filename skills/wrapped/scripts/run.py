#!/usr/bin/env python3
"""AI 员工年度匿名调查。仅分析本地记录，不调用模型服务。"""
from collections import Counter
import json
from pathlib import Path
import sys

import build
import survey
from context import Context, LOCAL, NAMES, WEB, CORE, common_cli
from history import BAD
from partners import ranking
from sessions import collect, guard_output, stop
from support import Invalid, save_json, decode


def compose(ctx, c, history, stats):
    p, t = ctx.period, stats['totals']
    count = t['prompts_you_typed']
    empty = not count
    reasons = Counter()
    for cov in c.cov.values():
        reasons.update(cov['reasons'])
    incomplete = bool(set(reasons)-{'duplicate_file'} or ctx.notes or stats['logs_start'])
    status = 'partial' if incomplete else 'empty' if empty else 'ok'
    label = str(p.first.year)+'年' if p.yearly else '%d年%d月' % (p.first.year,p.first.month)
    notes = []
    if reasons['permission_denied']:
        notes.append('当前权限无法读取部分来源，可改用已获准的本地导出')
    if reasons['undated']:
        notes.append('%d 条记录缺少有效时间，未归期' % reasons['undated'])
    if reasons['redacted']:
        notes.append('已隐藏敏感或不可信文本')
    if reasons['ambiguous_mirror'] or 'snapshot_group_changed' in ctx.notes:
        notes.append('无法核对的镜像或旧归属已排除')
    if any(k.startswith(('sqlite','unsupported')) for k in reasons):
        notes.append('未确认的数据库或格式已跳过')
    if set(reasons)-{'duplicate_file','undated','redacted','ambiguous_mirror','permission_denied'}:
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
        notes.append('%d 条仅有日期，未参加时分比较' % stats['precision_counts']['day_only'])
    for source, field, unit in (('claude_code','cleanupPeriodDays',' 天'),('gemini_cli','sessionRetention','')):
        val = c.retention.get(source,{}).get(field)
        if val is not None and c.cov[source]['accepted']:
            notes.append('%s 保留设置 %s%s' % (NAMES[source], val, unit))

    sources = [dict(name=k, count=v, sessions=len(history.tool_sessions[k]), unlinked=v-history.linked[k])
               for k,v in sorted(t['by_agent'].items(),key=lambda pair:(-pair[1],pair[0]))]
    if c.imported:
        notes.append('含用户导入')
    if any(NAMES[s] in t['by_agent'] for s in NAMES if s not in CORE and s not in WEB) or any(
            fmt in ('chatgpt_web_tree','claude_export','deepseek_tree','agy_full')
            for v in c.cov.values() for fmt in v['format_ids']):
        notes.append('候选结构匹配，产品版本未核验')
    if not count:
        notes.append('可检查本期的来源权限、时间范围，或使用带角色和日期的导出')
    coverage = '。'.join(notes)+'。' if notes else ''
    valid = sum(v['valid'] for k,v in c.cov.items() if k!='imports')
    read = sum(v['read'] for k,v in c.cov.items() if k!='imports')
    missing = next((code for yes,code in (
        (reasons['permission_denied'],'permission'),
        (reasons['missing_session'],'session'),
        (reasons['undated'],'undated'),
        (reasons['partial_day_unknown'],'partial_day'),
        (valid and not sum(v['in_period'] for v in c.cov.values()),'period'),
        (reasons['io_error'],'io'),
        (any(k.startswith(('malformed','invalid','unsupported','unknown_','sqlite_')) for k in reasons),'format'),
        (reasons['no_recognized_input'],'role'),
        (reasons,'format'),(c.index,'scope')) if yes),'absent')
    if count:
        missing = ('history' if not stats['highlights']['live'] else
                   'protected' if not stats['highlights']['evidence']['available'] else 'visible')
    diagnostic = dict(code=missing,files=c.index,read=read,valid=valid,undated=reasons['undated'])
    if stats['highlights']['evidence']['limited']:
        notes.append('开放问题候选达到上限，仅比较前一部分')
        status = 'partial'
        coverage = '。'.join(notes)+'。'
    meta = dict(version=3, periodKey=p.key, state=status, coverageText=coverage,
                start=p.first.isoformat(), end=p.last.isoformat() if p.last else '',
                cutoff=p.end.astimezone(p.tz).isoformat(timespec='seconds'), timezone=p.zone)
    return dict(source='personal', kind=stats['period']['kind'], label=label, year=p.first.year,
                toDate=p.end<p.stop, sources=sources, agents=ranking(c), reportMeta=meta, diagnostic=diagnostic,
                overview=dict(inputs=count, sessions=t['sessions'], activeDays=t['active_days'],
                              unknownSession=stats['unknown_session_prompts']),
                **stats['highlights'])


def cli():
    ap = common_cli()
    ap.description=__doc__
    ap.set_defaults(standalone=True)
    editor=ap.add_mutually_exclusive_group()
    editor.add_argument('--brief',action='store_true',help='仅向本次调用返回筛选后的候选材料，不写文件')
    editor.add_argument('--answer-stdin',action='store_true',help='从标准输入读取当前 Agent 的 JSON 答卷，重新核对依据')
    ap.add_argument('--settings', action='store_true')
    ap.add_argument('--out')
    ap.add_argument('--data-out', help='optional private copy of the projected report JSON')
    ap.add_argument('--open', action='store_true')
    return ap


def execute(args, clock=None):
    ctx = Context(args, clock)
    # This report counts messages only. Keep repository analysis exclusive to sessions.py.
    ctx.policy.git = False
    if args.settings:
        return dict(period=ctx.period.key, timezone=ctx.period.zone, scope=ctx.policy.scope, people=ctx.policy.people,
                    config=ctx.policy.exists, enabled=[s for s in LOCAL if ctx.policy.enabled(s)],
                    imports=[s for s in NAMES if ctx.policy.enabled(s,'import')], git=False)
    c, history, stats = collect(ctx)
    facts,_ = build.validate(compose(ctx, c, history, stats))
    options=survey.material(facts,c)
    if args.brief:
        if args.open or args.data_out or args.out:
            raise Invalid('brief_is_read_only')
        return survey.brief(facts,options)
    answers=None
    if args.answer_stdin:
        if sys.stdin.isatty():
            raise Invalid('missing_answers')
        raw=sys.stdin.buffer.read(16385)
        if not raw or len(raw)>16384:
            raise Invalid('answer_size')
        answers=decode(raw)
        if not isinstance(answers,dict):
            raise Invalid('answer_format')
    data,_=build.validate(survey.assemble(facts,options,answers))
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
    info.update(history_saved=bool(history.written),snapshots_written=history.written)
    info['warnings'].extend(sorted(ctx.notes))
    return dict(**info, status='partial' if info['warnings'] else data['reportMeta']['state'],
                period_key=ctx.period.key, totals=stats['totals'], peak_hour=stats['peak_hour'],
                edition=data['survey']['author'], pages=8, visible_pages=len(data['evidence']['route']), coverage=data['reportMeta']['coverageText'],
                diagnostic=data['diagnostic'], live=data['live'], quotable=data['evidence']['available'])


if __name__ == '__main__':
    try:
        print(json.dumps(execute(cli().parse_args()), ensure_ascii=False, indent=1))
    except BAD as exc:
        sys.exit(stop(exc))
