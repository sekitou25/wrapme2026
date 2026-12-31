"""Build the public example through exactly the same pipeline as a personal report."""
import datetime as dt
import os

from helpers import ROOT, isolated, put, cc, cx, sessions, run, build, NOW
from context import Context


def yearly_sample(home):
    """Synthetic chats, a mirror, and an explicit user export. No real data is opened."""
    os.environ['ORCA_DATA_DIR'] = str(home/'orca-fixture')
    start = dt.datetime.fromisoformat('2026-01-02T00:00:00+08:00')
    def timestamp(i):
        hour = (8,10,13,15,15,17,19,20,20,21,21,21,22,23,0,1)[i%16]
        return (start+dt.timedelta(days=(i//6*13//8), hours=hour, minutes=i%57)).isoformat()
    def line(i):
        return '合成记录编号 '+str(i)+'。'
    claude = []
    versions = ['网页怎么适配手机屏幕？','请让这个页面适配小屏幕。','帮我把网站做成响应式布局。']
    for i in range(484):
        group = max(0,(i-32)//5+1)
        body = line(i)
        if i<9 or (i>=32 and i%5==2 and group<=16):
            body = versions[i%3]
        if i>=32 and i%5==3 and group<=41:
            body = '再给我一版。'
        elif i>=32 and i%5==4 and group<=14:
            body = '设计一张手绘风格的海报。'
        if i==396:
            body = '如果章鱼会打字，它会用几块键盘？'
        claude.append(cc(body, sid='cc-'+str(group),t=timestamp(i),uuid='m'+str(i)))
    put(home/'.claude/projects/demo/annual.jsonl',claude)
    for begin in range(484,856,6):
        group = cx(line(begin),'cx-'+str(begin),timestamp(begin))
        for i in range(begin+1,begin+6):
            group.append(cx(line(i),t=timestamp(i))[-1])
        put(home/('.codex/sessions/2026/chat-'+str(begin)+'.jsonl'),group)
    for begin in range(856,1116,5):
        log = [dict(type='USER_INPUT',source='USER_EXPLICIT',created_at=timestamp(i),
                    content=line(i), step_index=i-begin) for i in range(begin,begin+5)]
        key = 'brain/demo-'+str(begin)+'/.system_generated/logs/transcript.jsonl'
        put(home/'orca-fixture/agy-sessions/app'/key,log)
        put(home/'.gemini/antigravity'/key,[dict(x,step_index=x['step_index']+7) for x in log])
    exported = []
    for i in range(1116,1284):
        msg = dict(session_id='db-'+str(i//6), id=str(i),role='user',content=line(i),timestamp=timestamp(i))
        if i==1140:
            msg['timestamp']='2026-10-17T02:13:09+08:00'
        if i==1210:
            msg['content']='能把页面再改得适合窄屏一点吗？'
        exported.append(msg)
    put(home/'.config/wrapped/imports/doubao/messages.jsonl',exported)


def main():
    with isolated() as home:
        yearly_sample(home)
        ctx = Context(run.cli().parse_args(['--no-save','--live-only']),NOW)
        c, history, stats = sessions.collect(ctx)
        page = run.compose(ctx, c, history, stats)
        assert stats['totals']['prompts_you_typed'] == 1284
        page['source'] = 'sample'
        target = ROOT/'examples/wrapped-demo.html'
        build.build(page,target)
        print(target)
        print(stats['totals'],stats['highlights'])


if __name__ == '__main__':
    main()
