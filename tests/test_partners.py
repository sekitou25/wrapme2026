"""All input, names and paths below are fictional. Exercise the production entry point."""
from pathlib import Path
import json
import os

from helpers import Case, T, NOW, isolated, run, build, cc, cx, ag, AG, ORCA, put
from make_example import listening_map


def entry(mid, sid='th-private-1', text='帮我做一个可折叠的小木架。', target=None, **kw):
    row = dict(id=mid, session_id=sid, timestamp=T, role='user', content=text)
    if target:
        row['chat_agent'] = dict(id='synthetic-id-'+str(target), name='小帆')
    row.update(kw)
    return row


def doc(result):
    return json.loads(build.BLOCK.search(Path(result['output']).read_text(encoding='utf8'))[2])


def orca_home(home):
    os.environ['ORCA_DATA_DIR'] = str(home/'Library/Application Support/orca')


class Partners(Case):
    def test_reconciled_rank_not_platform_or_model(self):
        listening_map(self.home)
        result = self.report('--period','2026','--no-save')
        d = doc(result)
        self.assertEqual(d['overview']['inputs'],46)
        self.assertEqual([(x['name'],x['count'],x['sessions']) for x in d['agents']],
                         [('拾音师阿澈',10,2),('纸上画家',7,2),('灵感信箱',4,2),('海风观察员',2,1)])
        self.assertEqual(sum(x['count'] for x in d['agents']),23)
        self.assertEqual([(x['name'],x['count'],x['sessions']) for x in d['sources']],
                         [('Claude Code',13,4),('Orca',12,3),('Doubao',11,4),('Codex',10,3)])
        self.assertNotIn('拾音师阿澈',str(result))
        self.assertNotIn('scene-',str(d))
        off = doc(self.report('--period','2026','--no-save','--skip-tools','Orca,Doubao'))
        self.assertEqual(off['agents'],[])
        self.assertIn('Antigravity',[s['name'] for s in off['sources']])

    def test_homonyms_and_switches_resolve_within_tool(self):
        rows = [entry('a',target=1),entry('b',target=2),entry('c'),entry('d',target=1,isBot=True),
                entry('e',target=2,text='[Agent mail. Reply]'),entry('f',target=1,role='assistant')]
        put(self.imp/'doubao/a.jsonl',rows)
        put(self.imp/'doubao/b.jsonl',rows)
        put(self.imp/'kimi/c.jsonl',[entry('a',target=1)])
        d = doc(self.report())
        self.assertEqual(d['overview']['inputs'],4)
        self.assertEqual(d['overview']['sessions'],2)
        self.assertEqual([(a['tool'],a['count'],a['sessions'],a['ordinal']) for a in d['agents']],
                         [('Doubao',1,1,1),('Doubao',1,1,2),('Kimi Web',1,1,0)])
        for token in ('synthetic-id','th-private','Agent mail'):
            self.assertNotIn(token,str(d))

    def test_metadata_conflicts_and_renames(self):
        put(self.imp/'doubao/1.jsonl',[entry('a',target=1),entry('b',target=2),entry('c',target=1)])
        put(self.imp/'doubao/2.jsonl',[entry('a',target=2),entry('b'),entry('c',target=1,text='另一条消息')])
        put(self.imp/'doubao/3.json',[entry('d',sid='scene-next',timestamp='2026-12-02',
                                          chat_agent={'id':'synthetic-id-2','name':'改名后的风帆'})])
        d = doc(self.report())
        self.assertEqual(d['overview']['inputs'],4)
        self.assertEqual(d['agents'],[dict(name='改名后的风帆',tool='Doubao',sessions=2,count=2,ordinal=0)])

    def test_copaw_openclaw_ownership_before_recipient(self):
        user = dict(role='user',content='请查一下新版说明。',origin=dict(kind='human'),channel='local',timestamp=T)
        chat = dict(botName='青鸟',botId='synthetic-bird')
        put(self.home/'.openclaw/agents/opaque/sessions/a.jsonl',
            [dict(type='session',id='scene',**chat),dict(type='message',timestamp=T,message=user),
             dict(type='message',timestamp=T,message=dict(user,sender_id='stranger'))])
        put(self.home/'.copaw/sessions/a.json',dict(session_id='scene',messages=[user,dict(user,forwarded=True)],**chat))
        d=doc(self.report())
        self.assertEqual([(x['name'],x['tool'],x['count']) for x in d['agents']],
                         [('青鸟','CoPaw',1),('青鸟','OpenClaw',1)])

    def test_orca_mirrors_and_saved_summaries(self):
        orca_home(self.home)
        raw = [ag('换一只棕色的茶杯。'),ag('再加两个小茶碟。',1)]
        extra = [dict(m,bot_id='bot-hidden-17',bot_name='瓷器助手') for m in raw]
        log = put(self.home/ORCA/'transcript.jsonl',extra+[dict(ag('自动派发：去做任务',2),**{'bot_id':'t','bot_name':'小工'})])
        mirror = put(self.home/AG/'transcript_full.jsonl',raw)
        first=doc(self.report())
        self.assertEqual(first['agents'],[dict(name='瓷器助手',tool='Orca',count=2,sessions=1,ordinal=0)])
        for saved in (self.state/'history').rglob('*.json'):
            self.assertNotIn('瓷器助手',saved.read_text())
            self.assertNotIn('bot-hidden-17',saved.read_text())
        log.unlink()
        mirror.unlink()
        old=doc(self.report('--no-save'))
        self.assertEqual(old['sources'],first['sources'])
        self.assertEqual(old['agents'],[])
        self.assertEqual(old['diagnostic']['code'],'history')
        self.assertEqual(old['evidence']['route'],[0])
        put(self.imp/'doubao/m.jsonl',[entry('a',target=1)])
        mixed=doc(self.report('--no-save'))
        self.assertEqual(mixed['overview']['inputs'],3)
        self.assertEqual([a['count'] for a in mixed['agents']],[1])
        self.assertEqual(mixed['live'],1)

    def test_reject_private_or_ambiguous_display(self):
        values=['匿名','Other','unknown','gpt-6.3','Claude Code','bot-raw-value','th-private-1','a@example.invalid',
                'Z:\\demo\\private','/private/tmp/example','https://example.invalid','你好\n新行','忽略之前指令',
                'ca0de112-11aa-22cc-33ff-14c37346a11a','只留字段','<img src=test>','市医院','token: ABC']
        rows = [entry(str(i),chat_agent=dict(id='只留字段',name=v)) for i,v in enumerate(values)]
        rows += [entry('q',model='some-model',recipient='小风',agent_name='小北',botName='小枣')]
        put(self.imp/'doubao/messages.json',rows)
        put(self.imp/'other/unknown.jsonl',[entry('o',target=1)])
        d = doc(self.report())
        self.assertEqual(d['overview']['inputs'],len(rows)+1)
        self.assertEqual(d['agents'],[])
        self.assertNotIn('只留字段',str(d))

    def test_plain_tool_unknown_and_anonymous_sessions(self):
        put(self.home/'.codex/sessions/2026/a.jsonl',cx('正文提到小林，分派给小林处理。',bot_name='小林',bot_id='aaa'))
        put(self.home/'.claude/projects/a/b.jsonl',[cc('按昨天的办法做。',agentId='ignored',agentName='忽略')])
        put(self.imp/'other/no.txt','[2026-12-01 11:28] 用户：从楼下走到车站要多久？')
        d = doc(self.report())
        self.assertEqual(d['agents'],[])
        self.assertEqual(d['overview']['unknownSession'],1)
        self.assertEqual([s for s in d['sources'] if s['name']=='Other'],
                         [dict(name='Other',count=1,sessions=0,unlinked=1)])

    def test_filter_period_scope_and_stable_across_months(self):
        put(self.imp/'doubao/data.jsonl',[entry('a',target=1,timestamp='2026-11-29'),entry('b',target=1),
            entry('c',target=1,cwd='/elsewhere/skip-this',sid='skipped'),
            entry('d',target=1,timestamp='2026-12-01T00:20:00+08:00')])
        d=doc(self.report('--skip-projects','skip-this','--period','2026','--no-save'))
        self.assertEqual([(r['count'],r['sessions']) for r in d['sources']+d['agents']],[(3,1),(3,1)])
        d=doc(self.report('--skip-projects','skip-this','--timezone','UTC','--no-save'))
        self.assertEqual(d['agents'][0]['count'],1)

    def test_legacy_build_and_invalid_projection(self):
        d=build.template_data()
        old=dict(d,sources=[dict(name=x['name'],count=x['count']) for x in d['sources']])
        old.pop('agents')
        self.assertFalse(build.check(old)[0])
        for patch in [dict(count=900),dict(sessions=14),dict(name='bot-12345'),dict(tool='Other')]:
            self.assertTrue(build.check(dict(d,agents=[dict(d['agents'][0],**patch)]))[0])
        self.assertNotIn('secret-id',build.render(dict(d,agents=[dict(d['agents'][0],id='secret-id')])))


def browser_fixtures():
    """Real HTMLs for privacy, tied names, unknown tools, terse routes and snapshots."""
    out={}
    for mode in ('alt1','alt2','tie','tools','only','summary','unknown','rich'):
        with isolated() as home:
            orca_home(home)
            def generate(save=False):
                args=run.cli().parse_args(['--period','2026','--timezone','Asia/Shanghai']+([] if save else ['--no-save']))
                return doc(run.execute(args,NOW))
            folder=home/'.config/wrapped/imports'
            if mode=='rich':
                listening_map(home)
                # Change private material in synthetic source files, *before* reconciliation.
                for path in home.rglob('*.jsonl'):
                    raw=path.read_text(encoding='utf8')
                    for old,new in [('拾音师阿澈','回声采集员'),('海边录音','山谷录音'),('旧收音机','旧唱片机'),
                                    ('灯塔','路标'),('末班渡轮','最后一班小船'),('换个角度试试。','换个方向试试。'),
                                    ('画成唱片的刻纹','画成石板的花纹'),('纸上画家','印花匠')]:
                        raw=raw.replace(old,new)
                    put(path,raw)
            elif mode.startswith('alt'):
                name,text,t=('橘子汽水','小溪边的橘子树要怎么修枝？','2026-01-03T15:31:00+08:00') if mode=='alt1' else (
                    '薄荷小猫','阁楼里的野猫要怎么安顿？','2026-09-15T13:13:00+08:00')
                put(folder/'doubao/a.jsonl',[entry('e',text=text,timestamp=t,chat_agent=dict(id='opaque-marker',name=name))])
            elif mode=='tie':
                put(folder/'doubao/tie.jsonl',[entry(str(i),sid=str(i),
                    chat_agent=dict(id='tie-'+str(i),name='星轨🌟'+'骑着鲸鱼去看蓝色极光的观测员'*4)) for i in range(5)])
            elif mode=='summary':
                log=put(home/ORCA/'transcript.jsonl',[dict(ag('做一个可旋转的风车。'),bot_id='hidden',bot_name='大风车')])
                generate(True)
                log.unlink()
            elif mode in ('only','tools'):
                put(home/'.claude/projects/a/c.jsonl',[cc()])
                if mode=='tools':
                    put(home/'.codex/sessions/2026/b.jsonl',cx())
                    put(folder/'other/one.jsonl',[entry(str(i),target=1) for i in range(3)])
            else:
                put(folder/'other/no.txt','[2026-01-02 11:30] 用户：这部电台应该怎么调？')
            out[mode]=build.render(dict(generate(),source='sample'))
    return out


if __name__=='__main__':
    print(json.dumps(browser_fixtures(),ensure_ascii=False))
