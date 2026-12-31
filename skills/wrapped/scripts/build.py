#!/usr/bin/env python3
"""Validate the eight-page projection, then render it as an offline HTML file."""
import argparse
import base64
import datetime as dt
import hashlib
import html as html_lib
import json
from pathlib import Path
import re
import subprocess
import sys
import webbrowser

from context import NAMES
from insights import QUESTIONS, quote_key, question_for, curiosity
from personality import PROFILES, TITLE
from support import (MONTHS, Invalid, atomic, decode, local_path, private_things, read_json,
                     read_bytes, state_dir, CONTROL)

TEMPLATE = Path(__file__).resolve().parent.parent/'assets/template.html'
BLOCK = re.compile(r'(<script type="application/json" id="wrap-data">)(.*?)(</script>)', re.S)
SAMPLE = TEMPLATE.parents[3]/'examples/wrapped-demo.html'
# All free text is explicit. No raw conversations, runner state, previous plans or path fields.
SCHEMA = dict(
    kind=str, label=str, year='year', source=str, toDate=bool,
    sources=[dict(name=str,count=int)],
    reportMeta=dict(version=int, periodKey=str, state=str, start=str, end=str, cutoff=str,
                    coverageText=str, timezone=str),
    overview=dict(inputs=int, sessions=int, activeDays=int, unknownSession=int),
    live=int, hours=[int], question=dict(text=str,sessions=int,mentions=int,tied=int),
    latest=dict(date=str,time=str,tied=int), quote=dict(text=str,count=int,exact=int,tied=int),
    conversation=dict(count=int,topic=str,mentions=int,tied=int), curiosities=[str],
    timeline=dict(topic=str,first=dict(date=str,text=str),last=dict(date=str,text=str)),
    portrait=dict(index=int,title=str,celebrity=str,partner=str,joke=str,signal=str,reading=str,
                  sessions=int,days=int,count=int,brief=int,repeated=int,domains=int,secondary=str,tied=int)
)


def template():
    return TEMPLATE.read_text(encoding='utf-8')


def template_data():
    blocks = BLOCK.findall(read_bytes(SAMPLE).decode('utf-8'))
    if len(blocks)!=1:
        raise Invalid('invalid_sample')
    data = decode(blocks[0][1])
    if not isinstance(data,dict) or data.get('source')!='sample':
        raise Invalid('not_a_sample')
    return data


def project(value, rule, warnings, path='data'):
    if isinstance(rule, dict) and isinstance(value, dict):
        if set(value)-set(rule):
            warnings.add('unknown fields omitted')
        optional = {'question','latest','quote','conversation','timeline','portrait'} if rule is SCHEMA else set()
        if set(rule)-set(value)-optional:
            raise Invalid('missing_field_'+path)
        return {k: project(v, rule[k], warnings, path+'.'+k) for k, v in value.items()
                if k in rule and not (k in optional and v is None)}
    if isinstance(rule, list) and isinstance(value, list) and len(value) <= 100:
        return [project(item, rule[0], warnings, path+'[]') for item in value]
    if rule == 'year' and type(value) in (str, int):
        rule = str if isinstance(value, str) else int
    if rule is str and isinstance(value, str) and len(value) <= 2000:
        if CONTROL.search(value) or private_things(value):
            raise Invalid('private_or_unsafe_field_'+path)
        return value
    if rule is bool and isinstance(value, bool):
        return value
    if rule is int and type(value) is int and 0 <= value < 2**53:
        return value
    raise Invalid('invalid_type_'+path)


def slug(d):
    year, label = str(d.get('year', '')), d.get('label', '')
    if not re.fullmatch(r'[0-9]{4}', year) or year == '0000':
        raise Invalid('invalid_year')
    if d.get('kind') == 'year' and label in (year, year+'年'):
        return year
    if d.get('kind') == 'month':
        iso = re.fullmatch(r'(\d{4})-(\d{1,2})', label)
        ch = re.fullmatch(r'(\d{4})\s*年\s*(\d{1,2})\s*月', label)
        en = re.fullmatch(r'([A-Za-z]+)\s+(\d{4})', label)
        if (iso or ch) and (iso or ch)[1] == year:
            month = int((iso or ch)[2])
        elif en and en[2] == year:
            month = MONTHS.get(en[1].casefold(), 0)
        else:
            month = 0
        if 1 <= month <= 12:
            return '%s-%02d' % (year, month)
    raise Invalid('invalid_period_label')


def validate(data):
    warnings = set()
    d = project(data, SCHEMA, warnings)
    key = slug(d)
    meta, stats = d['reportMeta'], d['overview']
    if (meta['version'] != 2 or meta['periodKey'] != key or d['source'] not in ('personal','sample')
            or meta['state'] not in ('ok','partial','empty') or not meta['timezone']):
        raise Invalid('invalid_report_metadata')
    try:
        start = dt.date.fromisoformat(meta['start'])
        end = dt.date.fromisoformat(meta['end']) if meta['end'] else None
        stop = dt.datetime.fromisoformat(meta['cutoff'])
    except ValueError:
        raise Invalid('invalid_date')
    if (not start.isoformat().startswith(key+'-') or start.day!=1 or (d['kind']=='year' and start.month!=1)
            or stop.tzinfo is None or (end and (end<start or not end.isoformat().startswith(key+'-')))):
        raise Invalid('invalid_period')
    total, live = stats['inputs'], d['live']
    seen = {s['name'] for s in d['sources']}
    if (len(seen)!=len(d['sources']) or not seen.issubset(NAMES.values())
            or any(s['count']==0 for s in d['sources']) or sum(s['count'] for s in d['sources'])!=total
            or stats['sessions']+stats['unknownSession']>total or stats['activeDays']>total
            or total and (not end or not stats['activeDays'] or meta['state']=='empty')
            or end and stats['activeDays']>(end-start).days+1 or live>total):
        raise Invalid('invalid_overview')
    hours = d['hours']
    latest, quote, q = d.get('latest'), d.get('quote'), d.get('question')
    if len(hours)!=24 or sum(hours)>live or bool(sum(hours))!=bool(latest):
        raise Invalid('invalid_hours')
    if latest:
        try:
            instant = dt.datetime.strptime(latest['date']+' '+latest['time'], '%Y-%m-%d %H:%M:%S')
        except ValueError:
            raise Invalid('invalid_latest')
        if (not start<=instant.date()<=end or not 1<=latest['tied']<=hours[instant.hour]
                or instant.strftime('%H:%M:%S') != latest['time']):
            raise Invalid('invalid_latest')
    if q and (q['text'] not in QUESTIONS or not 2<=q['sessions']<=stats['sessions']
              or not q['sessions']<=q['mentions']<=live or not 1<=q['tied']<=live//q['sessions']):
        raise Invalid('invalid_question')
    if quote and (not quote_key(quote['text']) or not 2<=quote['count']<=live
                  or not 1<=quote['exact']<=quote['count'] or not 1<=quote['tied']<=live//quote['count']):
        raise Invalid('invalid_quote')
    conversation = d.get('conversation')
    if conversation and (not 2<=conversation['count']<=live or not 1<=conversation['tied']<=live//conversation['count']
                         or (conversation['topic'] and (conversation['topic'] not in QUESTIONS
                             or not 2<=conversation['mentions']<=conversation['count']))
                         or (not conversation['topic'] and conversation['mentions'])):
        raise Invalid('invalid_conversation')
    if len(d['curiosities'])>min(live,3) or not all(curiosity(text) for text in d['curiosities']):
        raise Invalid('invalid_curiosity')
    line = d.get('timeline')
    if line:
        a,b = line['first'],line['last']
        try:
            valid = live>=2 and start<=dt.date.fromisoformat(a['date'])<dt.date.fromisoformat(b['date'])<=end
        except (ValueError,TypeError):
            valid = False
        if (not valid or line['topic'] not in QUESTIONS or quote_key(a['text'],56)==quote_key(b['text'],56)
                or any(not quote_key(x['text'],56) or question_for(x['text'])!=line['topic'] for x in (a,b))):
            raise Invalid('invalid_timeline')
    portrait = d.get('portrait')
    if portrait:
        i = portrait['index']
        if (i>=len(PROFILES) or tuple(portrait[k] for k in ('title','celebrity','partner','joke','signal','reading'))!=PROFILES[i]
                or not 2<=portrait['sessions']<=min(stats['sessions'],portrait['count'])
                or not 2<=portrait['days']<=portrait['count'] or not 3<=portrait['count']<=live
                or portrait['brief']>portrait['count']
                or not (int(portrait['count']>portrait['sessions'])<=portrait['repeated']
                        <=min(portrait['sessions'],portrait['count']-portrait['sessions']))
                or not 1<=portrait['tied']<=len(PROFILES)
                or portrait['secondary'] not in (TITLE-{portrait['title']})|{''}
                or (i==10 and portrait['domains']<3)):
            raise Invalid('invalid_portrait')
    return d, sorted(warnings)


def check(data):
    try:
        return [], validate(data)[1]
    except Invalid as exc:
        return [str(exc)], []


def csp_hash(body):
    return "'sha256-" + base64.b64encode(hashlib.sha256(body.encode()).digest()).decode() + "'"


def render(data):
    d, _ = validate(data)
    page = template().replace('\r\n','\n').replace('\r','\n')
    if len(BLOCK.findall(page)) != 1 or page.count('<!-- WRAPPED_CSP -->') != 1:
        raise Invalid('invalid_template')
    blob = json.dumps(d, ensure_ascii=False, allow_nan=False, indent=1)
    for ch in '<>&\u2028\u2029':
        blob = blob.replace(ch, '\\u%04x' % ord(ch))
    page = BLOCK.sub(lambda m: m[1]+'\n'+blob+'\n'+m[3], page, count=1)
    title = ('合成示例 · ' if d['source']=='sample' else '')+'WrapMe '+d['reportMeta']['periodKey']+' · '+('这一年' if d['kind']=='year' else '这个月')+'，AI 眼里的你'
    page = page.replace('<title>Wrapped</title>', '<title>'+html_lib.escape(title)+'</title>', 1)
    scripts = re.findall(r'<script>(.*?)</script>', page, re.S)
    styles = re.findall(r'<style>(.*?)</style>', page, re.S)
    if len(scripts) != 1 or len(styles) != 1 or decode(BLOCK.search(page)[2]) != d:
        raise Invalid('failed_roundtrip')
    policy = ("default-src 'none'; base-uri 'none'; form-action 'none'; object-src 'none'; "
              "connect-src 'none'; frame-src 'none'; img-src data:; script-src "+csp_hash(scripts[0])+
              "; style-src "+csp_hash(styles[0])+"; style-src-attr 'none'; font-src 'none'")
    return page.replace('<!-- WRAPPED_CSP -->',
                        '<meta http-equiv="Content-Security-Policy" content="'+policy+'">', 1)


def build(d, out):
    atomic(out, render(d))


def open_page(path):
    try:
        if sys.platform == 'darwin':
            return subprocess.run(['/usr/bin/open', str(path)], timeout=8, stdin=subprocess.DEVNULL,
                                  capture_output=True).returncode == 0
        return webbrowser.open(path.as_uri())
    except (OSError, subprocess.SubprocessError, webbrowser.Error):
        return False


def publish(data, out=None, save=True, show=False, inputs=()):
    d, warnings = validate(data)
    key = 'example' if d['source']=='sample' else slug(d)
    target = local_path(out or Path.home()/'wrapped'/('wrapped-'+key+'.html'))
    if not out and not d['overview']['inputs'] and target.exists():
        target = target.with_name('wrapped-'+key+'-coverage.html')
    if (target in inputs or target in (TEMPLATE,SAMPLE) or target.suffix.lower() not in ('.html','.htm')
            or local_path(state_dir()) in target.parents):
        raise Invalid('unsafe_output')
    build(d, target)
    # Only the aggregate month writer in history.py persists data outside the report.
    opened = open_page(target) if show else False
    if show and not opened:
        warnings.append('viewer_unavailable')
    return dict(output=str(target), history_saved=False, opened=opened, warnings=warnings)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('data', nargs='?')
    ap.add_argument('--out')
    for flag in ('open','check','sample','no-save'):
        ap.add_argument('--'+flag, action='store_true')
    args = ap.parse_args()
    if bool(args.data) == bool(args.sample):
        ap.error('give a data file or --sample')
    try:
        d = template_data() if args.sample else read_json(args.data)
        checked, warnings = validate(d)
        if args.check:
            for w in warnings:
                print('warning:', w)
            print('ok')
            return 0
        info = publish(checked, args.out, not args.no_save, args.open,
                       [local_path(args.data)] if args.data else [])
        for w in sorted(set(warnings+info['warnings'])):
            print('warning:', w)
        print('built', info['output'])
        return 0
    except (ValueError, OSError, RecursionError) as exc:
        print('error:', str(exc) if isinstance(exc, Invalid) else 'invalid input or output', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
