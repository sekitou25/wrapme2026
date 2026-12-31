#!/usr/bin/env python3
"""Validate and publish one offline Wrapped. No telemetry or template downloads."""
import argparse
import base64
import hashlib
import html as html_lib
import json
import math
from pathlib import Path
import re
import subprocess
import sys
import webbrowser

from support import (MONTHS, Invalid, atomic, decode, local_path, obj, private_things, read_json,
                     save_json, state_dir, units, CONTROL)

TEMPLATE = Path(__file__).resolve().parent.parent/'assets/template.html'
BLOCK = re.compile(r'(<script type="application/json" id="wrap-data">)(.*?)(</script>)', re.S)
ICONS = {'bars','branch','list','cal','star','bolt','eye','pair','compass','sun'}
PRIV = {'private': bool}


def card(**fields):
    return {**PRIV, **fields}


SERIES = [dict(label=str, value='number')]
# Only this projection reaches history and HTML. Types are independent of sample data.
SCHEMA = dict(
    name=str, kind=str, label=str, year='year', source=str, period=str, scope=str,
    tagline=str, sources=[str], toDate=bool,
    numbers=card(tiles=[card(value='value', label=str)], hours=['number'], peakNote=str, footnote=str),
    themes=[card(title=str, share='number', line=str)], quote=card(text=str, by=str, when=str, line=str),
    signature=card(title=str, count='number', line=str), promotion=card(title=str, line=str),
    moves=[card(month=str, title=str, line=str)],
    code=card(title=str, line=str, commits=int, repos=int, series=SERIES, top=[dict(name=str, commits=int)]),
    partner=card(name=str, line=str), awards=[card(name=str, award=str)],
    skills=card(top=[dict(name=str, uses=int)], line=str),
    flex=[card(kind=str, lead=str, title=str, line=str, source=str, icon=str, total='value', series=SERIES,
               items=[dict(label=str, value='value')], value='value', unit=str)],
    unfinished=card(label=str, items=[dict(title=str, status=str, note=str)]),
    unnoticed=card(title=str, line=str, groups=[dict(label=str, items=[str])]),
    wrap=card(line=str), energy=card(gave=[str], drained=[str], title=str, line=str),
    automate=[card(task=str, how=str)],
    plan=card(nextLabel=str, goal=dict(text=str, source=str), loves=str, theme=str, line=str,
              bets=[dict(title=str, milestone=str, why=str)], stop=[str], habits=[str],
              start=dict(label=str, steps=[dict(when=str, task=str, line=str)])),
    reportMeta=dict(version=int, periodKey=str, asOf=str, state=str, coverageText=str,
                    policyId='digest', goalProvenance=str, language=str, synthetic=bool)
)


def template():
    return TEMPLATE.read_text(encoding='utf-8')


def template_data():
    return decode(BLOCK.search(template())[2])


def project(value, rule, warnings, path='data'):
    if isinstance(rule, dict) and isinstance(value, dict):
        if set(value)-set(rule):
            warnings.add('unknown fields omitted')
        return {k: project(v, rule[k], warnings, path+'.'+k) for k, v in value.items()
                if k in rule and v is not None}
    if isinstance(rule, list) and isinstance(value, list) and len(value) <= 100:
        return [project(item, rule[0], warnings, path+'[]') for item in value]
    if rule == 'digest' and isinstance(value,str) and re.fullmatch('[a-f0-9]{64}', value):
        return value
    if rule in ('year', 'value') and type(value) in (str, int, float):
        rule = str if isinstance(value, str) else 'number'
    if rule is str and isinstance(value, str) and len(value) <= 2000:
        if CONTROL.search(value) or private_things(value):
            raise Invalid('private_or_unsafe_field_'+path)
        return value
    if rule is bool and isinstance(value, bool):
        return value
    if rule is int and type(value) is int and 0 <= value < 2**53:
        return value
    if rule == 'number' and type(value) in (int, float) and 0 <= value < 2**53 and math.isfinite(value):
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
    if not d.get('name') or len(d['name']) > 64:
        raise Invalid('invalid_name')
    key = slug(d)
    if d.get('source', 'personal') not in ('personal', 'sample'):
        raise Invalid('invalid_source')
    if d.get('scope', 'work and personal') not in ('work only', 'work and personal'):
        raise Invalid('invalid_scope')
    meta = d.get('reportMeta', {})
    if meta.get('periodKey', key) != key or meta.get('state', 'ok') not in ('ok', 'partial', 'empty'):
        raise Invalid('invalid_report_metadata')
    if 'policyId' in meta and not re.fullmatch('[a-f0-9]{64}', meta['policyId']):
        raise Invalid('invalid_policy')
    numbers = d.get('numbers', {})
    if 'hours' in numbers and (len(numbers['hours']) != 24 or max(numbers['hours']) > 100):
        raise Invalid('invalid_hours')
    if len(numbers.get('tiles', [])) not in (0,4):
        warnings.add('nonstandard tile count')
    if d.get('themes') and abs(sum(t.get('share',0) for t in d['themes']) - 100) > 2:
        warnings.add('theme shares differ from 100')
    if any(t.get('share',0) > 100 for t in d.get('themes', [])):
        raise Invalid('invalid_share')
    if units(d.get('quote',{}).get('text','')) >= 20:
        warnings.add('long quote')
    if d.get('code') and (not d['code'].get('title') or 'commits' not in d['code']):
        raise Invalid('invalid_code_card')
    for f in d.get('flex', []):
        if f.get('kind') not in ('chart', 'stat', 'list') or f.get('icon','bars') not in ICONS:
            raise Invalid('invalid_flex')
    for item in d.get('unfinished',{}).get('items', []):
        if item.get('status') not in ('unknown','quiet','done','dropped','progress') or not item.get('title'):
            raise Invalid('invalid_status')
    plan = d.get('plan', {})
    goal = plan.get('goal', {})
    if goal and (not goal.get('text') or goal.get('source') not in ('you','guess')):
        raise Invalid('invalid_goal')
    if not plan and not meta:
        warnings.add('review only')
    if plan and not goal:
        warnings.add('no goal')
    steps = plan.get('start',{}).get('steps',[])
    if any(not step.get('task') or not step.get('when') for step in steps):
        raise Invalid('invalid_step')
    for bet in plan.get('bets',[]):
        if not bet.get('title'):
            raise Invalid('invalid_bet')
        if not bet.get('milestone'):
            warnings.add('missing milestone')
    for source, limits in ((d, {'moves':4, 'awards':3, 'themes':5, 'flex':1, 'automate':3}),
                           (plan, {'bets':3,'stop':3,'habits':3}), (plan.get('start',{}), {'steps':4}),
                           (d.get('code',{}), {'top':4,'series':12}), (d.get('skills',{}), {'top':5}),
                           (d.get('energy',{}), {'gave':4,'drained':4}), (d.get('unfinished',{}), {'items':5})):
        for field, maximum in limits.items():
            if len(source.get(field,[])) > maximum:
                warnings.add('display limit '+field)
    if d.get('skills',{}).get('top') and d.get('flex'):
        warnings.add('skills hides flex')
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
    if 'reportMeta' in d:
        d['reportMeta'].pop('policyId', None)
    page = template().replace('\r\n','\n').replace('\r','\n')
    if len(BLOCK.findall(page)) != 1 or page.count('<!-- WRAPPED_CSP -->') != 1:
        raise Invalid('invalid_template')
    blob = json.dumps(d, ensure_ascii=False, allow_nan=False, indent=1)
    for ch in '<>&\u2028\u2029':
        blob = blob.replace(ch, '\\u%04x' % ord(ch))
    page = BLOCK.sub(lambda m: m[1]+'\n'+blob+'\n'+m[3], page, count=1)
    title = 'Example Wrapped' if d.get('source') == 'sample' else d['label']+' Wrapped'
    page = page.replace('<title>Wrapped</title>', '<title>'+html_lib.escape(title)+'</title>', 1)
    scripts = re.findall(r'<script>(.*?)</script>', page, re.S)
    styles = re.findall(r'<style>(.*?)</style>', page, re.S)
    if len(scripts) != 1 or len(styles) != 1 or decode(BLOCK.search(page)[2]) != d:
        raise Invalid('failed_roundtrip')
    policy = ("default-src 'none'; base-uri 'none'; form-action 'none'; object-src 'none'; "
              "connect-src 'none'; frame-src 'none'; img-src data:; script-src "+csp_hash(scripts[0])+
              "; style-src 'unsafe-inline'; style-src-elem "+csp_hash(styles[0])+"; style-src-attr 'unsafe-inline'")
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
    sample = d.get('source') == 'sample'
    key = 'example' if sample else slug(d)
    target = local_path(out or Path.home()/'wrapped'/('wrapped-'+key+'.html'))
    empty = obj(d.get('reportMeta')).get('state') == 'empty' or (
        d.get('reportMeta') and not d.get('numbers') and not d.get('code'))
    if not out and empty and target.exists():
        target = target.with_name('wrapped-'+key+'-coverage.html')
    hist = local_path(state_dir()/'history'/(key+'.json'))
    if target in inputs or target == hist or target.suffix.lower() not in ('.html', '.htm'):
        raise Invalid('unsafe_output')
    build(d, target)
    saved = False
    if save and not sample and not empty:
        try:
            save_json(hist, d)
            saved = True
        except (OSError, Invalid):
            warnings.append('history_write_failed')
    opened = open_page(target) if show else False
    if show and not opened:
        warnings.append('viewer_unavailable')
    return dict(output=str(target), history_saved=saved, opened=opened, warnings=warnings)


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
