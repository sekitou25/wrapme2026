import datetime as dt
import json
from pathlib import Path
import os
from unittest.mock import patch

from helpers import Case, sample, NOW, PERIOD, T, cc, cx, ag, AG, ORCA, BRAIN, put, build
from context import Period
from adapters import discovery


class Workflow(Case):
    def test_exact_scenario_and_switches(self):
        sample(self.home)
        for result in (self.report(), self.report()):
            t = result['totals']
            self.assertEqual((t['prompts_you_typed'],t['sessions'],t['active_days'],t['longest_streak_days']), (6,4,2,2))
            self.assertEqual(t['by_agent'], {'Orca':3,'Claude Code':1,'Codex':1,'Doubao':1})
            self.assertEqual(result['peak_hour'],9)
            self.assertIn('缺少有效时间',result['coverage'])
        stats = self.stats()
        self.assertEqual(stats['by_day'],{'2026-12-01':2,'2026-12-02':4})
        self.assertEqual(stats['hours_0_to_100'],[0]*9+[100,100]+[0]*13)
        self.assertEqual(stats['precision_counts']['hourly_n'],6)
        self.assertEqual(stats['coverage']['doubao']['duplicates'],3)
        self.assertEqual(stats['coverage']['orca']['accepted'],3)
        self.assertEqual(stats['totals']['busiest_day'],{'date':'2026-12-02','prompts':4})
        self.assertFalse((self.state/'config.md').exists())
        self.assertEqual(self.page.stat().st_mode & 0o777,0o600)
        page = json.loads(build.BLOCK.search(self.page.read_text())[2])
        self.assertEqual(result['pages'],8)
        self.assertNotIn('plan',page)
        self.assertEqual(page['latest']['time'],'10:02:00')
        self.assertNotIn('policyId',page['reportMeta'])
        off = self.report('--skip-tools','orca')
        self.assertEqual(off['totals']['prompts_you_typed'],5)
        self.assertEqual(off['totals']['by_agent']['Antigravity'],2)
        self.assertNotIn('Orca',self.page.read_text())
        (self.imp/'doubao').rename(self.work/'removed')
        self.assertEqual(self.report()['totals']['prompts_you_typed'],5)
        self.assertNotIn('Doubao',self.page.read_text())

    def test_cli_without_input_or_network(self):
        sample(self.home)
        stats = json.loads(self.cli('sessions',*PERIOD,'--no-save','--messages',self.work/'m.tsv','--chats',self.work/'c.tsv'))
        self.assertEqual(stats['totals']['prompts_you_typed'],6)
        self.assertIn('coverage',json.loads(self.cli('sessions','--detect')))
        for flag in ('--live-only', '--no-save'):
            result = json.loads(self.cli('run',*PERIOD,flag,'--out',self.work/'sample.html'))
            self.assertEqual(result['totals'],stats['totals'])
        self.assertIn('ok',self.cli('build','--sample','--check'))
        self.cli('build','--sample','--out',self.work/'sam.html')
        self.assertIn('<title>AI 员工年度匿名调查</title>',(self.work/'sam.html').read_text())
        self.assertEqual(len((self.work/'m.tsv').read_text().splitlines()),6)

    def test_empty_and_protect_old_report(self):
        res = self.report()
        self.assertEqual(res['status'],'empty')
        self.assertEqual(res['pages'],8)
        page = json.loads(build.BLOCK.search(self.page.read_text())[2])
        self.assertEqual(page['sources'],[])
        self.assertFalse({'numbers','energy','plan'} & page.keys())
        self.assertFalse((self.state/'history').exists())
        original = self.page.read_bytes()
        put(self.imp/'doubao/bad.json','{')
        res = self.report()
        self.assertTrue(res['output'].endswith('-coverage.html'))
        self.assertEqual(res['status'],'partial')
        self.assertEqual(self.page.read_bytes(),original)

    def test_no_save(self):
        self.put('.claude/projects/a/a.jsonl',[cc()])
        self.assertEqual(self.report('--no-save','--live-only')['pages'],8)
        self.assertTrue(self.page.exists())
        self.assertFalse(self.state.exists())

    def test_legacy_settings_kept_private(self):
        put(self.state/'config.md','Goal 2027-01: 整理一份文稿\nGives energy: 阅读\nDrains energy: 重复录入\n')
        self.put('.claude/projects/a/a.jsonl',[cc()])
        self.report()
        d = json.loads(build.BLOCK.search(self.page.read_text())[2])
        self.assertFalse({'plan','energy'} & set(d))
        for token in ('整理一份文稿','阅读','重复录入'):
            self.assertIn(token,(self.state/'config.md').read_text())
            self.assertNotIn(token,json.dumps(d,ensure_ascii=False))
        self.assertNotIn('plan',json.loads(build.BLOCK.search(Path(self.report(
            '--skip-tools','Claude Code')['output']).read_text())[2]))

    def test_config_off_and_project_scope(self):
        sample(self.home)
        self.put('.claude/projects/b/b.jsonl',[cc('排除词',sid='secret',cwd='/mock/taxes')])
        self.put('.claude/projects/a/c.jsonl',[cc('普通词',cwd='/mock/visible')])
        settings = put(self.state/'config.md','Skip folders: taxes\n## Sources\n- [x] Claude Code logs\n'
                       '- [ ] Codex logs\n- [x] Codex memory\n- [x] Local Imports\n- [ ] Doubao imports\n')
        m,t = self.work/'m.tsv',self.work/'c.tsv'
        with patch.object(discovery,'candidates',wraps=discovery.candidates) as calls:
            stats = self.stats('--messages',str(m),'--chats',str(t))
            self.assertEqual([call.args[1] for call in calls.call_args_list],['claude_code'])
        self.assertEqual(stats['totals']['by_agent'],{'Claude Code':1})
        self.assertEqual(stats['projects'][0]['name'],'visible')
        self.assertEqual(stats['sources']['codex'],'turned off')
        for text in (json.dumps(stats,ensure_ascii=False),m.read_text(),t.read_text(),self.page_text()):
            for denied in ('taxes','排除词','Doubao','Orca'):
                if text.startswith('{') and denied in ('Doubao','Orca'):
                    continue  # disabled names in tools_off are allowed
                if '<!DOCTYPE' in text or not text.startswith('{'):
                    self.assertNotIn(denied,text)
        self.assertEqual(self.stats('--count','排除词')['counts'][0]['messages'],0)
        self.assertNotIn('排除词',str(stats))
        self.assertIn('Skip folders',settings.read_text())

    def page_text(self):
        return Path(self.report()['output']).read_text()

    def test_scope_work_only(self):
        sample(self.home)
        put(self.state/'config.md','Scope: work only\nWork source: Codex\n')
        self.assertEqual(self.stats()['totals']['by_agent'],{'Codex':1})

    def test_bad_args(self):
        for a in (('--skip-tools','claude'),('--skip-tools','kimi'),('--skip-tools','unknown'),
                  ('--period','2026-13'),('--period','2999'),('--timezone','No/Zone'),('--from','no.tsv')):
            self.cli('sessions',*a,code=2)


class Calendar(Case):
    def test_auto_and_aliases(self):
        for m,d,k in ((12,31,'2026'),(1,3,'2025'),(3,7,'2026-02'),(3,8,'2026-03')):
            now=NOW.replace(month=m,day=d)
            self.assertEqual(Period('auto','Asia/Shanghai',now).key,k)
            self.assertEqual(Period(None,'Asia/Shanghai',now).key,'2026-%02d'%m)
        self.assertEqual(Period('十一月','Asia/Shanghai',NOW).key,'2026-11')
        self.assertEqual(Period('Nov','Asia/Shanghai',NOW).key,'2026-11')

    def test_exact_empty_boundary(self):
        at=NOW.replace(day=1,hour=0)
        self.assertIsNone(Period('month','Asia/Shanghai',at).info()['end'])

    def test_dates(self):
        p=Period('2026-12','Asia/Shanghai',NOW)
        self.assertFalse(p.includes(p.parse('2026-11-30T15:59:59Z')))
        self.assertTrue(p.includes(p.parse('2026-11-30T16:00:00Z')))
        self.assertEqual(p.parse(T),p.parse(int(p.parse(T).timestamp()*1000)))
        self.assertFalse(p.includes(p.parse(NOW.isoformat())))
        self.assertFalse(p.includes(p.parse('2026-12-20')))
        self.assertTrue(p.includes(p.parse('2026-12-19')))
        for v in ('tomorrow',True,1e100,None):
            with self.assertRaises(ValueError):
                p.parse(v)

    def test_fold_gap(self):
        p=Period('2026','America/New_York',NOW)
        self.assertNotEqual(p.parse('2026-11-01T01:30:00-04:00'),p.parse('2026-11-01T01:30:00-05:00'))
        self.assertEqual(p.parse('2026-11-01 01:30'),dt.date(2026,11,1))
        with self.assertRaises(ValueError):
            p.parse('2026-03-08 02:30')


class Core(Case):
    def test_claude_history_and_skills(self):
        self.put('.claude/projects/a/main.jsonl',[cc(),cc(isSidechain=True),cc(isMeta=True),
            cc(isCompactSummary=True),cc(origin=dict(kind='robot')),cc('/help'),cc([dict(type='tool_result')]),
            dict(type='assistant',sessionId='session-c',timestamp=T,message=dict(model='claude-a',id='a',
                 content=[dict(type='tool_use',name='Skill',id='sk',input=dict(skill='check-files'))]))])
        self.put('.claude/history.jsonl',[dict(sessionId=s,display='历史',timestamp=T) for s in ('session-c','second')])
        self.assertEqual(self.stats()['sources']['claude_code']['from_history'],1)
        d=self.stats()
        self.assertEqual(d['totals']['prompts_you_typed'],2)
        self.assertEqual(d['skills'],[dict(name='check-files',uses=1)])
        self.assertEqual(d['models_by_sessions'],{'claude-a':1})

    def test_codex_fork(self):
        self.put('.codex/sessions/x.jsonl',cx())
        self.put('.codex/archived_sessions/x.jsonl',cx())
        self.put('.codex/sessions/y.jsonl',cx(sid='fork',forked_from_id='session-x')+[cx('新输入')[-1]])
        self.put('.codex/sessions/p.jsonl',cx(sid='p',parent_thread_id='t'))
        self.put('.codex/sessions/s.jsonl',cx(sid='s',source='exec'))
        self.put('.codex/archived_sessions/f.jsonl.zst',b'bad')
        with patch('pipeline.shutil.which',return_value=None):
            d=self.stats()
        self.assertEqual(d['totals']['prompts_you_typed'],2)
        self.assertTrue(d['coverage']['codex']['reasons'])

    def test_gemini(self):
        base=self.home/'.gemini/tmp/dir'
        put(base/'.project_root','/mock/project')
        put(base/'chats/a.jsonl',[dict(sessionId='s',messages=[dict(id='u',timestamp=T,type='user',content='最初')]),
                                   {'$set':{'messages':[dict(id='u',content='最终')]}}])
        put(base/'logs.json',[dict(type='user',timestamp=T,sessionId=s,message='历史') for s in ('s','t')])
        d=self.stats()
        self.assertEqual(d['totals']['prompts_you_typed'],2)
        self.assertEqual(d['projects'][0]['name'],'project')
        self.assertEqual(self.stats('--count','最终')['counts'][0]['messages'],1)

    def test_ag_no_mid_and_invalid_full(self):
        sample(self.home)
        self.put(ORCA+'/transcript_full.jsonl','bad line\n')
        self.put('.gemini/antigravity-cli/'+BRAIN+'/transcript.jsonl',[ag('回归测试',0,53)])
        d=self.stats()
        self.assertEqual(d['totals']['by_agent']['Orca'],3)
        self.assertEqual(d['totals']['sessions'],4)
        self.assertEqual(self.stats('--skip-tools','Antigravity')['totals']['by_agent']['Orca'],2)

    def test_ambiguous_mirror_and_duplicate_positions(self):
        os.environ['ORCA_DATA_DIR']=str(self.home/'Library/Application Support/orca')
        self.put(AG+'/transcript.jsonl',[ag('甲'),ag('甲'),ag('乙')])
        self.put(ORCA+'/transcript.jsonl',[ag('丙')])
        d=self.stats()
        self.assertEqual(d['totals']['prompts_you_typed'],3)
        self.assertIn('ambiguous_mirror',d['coverage']['orca']['reasons'])

    def test_mirror_override_and_duplicate_hardlink(self):
        os.environ['ORCA_DATA_DIR']=str(self.home/'Library/Application Support/orca')
        os.environ['ANTIGRAVITY_HOME']=str(self.home/'Library/Application Support/orca/agy-sessions/host')
        f=self.put(ORCA+'/transcript.jsonl',[ag('本地')])
        os.link(f,f.with_name('transcript_full.jsonl'))
        self.assertEqual(self.stats()['totals']['by_agent'],{'Orca':1})
        self.assertEqual(self.stats('--skip-tools','orca')['totals']['prompts_you_typed'],0)

    def test_same_instant_and_automation(self):
        self.put(AG+'/transcript.jsonl',[ag('/review-custom'),ag('不同输入'),ag('[Agent mail. system]'),
            ag('──── From: ORCA_SESSION_ID: session'),dict(type='PLANNER_RESPONSE',model='ag',created_at=T,
                  tool_calls=[dict(name='read_file',args=dict(Path='/mock/skills/review-custom/SKILL.md'))])])
        d=self.stats()
        self.assertEqual(d['totals']['prompts_you_typed'],2)
        self.assertEqual(d['skills'][0]['uses'],1)
        self.assertEqual(d['models_by_sessions']['ag'],1)
