#!/usr/bin/env python3
"""Validate the eight-page projection, then render it as an offline HTML file."""
import argparse
import base64
import datetime as dt
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import webbrowser

import survey
from context import NAMES
from insights import QUESTIONS, quote_key, question_for, curiosity, public_line
from topics import aligned, intent
from personality import MAKING, PROFILES, TITLE
from partners import display
from support import (MONTHS, Invalid, atomic, decode, local_path, private_things, read_json,
                     read_bytes, state_dir, CONTROL)

TEMPLATE = Path(__file__).resolve().parent.parent/'assets/template.html'
BLOCK = re.compile(r'(<script type="application/json" id="wrap-data">)(.*?)(</script>)', re.S)
SAMPLE = TEMPLATE.parents[3]/'examples/wrapped-demo.html'
# All free text is explicit. No raw conversations, runner state, previous plans or path fields.
POINT = dict(date=str,text=str,excerpt=bool)
MEMBERS = [dict(entry=int,scene=int,date=str)]
TOOL = dict(name=str,count=int,sessions=int,unlinked=int)
AGENTS = [dict(name=str,tool=str,count=int,sessions=int,ordinal=int)]
EVIDENCE = dict(route=[int],members=MEMBERS,available=int, limited=bool, peak=str, peakCount=int,
                busy=[POINT],ask=[POINT],night=[POINT],speech=[POINT],adjacent=[POINT],relation=str,
                turns=[POINT],oneDay=bool,ordered=bool,wonder=[POINT],request=bool,other=[POINT],mode=str,
                observation=dict(kind=str,body=str,count=int,sessions=int,days=int,lines=[POINT]))
SCHEMA = dict(
    diagnostic=dict(code=str,files=int,read=int,valid=int,undated=int),evidence=EVIDENCE,
    kind=str, label=str, year='year', source=str, toDate=bool,
    sources=[TOOL], agents=AGENTS,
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


# Current HTML receives only elected evidence. The v2/v3 schema remains an input decoder.
DISPLAY = {k:v for k,v in SCHEMA.items() if k in (
    'kind','label','year','source','toDate','sources','agents','diagnostic','reportMeta',
    'overview','live','latest')}
DISPLAY.update(evidence=dict(peak=str,peakCount=int,route=[int],available=int,limited=bool),
               survey=dict(author=str,alias=str,motif=str,echo=str,wish=str,
                           cards=[dict(kind=str,count=int,points=[POINT],line=str)]))


def template():
    page = TEMPLATE.read_text(encoding='utf-8')
    marker = '/* WRAPPED_ANNUAL */'
    if page.count(marker) != 1:
        raise Invalid('invalid_template')
    return page.replace(marker, TEMPLATE.with_name('annual.js').read_text(encoding='utf-8'))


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
        optional = {'question','latest','quote','conversation','timeline','portrait','evidence','diagnostic','agents'} if rule is SCHEMA else set()
        if rule is DISPLAY:
            optional = {'agents','latest','diagnostic'}
        if rule is TOOL:
            optional = {'sessions','unlinked'}  # older reports have only tool counters
        if rule is EVIDENCE:
            optional = {'members','route'}  # v3 reports made before adaptive navigation
        if set(rule)-set(value)-optional:
            raise Invalid('missing_field_'+path)
        return {k: project(v, rule[k], warnings, path+'.'+k) for k, v in value.items()
                if k in rule and not (k in optional and v is None)}
    if isinstance(rule, list) and isinstance(value, list) and len(value) <= (250000 if rule is MEMBERS or rule is AGENTS else 100):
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


def validate_evidence(d,start,end):
    """Only selected short excerpts, typed relationships and countable facts can reach the UI."""
    ev,diag=d.get('evidence'),d.get('diagnostic')
    if d['reportMeta']['version']==2:
        if ev or diag:
            raise Invalid('unexpected_evidence')
        return
    if not ev or not diag:
        raise Invalid('missing_evidence')
    live,total = d['live'],d['overview']['inputs']
    def valid_day(date):
        try:
            day = dt.date.fromisoformat(date)
            return end and start<=day<=end and date==day.isoformat()
        except ValueError:
            return False
    if (ev['available']>live or bool(total)!=bool(ev['peak']) or total and not valid_day(ev['peak'])
            or not int(bool(total))<=ev['peakCount']<=total
            or diag['code'] not in {'visible','protected','history','permission','session','undated',
                                    'partial_day','period','role','io','format','scope','absent'}
            or diag['read']>diag['files'] or bool(ev['available'])!=(diag['code']=='visible')
            or (total>0 and live==0)!=(diag['code']=='history')
            or (live>0 and not ev['available'])!=(diag['code']=='protected')):
        raise Invalid('invalid_evidence_summary')
    observation = ev['observation']
    for key in ('busy','ask','night','speech','adjacent','turns','wonder','other','lines'):
        lines = observation[key] if key=='lines' else ev[key]
        if len(lines)>min(ev['available'],{'turns':3,'lines':2,'other':2}.get(key,1)):
            raise Invalid('invalid_excerpt_count')
        if any(not valid_day(x['date']) or not public_line(x['text']) for x in lines):
            raise Invalid('unsafe_excerpt')
    def match(key,day):
        return not ev[key] or ev[key][0]['date']==day
    if not match('busy',ev['peak']) or not match('night',d.get('latest',{}).get('date')):
        raise Invalid('wrong_excerpt_day')
    q,quote,portrait = d.get('question'),d.get('quote'),d.get('portrait')
    ask = ev['ask']
    if 'route' in ev:
        route=ev['route']
        if (not route or route[0]!=0 or route!=sorted(set(route)) or route[-1]>7
                or not ev['available'] and route!=[0] or portrait and 7 not in route):
            raise Invalid('invalid_route')
    if 'members' in ev:
        rows=ev['members']
        prev=0
        day=''
        scenes=set()
        if (len(rows)!=(q['mentions'] if q else 0) or len(rows)>ev['available']
                or (q and (not ask or not any(row['date']==ask[0]['date'] for row in rows)))):
            raise Invalid('invalid_member_count')
        for row in rows:
            if (not prev<row['entry']<=live or not 1<=row['scene']<=min(row['entry'],d['overview']['sessions'])
                    or not valid_day(row['date']) or row['date']<day):
                raise Invalid('invalid_member')
            prev,day=row['entry'],row['date']
            scenes.add(row['scene'])
        if q and len(scenes)!=q['sessions']:
            raise Invalid('invalid_scene_count')
    if q:
        if (not ask or ask[0]['excerpt'] or
                (q['text']!=question_for(ask[0]['text'])
                 and (q['text']!=ask[0]['text'] or not intent(q['text'])))):
            raise Invalid('invalid_question_witness')
    elif ask and not intent(ask[0]['text']):
        raise Invalid('invalid_example_question')
    if (q and q['mentions']>ev['available'] or quote and quote['count']>ev['available']
            or d.get('timeline') and ev['available']<2):
        raise Invalid('inconsistent_evidence_counts')
    if quote and (not ev['speech'] or ev['speech'][0]['text']!=quote['text'] or ev['speech'][0]['excerpt']):
        raise Invalid('invalid_quote_witness')
    if not quote and ev['speech'] and (not quote_key(ev['speech'][0]['text']) or ev['speech'][0]['excerpt']):
        raise Invalid('invalid_single_quote')
    if ev['relation'] not in ('','before','after','same') or bool(ev['relation'])!=bool(ev['adjacent']):
        raise Invalid('invalid_adjacency')
    if ev['adjacent']:
        if not quote or ev['available']<2:
            raise Invalid('unpaired_context')
        a,b=ev['speech'][0]['date'],ev['adjacent'][0]['date']
        if (a>b and ev['relation']!='before') or (a<b and ev['relation']!='after'):
            raise Invalid('invalid_context_order')
    if (len(ev['turns'])>d.get('conversation',{}).get('count',1)
            or ev['oneDay'] and len({x['date'] for x in ev['turns']})>1):
        raise Invalid('invalid_turns')
    if (ev['wonder'] and not intent(ev['wonder'][0]['text'])
            or ev['request']!=bool(ev['wonder'] and intent(ev['wonder'][0]['text'])=='request')):
        raise Invalid('invalid_question_example')
    if d['curiosities'] and (not ev['wonder'] or [ev['wonder'][0]['text']]!=d['curiosities']):
        raise Invalid('invalid_curiosity_witness')
    if (len(ev['other'])!={'':0,'ordered':2,'same':2,'separate':2,'single':1}.get(ev['mode'])
            or ev['other'] and d.get('timeline')):
        raise Invalid('invalid_comparison')
    for lines in (ev['other'],ev['turns'],observation['lines']):
        dates=[x['date'] for x in lines]
        if dates!=sorted(dates) or len({x['text'] for x in lines})!=len(lines):
            raise Invalid('invalid_sequence')
    kind = observation['kind']
    if kind not in ('habit','single','scene','profile','') or bool(portrait)!=(kind=='profile'):
        raise Invalid('invalid_observation')
    if kind=='habit':
        if (not public_line(observation['body']) or not quote_key(observation['body'])
                or not 2<=observation['sessions']<=min(observation['count'],d['overview']['sessions'])
                or not 2<=observation['days']<=min(observation['count'],d['overview']['activeDays'])
                or observation['count']>ev['available'] or not quote):
            raise Invalid('invalid_habit')
    elif (observation['body'] or observation['count'] or observation['sessions'] or observation['days']
          or kind=='scene' and (len(observation['lines'])!=2 or len({x['date'] for x in observation['lines']})!=1)
          or kind=='single' and len(observation['lines'])!=1 or not kind and observation['lines']):
        raise Invalid('invalid_observation_fields')


def validate_ranking(d):
    tools = {s['name']: s for s in d['sources']}
    for tool in tools.values():
        if 'sessions' in tool or 'unlinked' in tool:
            if ('sessions' not in tool or 'unlinked' not in tool
                    or tool['sessions'] > min(d['overview']['sessions'], tool['count']-tool['unlinked'])
                    or bool(tool['sessions']) != (tool['count'] > tool['unlinked'])):
                raise Invalid('invalid_tool_sessions')
    remaining = {k: s['count'] for k,s in tools.items()}
    labels = set()
    total = 0
    for a in d.get('agents', []):
        tool = a['tool']
        label = (tool, a['name'], a['ordinal'])
        if (tool == 'Other' or tool not in tools or label in labels or not display(a['name'])
                or not 1 <= a['sessions'] <= min(a['count'], tools[tool].get('sessions', 0))
                or a['count'] > remaining[tool] or a['ordinal'] > len(d['agents'])):
            raise Invalid('invalid_agent')
        remaining[tool] -= a['count']
        labels.add(label)
        total += a['count']
    if total > d['live']:
        raise Invalid('invalid_agent_total')


def validate(data):
    warnings = set()
    current = isinstance(data,dict) and isinstance(data.get('reportMeta'),dict) and data['reportMeta'].get('version')==4
    if current and {'portrait','quote','hours'}.intersection(data):
        raise Invalid('unexpected_legacy_field')
    d = project(data, DISPLAY if current else SCHEMA, warnings)
    key = slug(d)
    meta, stats = d['reportMeta'], d['overview']
    if (meta['version'] not in (2,3,4) or meta['periodKey'] != key or d['source'] not in ('personal','sample')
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
    validate_ranking(d)
    hours = d.get('hours')
    latest, quote, q = d.get('latest'), d.get('quote'), d.get('question')
    if not current and (len(hours)!=24 or sum(hours)>live or bool(sum(hours))!=bool(latest)):
        raise Invalid('invalid_hours')
    if latest:
        try:
            instant = dt.datetime.strptime(latest['date']+' '+latest['time'], '%Y-%m-%d %H:%M:%S')
        except ValueError:
            raise Invalid('invalid_latest')
        candidates=live if current else hours[instant.hour]
        if (not end or not start<=instant.date()<=end or not 1<=latest['tied']<=candidates
                or instant.strftime('%H:%M:%S') != latest['time']):
            raise Invalid('invalid_latest')
    if current:
        survey.validate(d,start,end)
        return d, sorted(warnings)
    validate_evidence(d,start,end)
    if q and (meta['version']==2 and q['text'] not in QUESTIONS or not 2<=q['sessions']<=stats['sessions']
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
        linked = (line['topic'] in QUESTIONS and all(question_for(x['text'])==line['topic'] for x in (a,b)))
        if meta['version']==3 and not line['topic']:
            linked = aligned(a['text'],b['text'])
        if (not valid or not linked or quote_key(a['text'],56)==quote_key(b['text'],56)
                or any(not public_line(x['text']) for x in (a,b))):
            raise Invalid('invalid_timeline')
    portrait = d.get('portrait')
    if portrait:
        i = portrait['index']
        details=tuple(portrait[k] for k in ('title','celebrity','partner','joke','signal','reading'))
        if (i>=len(PROFILES) or (details!=PROFILES[i] and not (i==8 and details==PROFILES[8][:-2]+MAKING))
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
    if d['reportMeta']['version']!=4:
        d,_=validate(survey.assemble(d,survey.material(d)))
    page = template().replace('\r\n','\n').replace('\r','\n')
    names = {'Doubao':'豆包', 'Yuanbao':'腾讯元宝', 'Zhipu Qingyan':'智谱清言', 'Ernie':'文心一言', 'Other':'来源未知'}
    labels = {s['name']:names.get(s['name'],s['name']) for s in d['sources']}
    page = page.replace('/* WRAPPED_TOOL_LABELS */', json.dumps(labels, ensure_ascii=False), 1)
    if len(BLOCK.findall(page)) != 1 or page.count('<!-- WRAPPED_CSP -->') != 1:
        raise Invalid('invalid_template')
    blob = json.dumps(d, ensure_ascii=False, allow_nan=False, indent=1)
    for ch in '<>&\u2028\u2029':
        blob = blob.replace(ch, '\\u%04x' % ord(ch))
    page = BLOCK.sub(lambda m: m[1]+'\n'+blob+'\n'+m[3], page, count=1)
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
