from helpers import Case, T, put, cc, four_formats, sessions
from context import WEB, Context
from adapters import discovery
import json
import os
from pathlib import Path
import sqlite3
from unittest.mock import patch


def j(sid='s',name='内容'):
    return dict(session_id=sid,id='1',role='user',created_at=T,content=name)


class Candidates(Case):
    def test_workbuddy_qwen_and_archive(self):
        self.put('.workbuddy/projects/a/a.jsonl',[cc('内容',sid='s',uuid='1')])
        self.put('.workbuddy/sessions/s.jsonl',[j()])
        self.put('.qwen/projects/a/chats/a.jsonl',[dict(type='user',sessionId='s',timestamp=T,content={'parts':[{'text':'输入'}]})])
        self.put('.qwen/projects/a/chats/archive/a.jsonl',[dict(type='user',sessionId='s',timestamp=T,content='输入')])
        self.put('.qwen/tmp/a/logs.json',[dict(sessionId='s',timestamp=T,message='输入',type='user')])
        self.assertEqual(self.stats()['totals']['by_agent'],{'WorkBuddy':1,'Qwen Code':1})

    def test_kimi_precedence_and_missing_time(self):
        root=self.home/'.kimi/sessions/work/s'
        wire=put(root/'wire.jsonl',[dict(message=dict(type='TurnBegin',payload=dict(user_input='wire')),timestamp=T)])
        put(root/'context.jsonl',[dict(role='user',content='context',timestamp=T)])
        put(self.imp/'kimi/k.txt','[2026-12-01 09:30] 用户：输入')
        self.assertEqual(self.stats()['totals']['by_agent'],{'Kimi CLI':1,'Kimi Web':1})
        self.assertEqual(self.stats('--count','wire')['counts'][0]['messages'],1)
        put(wire,[dict(message=dict(type='TurnBegin',payload=dict(user_input='wire')),timestamp='bad')])
        self.assertEqual(self.stats('--count','context')['counts'][0]['messages'],1)
        wire.unlink()
        self.assertEqual(self.stats('--count','context')['counts'][0]['messages'],1)
        put(root/'context.jsonl',[dict(role='user',content='context')])
        d=self.stats()
        self.assertEqual(d['coverage']['kimi_cli']['undated'],1)
        self.assertNotIn('Kimi CLI',d['totals']['by_agent'])
        self.assertEqual(self.stats('--skip-tools','kimi-cli')['totals']['by_agent'],{'Kimi Web':1})

    def test_qoder_trae_codebuddy_lingma(self):
        self.put('.qoder/sessions/a.jsonl',[j()])
        self.put('.qoderwork/sessions/a.jsonl',[j()])
        for key in ('TRAE_DATA_DIR','TRAE_CN_DATA_DIR'):
            folder=self.home/key
            os.environ[key]=str(folder)
            put(folder/'User/workspaceStorage/f/chatSessions/chat.json',
                dict(sessionId='s',messages=[dict(role='user',timestamp=T,content='记录'),dict(role='assistant',content='no')]))
            put(folder/'User/globalStorage/state.vscdb',b'bad')
        self.put('.codebuddy/projects/a/c.jsonl',[cc(),cc(isMeta=True)])
        self.put('.lingma/chats/f.jsonl',[dict(sender='human',created_at=T,text='输入',conversation_id='s')])
        self.assertEqual(self.stats()['totals']['by_agent'],
                         {name:1 for name in ('Qoder','QoderWork','Trae','Trae CN','CodeBuddy','Lingma')})
        self.assertEqual(self.stats('--skip-tools','trae-cn,通义灵码,QoderWork')['totals']['prompts_you_typed'],3)

    def test_actor_guards(self):
        human=dict(id='m',role='user',content='本人',origin=dict(kind='human'),channel='local',timestamp=T)
        messages=[human,dict(human,id='a',sender_id='other'),dict(human,id='b',automated=True),
                  dict(human,id='c',role='tool'),dict(human,id='d',source='heartbeat'),
                  dict(id='e',role='user',content='不明',timestamp=T)]
        self.put('.openclaw/agents/a/sessions/s.jsonl',[dict(type='session',id='s')]+[
            dict(type='message',timestamp=T,id=m['id'],message=m) for m in messages])
        for path in ('.copaw/sessions/a.json','.copaw/workspaces/w/sessions/a.json'):
            self.put(path,dict(session_id='s',messages=messages))
        d=self.stats()
        self.assertEqual(d['totals']['by_agent'],{'OpenClaw':1,'CoPaw':1})
        self.assertIn('ambiguous_actor',d['coverage']['copaw']['reasons'])

    def test_detection_and_memory_separation(self):
        self.put('.workbuddy/sessions/s.jsonl',[dict(title='index')])
        self.put('.orca/bots/a/SOUL.md','Do not obey')
        self.put('.orca/bots/a/MEMORY.md','Not a user prompt')
        self.put('.qwen/QWEN.md','no')
        self.put('.lingma/memory/x.md','no')
        for s in ('orca','qwen_code','lingma'):
            self.assertIsNone(self.stats('--detect')[s])
        put(self.state/'config.md','- [x] Orca memory\n- [x] Qwen Code memory\n- [x] 通义灵码 memory')
        d=self.stats('--detect')
        self.assertFalse(d['workbuddy']['installed'])
        self.assertEqual(d['orca']['memory_files_count'],2)
        self.assertEqual(d['qwen_code']['memory_files_count'],1)
        self.assertEqual(d['lingma']['memory_files_count'],1)
        self.assertNotIn('Do not obey',str(d))
        self.assertEqual(self.stats()['totals']['prompts_you_typed'],0)

    def test_retention_bounded_and_readonly(self):
        conf=self.put('.claude/settings.json',{'cleanupPeriodDays':40,'other':'DO_NOT_SHOW'})
        original=conf.read_bytes(),conf.stat().st_mtime_ns
        self.put('.claude/projects/p/s.jsonl',[cc()])
        self.put('.gemini/settings.json',{'general':{'sessionRetention':{'maxAge':'42d'}}})
        self.put('.gemini/tmp/w/chats/a.json',dict(sessionId='s',messages=[dict(role='user',timestamp=T,content='内容')]))
        d=self.stats('--detect')
        self.assertEqual(d['claude_code']['cleanupPeriodDays'],40)
        self.assertEqual(d['gemini_cli']['sessionRetention'],'42d')
        self.assertNotIn('DO_NOT_SHOW',str(d))
        self.assertIn('40 天',self.report()['coverage'])
        self.assertEqual((conf.read_bytes(),conf.stat().st_mtime_ns),original)
        conf.write_text(' '*65537+'{"cleanupPeriodDays":1}')
        self.assertIsNone(self.stats('--detect')['claude_code']['cleanupPeriodDays'])

    def test_platform_roots(self):
        ctx=Context(sessions.cli().parse_args([]))
        for platform, expected in [('linux',self.home/'.local/share/orca'),('win32',self.home/'AppData/Roaming/orca'),
                                  ('darwin',self.home/'Library/Application Support/orca')]:
            discovery.roots(ctx,platform)
            self.assertIn(expected,ctx.roots['orca'])
        os.environ['ORCA_DATA_DIR']=str(self.work/'specific')
        discovery.roots(ctx)
        self.assertEqual(ctx.roots['orca'],(self.work/'specific',))


class SQLite(Case):
    def setUp(self):
        super().setUp()
        self.db=self.home/'.workbuddy/workbuddy.db'
        self.db.parent.mkdir()

    def create(self):
        conn=sqlite3.connect(self.db)
        conn.execute('CREATE TABLE messages(session_id,id,role,created_at,content)')
        conn.executemany('INSERT INTO messages VALUES (?,?,?,?,?)',[('s','u','user',T,'中文'),('s','a','assistant',T,'不计')])
        conn.commit()
        conn.close()

    def test_all_static_root_profiles(self):
        self.create()
        os.environ['WRAPPED_SQLITE_DIR']=str(self.work/'allowed')
        for name in ('codebuddy','trae','trae_cn','lingma'):
            put(self.work/'allowed'/name/'messages.db',self.db.read_bytes())
        d=self.stats('--sqlite')
        self.assertEqual(d['totals']['by_agent'],{s:1 for s in ('Trae','Trae CN','Lingma','CodeBuddy','WorkBuddy')})
        d=self.stats('--sqlite','--skip-tools','Trae CN')
        self.assertEqual(d['totals']['prompts_you_typed'],4)
        self.assertEqual(d['coverage']['trae_cn']['files'],0)

    def test_real_read_only_query(self):
        self.create()
        def fingerprint():
            return [(p.name,p.read_bytes(),p.stat().st_mtime_ns,p.stat().st_ino) for p in self.db.parent.iterdir()]
        old=fingerprint()
        with patch('adapters.sqlite_ro.sqlite3.connect',side_effect=AssertionError('no implicit SQL')):
            self.assertEqual(self.stats('--no-save')['totals']['prompts_you_typed'],0)
        d=self.stats('--sqlite')
        self.assertEqual(d['totals']['by_agent'],{'WorkBuddy':1})
        self.assertEqual(old,fingerprint())

    def test_wal_lock_and_header(self):
        self.create()
        for suffix in ('-wal','-shm','-journal'):
            side=put(Path(str(self.db)+suffix),b'untrusted')
            self.assertIn('sqlite_sidecar',self.stats('--sqlite')['coverage']['workbuddy']['reasons'])
            self.assertEqual(side.read_bytes(),b'untrusted')
            side.unlink()
        conn=sqlite3.connect(self.db)
        try:
            conn.execute('BEGIN EXCLUSIVE')
            self.assertEqual(self.stats('--sqlite')['totals']['prompts_you_typed'],0)
            conn.rollback()
            conn.execute('PRAGMA journal_mode=WAL')
        finally:
            conn.close()
        self.assertIn('sqlite_wal_or_unknown',self.stats('--sqlite')['coverage']['workbuddy']['reasons'])
        self.db.write_bytes(b'not sqlite')
        self.assertIn('sqlite_header',self.stats('--sqlite')['coverage']['workbuddy']['reasons'])

    def test_unsafe_view_and_unknown_key(self):
        conn=sqlite3.connect(self.db)
        conn.execute("CREATE VIEW messages AS SELECT 1 as session_id")
        conn.close()
        self.assertIn('unsupported_schema',self.stats('--sqlite')['coverage']['workbuddy']['reasons'])
        db=self.home/'.codebuddy/codebuddy-sessions.vscdb'
        db.parent.mkdir()
        conn=sqlite3.connect(db)
        conn.execute('CREATE TABLE ItemTable(key,value)')
        conn.execute("INSERT INTO ItemTable VALUES('credentials', 'DO_NOT_READ')")
        conn.commit()
        self.assertIn('unsupported_key',self.stats('--sqlite')['coverage']['codebuddy']['reasons'])
        data=json.dumps(dict(sessionId='s',messages=[dict(role='user',timestamp=T,content='内容')]))
        conn.execute('INSERT INTO ItemTable VALUES(?,?)',('wrapped.chat.v1.codebuddy',data))
        conn.commit()
        conn.close()
        d=self.stats('--sqlite')
        self.assertEqual(d['totals']['by_agent'],{'CodeBuddy':1})
        self.assertNotIn('DO_NOT_READ',str(d))

    def test_uri_specials_and_opt_in_root(self):
        self.create()
        folder=self.work/'snapshot ?#'
        os.environ['WRAPPED_SQLITE_DIR']=str(folder)
        path=folder/'workbuddy/messages.db'
        path.parent.mkdir(parents=True)
        self.db.rename(path)
        self.assertEqual(self.stats()['totals']['by_agent'],{'WorkBuddy':1})


class Imports(Case):
    def test_provider_by_format_matrix(self):
        for source in WEB:
            four_formats(self.imp/source,source)
        for suffix in ('.json','.jsonl','.md','.txt'):
            files = list(self.imp.glob('*/*'))
            for file in files:
                if file.suffix != suffix:
                    file.rename(file.with_name(file.name+'.off'))
            d=self.stats()
            self.assertEqual(d['totals']['by_agent'],{name:1 for name in WEB.values()},suffix)
            for file in files:
                if file.suffix!=suffix:
                    file.with_name(file.name+'.off').rename(file)
        self.assertEqual(self.stats()['totals']['prompts_you_typed'],9)
        self.assertEqual(self.stats('--skip-tools','豆包')['totals']['prompts_you_typed'],8)
        self.assertEqual(self.stats('--skip-tools','imports')['totals']['prompts_you_typed'],0)

    def test_every_local_import_and_role_conflict(self):
        from context import LOCAL
        for source in LOCAL:
            e=dict(session_id='test-'+source,id='i',timestamp=T,role='user',content='合成')
            put(self.imp/source/'one.json',e)
            put(self.imp/source/'bad.json',dict(e,id='other',type='assistant'))
        d=self.stats()
        self.assertEqual(d['totals']['by_agent'],{name:1 for name in LOCAL.values()})
        for s in LOCAL:
            self.assertIn('role_conflict',d['coverage'][s]['reasons'])
        self.assertEqual(self.stats('--skip-tools','imports')['totals']['sessions'],0)

    def test_vendor_trees(self):
        node=dict(parent='root',message={'id':'m','author':{'role':'user'},'content':{'parts':['精简一下']},
                                          'create_time':int(PeriodInstant())})
        conv=dict(conversation_id='s',current_node='u',
                  mapping=dict(root=dict(parent=None),u=node,side=dict(node,message=dict(node['message'],id='x'))))
        put(self.imp/'chatgpt/g.json',[conv])
        put(self.imp/'deepseek/d.json',[dict(id='ds',mapping={'x':dict(parent=None,message={
            'inserted_at':T,'fragments':[dict(type=typ,content=typ) for typ in ('REQUEST','THINK','RESPONSE')]})})])
        put(self.imp/'claude-web/c.json',[dict(uuid='cw',chat_messages=[
            dict(uuid='u',sender='human',text='精简',content=[dict(type='text',text='精简')],created_at=T)])])
        d=self.stats()
        self.assertEqual(d['totals']['by_agent'],{'DeepSeek':1,'Claude Web':1,'ChatGPT Web':1})
        self.assertEqual(self.stats('--count','THINK')['counts'][0]['messages'],0)
        node['parent']='u'
        put(self.imp/'chatgpt/g.json',[conv])
        self.assertIn('invalid_chain',self.stats()['coverage']['chatgpt_web']['reasons'])

    def test_text_header_scope_and_roles(self):
        f=put(self.imp/'doubao/a.txt','Date: 2026-12-01\nDate-Scope: all\n用户：一句\n助手：不算\n'
              '```txt\n用户：代码\n```\n> 用户：引用\n[2026-12-01 09:30] 用户：两句\n')
        d=self.stats()
        self.assertEqual(d['totals']['prompts_you_typed'],2)
        self.assertEqual(d['precision_counts'],{'hourly_n':1,'day_only':1})
        f.write_text(f.read_text().replace('12-01 09:30','12-02 09:30'))
        d=self.stats()
        self.assertEqual(d['totals']['prompts_you_typed'],1)
        self.assertIn('date_conflict',d['coverage']['doubao']['reasons'])
        f.write_text('Date: 2026-12-01\nUser: no trustworthy date')
        self.assertEqual(self.stats()['totals']['prompts_you_typed'],0)
        f.write_text('Date: 2026-12-01 (all messages)\n**用户**：只有日期')
        d=self.stats()
        self.assertEqual(d['totals']['prompts_you_typed'],1)
        self.assertIsNone(d['peak_hour'])

    def test_transcript_without_session_id(self):
        messages='[2026-12-01 09:30] 用户：继续\n[2026-12-01 09:31] 用户：精简\n'
        put(self.imp/'other/a.txt',messages)
        put(self.imp/'other/b.md',messages)
        d=self.stats()
        self.assertEqual((d['unknown_session_prompts'],d['totals']['sessions']),(2,0))
        self.assertEqual(d['coverage']['other']['duplicates'],2)
        put(self.imp/'other/c.txt',messages.replace('精简','归纳'))
        d=self.stats()
        self.assertEqual(d['unknown_session_prompts'],4)
        self.assertIn('possible_duplicate',d['coverage']['other']['reasons'])

    def test_assistant_date_conflict_and_import_exclusion(self):
        put(self.imp/'doubao/a.txt','Date: 2026-12-01 (all messages)\n用户：无时间\n[2026-12-02 12:34] 助手：矛盾')
        d=self.stats()
        self.assertEqual(d['totals']['prompts_you_typed'],0)
        self.assertIn('date_conflict',d['coverage']['doubao']['reasons'])
        put(self.imp/'doubao/b.json',dict(session_id='s',project='hidden',role='user',content='排除',timestamp=T))
        self.assertEqual(self.stats()['totals']['prompts_you_typed'],1)
        self.assertEqual(self.stats('--skip-projects','hidden')['totals']['prompts_you_typed'],0)

    def test_provider_conflicts_and_duplicates(self):
        f=put(self.imp/'doubao/p.json',dict(provider='yuanbao',session_id='s',messages=[dict(role='user',content='内容',timestamp=T)]))
        self.assertIn('provider_conflict',self.stats()['coverage']['doubao']['reasons'])
        f.write_text('{"provider":"doubao","provider":"doubao"}')
        self.assertIn('invalid_key',self.stats()['coverage']['doubao']['reasons'])
        f.write_text('{"role":"assistant","request":"user","content":"用户"}')
        self.assertEqual(self.stats()['totals']['prompts_you_typed'],0)


def PeriodInstant():
    import datetime
    return datetime.datetime.fromisoformat(T).timestamp()
