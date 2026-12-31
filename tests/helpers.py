import contextlib
import datetime as dt
import json
from pathlib import Path
import os
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT/'skills/wrapped'
sys.path.insert(0, str(SKILL/'scripts'))
import sessions
import run
import build

NOW = dt.datetime.fromisoformat('2026-12-20T12:00:00+08:00')
T = '2026-12-01T09:30:00+08:00'
PERIOD = ['--period','2026-12','--timezone','Asia/Shanghai']


@contextlib.contextmanager
def isolated():
    with tempfile.TemporaryDirectory(prefix='.wrapped-test-') as root:
        work = Path(root).resolve()
        assert ROOT not in work.parents
        home = work/'home'
        home.mkdir()
        env = dict(HOME=str(home), XDG_CONFIG_HOME=str(home/'.config'), XDG_DATA_HOME=str(home/'.local/share'),
                   PATH='/usr/bin:/bin', LANG='en_US.UTF-8', TZ='Asia/Shanghai', TMPDIR=str(work),
                   PYTHONDONTWRITEBYTECODE='1', PYTHONUTF8='1')
        with patch.dict(os.environ, env, clear=True), patch('tempfile.tempdir',str(work)), \
                patch('socket.socket.connect', side_effect=AssertionError('unexpected network')):
            yield home


def put(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(content, bytes):
        path.write_bytes(content)
    elif isinstance(content, str):
        path.write_text(content, encoding='utf8')
    elif path.suffix == '.jsonl':
        path.write_text(''.join(json.dumps(x, ensure_ascii=False)+'\n' for x in content), encoding='utf8')
    else:
        path.write_text(json.dumps(content, ensure_ascii=False), encoding='utf8')
    return path


def cc(text='测试用例', sid='session-c', t=T, **kw):
    return dict(type='user', sessionId=sid, timestamp=t, message=dict(role='user',content=text), **kw)


def cx(text='回归测试', sid='session-x', t=T, **kw):
    return [dict(type='session_meta',timestamp=t,payload=dict(id=sid,**kw)),
            dict(type='turn_context',timestamp=t,payload=dict(model='model-x')),
            dict(type='response_item',timestamp=t,payload=dict(role='user',content=[dict(type='input_text',text=text)]))]


def ag(text, minute=0, step=0):
    return dict(type='USER_INPUT', source='USER_EXPLICIT', created_at='2026-12-02T10:%02d:00+08:00'%minute,
                step_index=step, content='<USER_REQUEST>'+text+'</USER_REQUEST>')


def four_formats(folder, provider='doubao'):
    msg = dict(id='u1',role='user',timestamp=T,content='精简一下')
    doc = dict(format='wrapped.chat.v1', provider=provider,session_id='s1',messages=[msg,dict(role='assistant',content='回复')])
    put(folder/'a.json', doc)
    put(folder/'b.jsonl',[dict(session_id='s1', id='u1',role='user',timestamp='2026-12-01T01:30:00Z',content='精简一下')])
    put(folder/'c.md','Session: s1\n## 用户 ['+T+'] [id=u1]\n精简一下\n## 助手\n回复')
    put(folder/'d.txt','Session: s1\n[2026-12-01 09:30] 用户 [id=u1]：精简一下\n[2026-12-01 09:31] 助手：回复')


BRAIN = 'brain/conv/.system_generated/logs'
AG = '.gemini/antigravity/'+BRAIN
ORCA = 'Library/Application Support/orca/agy-sessions/host/'+BRAIN


def sample(home, extras=True):
    os.environ['ORCA_DATA_DIR'] = str(home/'Library/Application Support/orca')
    put(home/'.claude/projects/a/c.jsonl',[cc(t=T.replace('09:30','09:00'))])
    put(home/'.codex/sessions/2026/x.jsonl',cx(t='2026-12-02T09:00:00+08:00'))
    a, b, c = ag('回归测试',0,3), ag('精简文案',1,4), ag('单元测试',2,5)
    put(home/AG/'transcript.jsonl',[a,b])
    put(home/('.gemini/antigravity-ide/'+BRAIN+'/transcript.jsonl'),[dict(b,step_index=7)])
    put(home/ORCA/'transcript.jsonl',[dict(b,step_index=0),dict(c,step_index=1)])
    put(home/ORCA/'transcript_full.jsonl',[dict(a,step_index=9),dict(b,step_index=11),dict(c,step_index=12),
        ag('You are working inside Orca, a multi-agent IDE. You are a dispatched worker.',4),ag('[Agent mail. Reply]',5)])
    four_formats(home/'.config/wrapped/imports/doubao')
    if extras:
        put(home/'.config/wrapped/imports/doubao/e.txt','用户：没有时间')
        put(home/'.workbuddy/workbuddy.db',b'not a database')


def run_analysis(args,clock=NOW):
    """Inspect the v3 evidence in memory, before the much narrower HTML projection."""
    analysis={}
    compose=run.compose
    def capture(ctx,collector,history,stats):
        facts=compose(ctx,collector,history,stats)
        # Exercise legacy analysis separately. The actual survey never classifies a user.
        legacy=sessions.analyze(collector,stats['totals']['busiest_day'],legacy_portrait=True)
        analysis.update(build.validate(dict(facts,**legacy))[0])
        return facts
    with patch('run.compose',side_effect=capture):
        status=run.execute(args,clock)
    return status,analysis


class Case(unittest.TestCase):
    def setUp(self):
        box = isolated()
        self.home = box.__enter__()
        self.addCleanup(box.__exit__, None,None,None)
        self.work, self.state = self.home.parent, self.home/'.config/wrapped'
        self.imp = self.state/'imports'
        self.page = self.home/'wrapped/wrapped-2026-12.html'

    def put(self, path, data):
        return put(self.home/path, data)

    def stats(self, *args):
        return sessions.execute(sessions.cli().parse_args(PERIOD+list(args)), NOW)

    def report(self,*args):
        return run.execute(run.cli().parse_args(PERIOD+list(args)), NOW)

    def analysis(self,*args):
        return run_analysis(run.cli().parse_args(PERIOD+list(args)))

    def cli(self, name, *args, code=0, stdin=None):
        r = subprocess.run([sys.executable,'-IBS',str(ROOT/'tests/isolated_cli.py'),name,*map(str,args)],
                           stdin=subprocess.DEVNULL if stdin is None else None,input=stdin,capture_output=True, timeout=20, text=True, cwd=self.work)
        self.assertEqual(r.returncode,code,r.stderr+' '+r.stdout[:256])
        self.assertNotIn('Traceback',r.stderr)
        return r.stdout if code==0 else r.stderr
