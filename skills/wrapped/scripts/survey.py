"""The employee questionnaire. Source facts are selected here, never supplied by a writer."""
import datetime as dt
import re

from insights import BLOCK, NOISE, curiosity, eligible, private_line, public_line, quote_key
from support import Invalid, digest, safe_text

MOTIFS = ('tape','boat','light','pencil','cup','clock','book','kite','gear','radio','sprout','lens')
SLOTS = {'late':2,'repeat':3,'hurry':3,'session':4,'sequence':4,
         'compare':5,'wonder':5,'praise':6,'success':6,'voice':7,'excerpt':5}
HURRY = re.compile(r'进度|怎么样了|还要多久|什么时候能|快点|快一[点些]|赶得上|赶上|做好了吗|弄好了吗|抓紧|尽快|来得及|赶紧')
THANK = re.compile(r'^(?:谢谢(?:你|啦|了|啊)?|太棒了|做得好|辛苦(?:你)?了|真棒|干得漂亮|你真厉害|多亏了你|你做得真好)(?:[，。！,!. ]|$)|谢谢你帮')
DONE = re.compile(r'终于.{0,10}(?:能|好了|成了|可以|搞定|解决|过了|听见|做出|看见|修好|不用|跑通|完成|站稳|成功|通过|看到|找到了)|'
                  r'(?:成功了|做成了|修好了|搞定了|解决了|跑通了|通过了|调好了|清楚多了|这次.{0,8}(?:听得见|能用|能转|调得动))')
DOUBT = re.compile(r'并未|还没|没能|能否|能不能|不算|无法|并不|不是|还不能|不太|没办法|没有成功|如果|要是|假如|希望|但[是还]|失败|以为|是不是|[?？]|吗[。！!]?|怎么|为什么|何时|反话|讽刺')
VOICE = re.compile(r'再|改|试|换|还是|能不能|先|一点|请|帮我|我想|要不|要是|如果|只留|不要|别|让|希望|偏要|不如|想把|干脆|最好|不行|为什么')
CLEAN = re.compile(r'^[\u3400-\u9fffA-Za-z ，,。！!？?、…—]+$')
NUMBER_CLAIM = re.compile(r'[一二两三四五六七八九十百千]+(?:条|场|次|点钟|月|周后|份订单|名|个小时|分钟)|排名|占比|百分之|第[一二三四五六七八九十]|最多|最晚|最早|凌晨|这天|上周|昨天|去年|你说过|你说了|你当时|你已经|名人|像极了')
NO_REPLY = '因为不能说脏话所以我不能展示。'


def approved(s, limit, creative=False):
    """Writer replies are plain commentary only. Boss is a form of address, not a source identity."""
    if not isinstance(s,str) or not 2 <= len(s) <= limit or s!=safe_text(s,limit):
        return False
    text = s.replace('老板','').replace('员工','') if creative else s
    return bool(CLEAN.fullmatch(s) and not (BLOCK.search(text) or NOISE.search(text) or
                private_line(text) or NUMBER_CLAIM.search(text)))


def best_extras(c):
    """Keep at most a handful of non-identifying, full user lines per possible answer."""
    choices = {k:[] for k in ('hurry','praise','success','voice','wonder')}
    if not c:
        return choices
    for e in c.selected:
        if e.kind!='prompt' or not e.literal or not e.text or len(e.text)>56:
            continue
        if not (HURRY.search(e.text) or THANK.search(e.text) or DONE.search(e.text) or VOICE.search(e.text) or '假如' in e.text):
            continue
        if eligible(e)!=e.text:
            continue
        text=e.text
        kind = 'hurry' if HURRY.search(text) else ''
        if not DOUBT.search(text):
            if THANK.search(text):
                kind='praise'
            elif DONE.search(text):
                kind='success'
        if not kind and curiosity(text) and re.search('如果|假如|要是|会不会',text):
            kind='wonder'
        if not kind and VOICE.search(text) and 5<=len(text)<=36:
            kind='voice'
        if kind and len(choices[kind])<5 and not any(p['text']==text for p in choices[kind]):
            choices[kind].append(dict(date=c.period.day(e.when).isoformat(),text=text,excerpt=False))
    return choices


def material(d,c=None):
    ev=d.get('evidence',{})
    extras=best_extras(c)
    options=[]
    seen=set()

    def add(kind, points, count=0):
        if not points and kind!='late':
            return
        key=(kind,tuple(p['text'] for p in points))
        if key in seen:
            return
        seen.add(key)
        options.append(dict(ref='e'+str(len(options)+1), page=SLOTS[kind],kind=kind,points=points,count=count))

    available=ev.get('available',0)
    enough=available>=3
    if enough:
        if d.get('latest'):
            add('late',ev['night'])
        if d.get('quote') and ev['speech'] and not THANK.search(ev['speech'][0]['text']):
            add('repeat',ev['speech'],d['quote']['count'])
        for p in extras['hurry'][:2]:
            add('hurry',[p])
        if d.get('conversation') and len(ev['turns'])>=2:
            turns=ev['turns']
            kind='sequence' if ev['ordered'] else 'session'
            add(kind,[turns[0],turns[-1]],d['conversation']['count'])
            if len(turns)==3:
                add(kind,turns[1:],d['conversation']['count'])
        if ev['wonder'] and not ev['request'] and re.search(r'假如|如果|要是|假设|想象|会不会|有一天|会怎样',ev['wonder'][0]['text']):
            add('wonder',ev['wonder'])
        for p in extras['wonder'][:3]:
            add('wonder',[p])
        if d.get('timeline'):
            add('compare',[dict(d['timeline'][k],excerpt=False) for k in ('first','last')])
        for key in ('praise','success'):
            for p in extras[key][:2]:
                add(key,[p])
        # The nickname need not borrow the most repeated phrase. Offer other attested turns.
        if d['overview']['sessions']>=2:
            for p in ev['speech']+extras['voice']+ev['ask']+ev['busy']+ev['wonder']:
                if not p['excerpt'] and len(p['text'])>=4 and (VOICE.search(p['text']) or ev['speech']==[p]):
                    add('voice',[p])
    if not any(o['points'] and o['kind']!='voice' for o in options):
        # Never infer a change or a relationship between independent snippets.
        for p in ev.get('night',[])+ev.get('busy',[])+ev.get('other',[])+ev.get('turns',[])+ev.get('speech',[]):
            if p['text'] not in {o['points'][0]['text'] for o in options if o['points'] and o['kind']!='voice'}:
                add('excerpt',[p])
            if sum(o['kind']=='excerpt' for o in options)>=2:
                break
    return options


def brief(d,options):
    facts=dict(period=d['reportMeta']['periodKey'],overview=d['overview'],latest=d.get('latest'),options=options)
    return dict(ticket=digest(facts)[:24], **facts)


def accepts_positive(kind,text):
    return bool(not DOUBT.search(text) and (THANK if kind=='praise' else DONE).search(text))


def choose(d,options,answers):
    """Validate the references, never accept an outside quote, amount, time, route or illustration."""
    if not isinstance(answers,dict) or set(answers)!={'ticket','answers','alias','motif','echo','wish'}:
        raise Invalid('answer_format')
    if answers['ticket']!=brief(d,options)['ticket']:
        raise Invalid('stale_brief')
    rows=answers['answers']
    if not isinstance(rows,list) or len(rows)>6 or (not rows and options):
        raise Invalid('answer_count')
    index={o['ref']:o for o in options}
    picked=[]
    for row in rows:
        if not isinstance(row,dict) or set(row)!={'ref','line'} or not isinstance(row['ref'],str) or row['ref'] not in index:
            raise Invalid('answer_reference')
        opt=index[row['ref']]
        line=row['line']
        if not opt['points']:
            if line!='':
                raise Invalid('protected_answer')
            line=NO_REPLY
        elif not approved(line,26 if opt['kind']=='voice' else 56,True):
            raise Invalid('answer_text')
        picked.append(dict(opt,line=line))
    if any(o['kind']=='late' for o in options) and not any(o['kind']=='late' for o in picked):
        raise Invalid('missing_latest')
    return picked


def fallback(options):
    chosen=[]
    used=set()
    for page in range(2,8):
        rows=[o for o in options if o['page']==page]
        candidates=[o for o in rows if not any(p['text'] in used for p in o['points'])]
        if page==7:
            # A rules-only run can identify a repeated direction, never impersonate the writer.
            continue
        if not candidates:
            continue
        opt=candidates[0]
        if opt['kind']=='excerpt' and len(rows)>1:
            opt=dict(opt,points=[r['points'][0] for r in rows[:2]])
        kind=opt['kind']
        line={
            'late':'你这边刚发来一句，我这边的下班铃又变回了开机音。',
            'repeat':'我还没读到句号，手已经摸到快捷键了。',
            'hurry':'我和进度条对视了一下，决定先让它说。',
            'session':'我给这场对话翻了翻页，发现还得再翻。',
            'sequence':'我刚想收工，往下一看，进度条还有后半段。',
            'compare':'放在一起读，我才知道上回的问号还留着座位。',
            'wonder':'我翻完了员工手册，决定给想象力单开一页。',
            'praise':'这句请算作年终奖，我想多看一会儿。',
            'success':'我最喜欢这样的句号，读到这里就能松一口气。',
            'excerpt':'这份答卷很短，能核实的先留在这里。'
        }[kind]
        if not opt['points']:
            line=NO_REPLY
        chosen.append(dict(opt,line=line))
        used.update(p['text'] for p in opt['points'])
    return chosen


def assemble(d,options,answers=None):
    """Only the elected evidence survives this boundary. No candidate pool in the HTML."""
    if d['reportMeta']['version']==4:
        return d
    agent=answers is not None
    picked=choose(d,options,answers) if agent else fallback(options)
    alias=motif=echo=wish=''
    if agent:
        alias,motif,echo,wish=(answers[k] for k in ('alias','motif','echo','wish'))
        if not all(isinstance(v,str) for v in (alias,motif,echo,wish)):
            raise Invalid('answer_type')
    else:
        # Grounded, optional visual puns for the common CLI case. No invented nickname on weak evidence.
        for opt in options:
            if opt['kind']!='voice' or len(picked)<2:
                continue
            text=opt['points'][0]['text']
            cues=[
                (r'缩短|压缩|精简|短一点|收一点|收一收','字缝裁缝','tape','想让它再小一点，尺子先上班了。'),
                (r'换个角度|换个方向|转一转','旋转门','gear','同一件事，转过去又有另一面。'),
                (r'再改|改一版|再来一版|重写|重画','橡皮擦队长','pencil','刚写完的句号，转身又成了草稿。'),
                (r'能不能|会不会|为什么','问号捕手','lens','一句问话开了头，好奇心接着跑。')]
            for pattern,name,art,line in cues:
                if re.search(pattern,text):
                    alias,motif=name,art
                    picked.append(dict(opt,line=line))
                    break
            if alias:
                break
        if len(picked)>=3:
            for opt in reversed(picked):
                if opt['kind']!='repeat':
                    continue
                part=opt['points'][0]['text'].rstrip('。！？!?，,')
                candidate='明年再听到'+part+'，我还接着干，也记得给自己留个周末。'
                if (3<=len(part)<=13 and approved(part,13) and not re.search('[。！？!?]',part)
                        and approved(candidate,62,True)):
                    echo=part
                    wish=candidate
                    break
    cards=[dict(kind=x['kind'],count=x['count'],points=x['points'],line=x['line']) for x in picked]
    ev=d.get('evidence',{})
    out={k:v for k,v in d.items() if k in ('overview','sources','agents','diagnostic','reportMeta','label','year',
                                           'kind','toDate','live','source','latest')}
    out['reportMeta']=dict(d['reportMeta'],version=4)
    out['evidence']=dict(peak=ev.get('peak',''),peakCount=ev.get('peakCount',0),available=ev.get('available',0),
                         limited=ev.get('limited',False),route=[0]+[SLOTS[o['kind']]-1 for o in cards]+([7] if wish else []))
    out['survey']=dict(author='agent' if agent else 'local',cards=cards,alias=alias,motif=motif,echo=echo,wish=wish)
    return out


def validate(d,start,end):
    ev,s=d['evidence'],d['survey']
    cards=s['cards']
    def valid_day(value):
        try:
            date=dt.date.fromisoformat(value)
            return bool(end and start<=date<=end and date.isoformat()==value)
        except ValueError:
            return False
    if (ev['available']>d['live'] or ev['peak'] and not valid_day(ev['peak']) or
            ev['peakCount']>d['overview']['inputs'] or bool(ev['peak'])!=bool(ev['peakCount']) or
            s['author'] not in ('agent','local') or len(cards)>6 or not ev['available'] and cards):
        raise Invalid('invalid_survey')
    route=[0]
    seen=set()
    for card in cards:
        k,pts,n,line=(card[key] for key in ('kind','points','count','line'))
        if k not in SLOTS or SLOTS[k]-1<=route[-1] or n>d['live']:
            raise Invalid('survey_order')
        route.append(SLOTS[k]-1)
        if k in ('compare','sequence','session'):
            if len(pts)!=2 or pts[0]['text']==pts[1]['text'] or (k!='session' and pts[0]['date']>pts[1]['date']):
                raise Invalid('survey_pair')
            if k=='compare' and pts[0]['date']==pts[1]['date']:
                raise Invalid('survey_day')
        elif not (len(pts)==1 or k=='late' and not pts or k=='excerpt' and len(pts)==2):
            raise Invalid('survey_point')
        if k=='late' and (not d.get('latest') or pts and pts[0]['date']!=d['latest']['date']):
            raise Invalid('survey_time')
        if k in ('repeat','sequence','session'):
            if n<2:
                raise Invalid('survey_count')
        elif n:
            raise Invalid('survey_count')
        if k in ('praise','success') and not accepts_positive(k,pts[0]['text']):
            raise Invalid('survey_joy')
        if k=='repeat' and (pts[0]['excerpt'] or not quote_key(pts[0]['text'])):
            raise Invalid('survey_repeat')
        for p in pts:
            if not valid_day(p['date']) or not public_line(p['text']) or (p['text'] in seen and k!='voice'):
                raise Invalid('survey_evidence')
            seen.add(p['text'])
        if (not pts and line!=NO_REPLY) or (pts and not approved(line,26 if k=='voice' else 56,True)):
            raise Invalid('survey_comment')
    if 6 in route:
        if (not approved(s['alias'],10) or not re.fullmatch(r'[\u3400-\u9fff]{2,10}',s['alias']) or
                s['motif'] not in MOTIFS or s['alias'] in seen or s['alias'] in ('循环播放键','对话续杯王','气氛打气筒')):
            raise Invalid('survey_alias')
    elif s['alias'] or s['motif']:
        raise Invalid('orphan_alias')
    if s['wish']:
        echo=s['echo']
        if (not cards or not approved(s['wish'],62,True) or not approved(echo,13) or
                echo not in s['wish'] or not any(echo in text for text in seen) or
                not re.fullmatch(r'[^。！？!?]+[。！？!?]',s['wish'])):
            raise Invalid('survey_wish')
        route.append(7)
    elif s['echo']:
        raise Invalid('orphan_echo')
    if ev['route']!=route:
        raise Invalid('survey_route')
