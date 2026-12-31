"""Regenerate the public example through the real pipeline with fictional, complete utterances."""
import datetime as dt
import os

from helpers import ROOT, isolated, put, cc, cx, sessions, run, build, NOW
from context import Context
from story_examples import WOOD, comparison
from support import atomic


# One year building a listening map. The index in each tuple is a conversation, not a topic label.
CHATS = (
    ('claude','01-07 08:31',(
        '海边录音的风噪太重，怎么才能听清浪花？',
        '单靠那块小海绵好像不太够。',
        '换个角度试试。',
        '背对着风，再把话筒压低一点呢？')),
    ('codex','01-23 15:16',(
        '想做一张能听见声音的城市地图，先做街区还是整座岛？',
        '干脆先做港口，只留三条散步路线。',
        '点一下小圆点就能听到现场的声音。')),
    ('import','02-10 21:18',(
        '做一张手绘的声音地图封面，像旧唱片套。',
        '把封面再改一版，浪花画成唱片的刻纹。',
        '先留一片空白，我想手写标题。')),
    ('orca','03-03 11:25',(
        '能不能给每次采集留一个半分钟的试听按钮？',
        '换个角度试试。',
        '先听声音，再猜是什么地方。')),
    ('claude','03-29 17:20',(
        '海边录音要怎么挡风，才能留下远处的汽笛？',
        '我带了两层毛套，想试试差别。',
        '站到礁石后面，低频的轰隆声真的轻多了。')),
    ('import','04-16 10:00',(
        '如果灯塔有一天放假，月亮会来替它值夜班吗？',
        '我想把这个画成一张明信片。')),
    ('codex','05-08 13:07',(
        '今天去收集码头清晨的声音，帮我理一下顺序。',
        '先听解缆，再听甲板，最后是退潮。',
        '换个角度试试。',
        '把船离岸那一秒的水声放在开头。')),
    ('orca','06-22 10:06',(
        '帮我给旧收音机做个木头外壳，旋钮要能转。',
        '开孔得给背面的电池盒留位置。',
        '右边的旋钮碰到木框了，怎么让出一点空隙？',
        '磨薄木框会露出里面的接线。',
        '把右边的旋钮往上挪半寸，木框不用动了。',
        '这回手指能伸进去，音量也调得动了。',
        '面板就用原来那块胡桃木吧。')),
    ('import','07-11 22:01',(
        '帮我做一只海鸥形状的风向标。',
        '换个角度试试。',
        '风一来，尾巴会指向哪边？')),
    ('codex','08-09 19:08',(
        '画一张夜航的水彩插画，画面只留一盏橙灯。',
        '把夜航那张再改一版，灯光落在水面上。',
        '画框留窄一点，夜空就更大了。')),
    ('orca','09-23 16:23',(
        '海边录音碰上大风，怎么保留人踩沙子的声音？',
        '我把话筒放进竹篮，再罩了一件毛衣。')),
    ('claude','10-17 02:13',(
        '剪到末班渡轮靠岸，终于听见了藏在汽笛里的那声晚安。',)),
    ('import','11-05 18:29',(
        '海边录音的风声小了，怎么把远处的浪花录得更清楚？',
        '用两支话筒，一支朝岸，一支朝海。',
        '换个角度试试。',
        '先留下那几秒安静，再放浪声。')),
    ('claude','12-12 14:03',(
        '给年底的小型试听会画一张剪纸风格的邀请函。',
        '邀请函再改一版，把听筒画成两只贝壳。',
        '再改一次，背面只留一句话。',
        '把耳朵借给这座岛。')),
)


def listening_map(home):
    os.environ['ORCA_DATA_DIR']=str(home/'fixture-orca')
    for i,(source,start,lines) in enumerate(CHATS):
        sid='scene-'+str(i)
        when=dt.datetime.fromisoformat('2026-'+start+':00+08:00')
        turns=[(t,(when+dt.timedelta(minutes=4*j)).isoformat()) for j,t in enumerate(lines)]
        if source=='claude':
            put(home/('.claude/projects/demo/'+sid+'.jsonl'),[cc(t,sid,stamp) for t,stamp in turns])
        elif source=='codex':
            data=cx(turns[0][0],sid,turns[0][1])
            data.extend(cx(t,sid,stamp)[-1] for t,stamp in turns[1:])
            put(home/('.codex/sessions/2026/'+sid+'.jsonl'),data)
        elif source=='orca':
            log=[dict(type='USER_INPUT',source='USER_EXPLICIT',created_at=stamp,content=t) for t,stamp in turns]
            key='brain/'+sid+'/.system_generated/logs/transcript.jsonl'
            put(home/'fixture-orca/agy-sessions/demo'/key,log)
            put(home/'.gemini/antigravity'/key,log)
        else:
            put(home/('.config/wrapped/imports/other/'+sid+'.jsonl'),
                [dict(session_id=sid,id=str(j),role='user',content=t,timestamp=stamp) for j,(t,stamp) in enumerate(turns)])


def main():
    with isolated() as home:
        listening_map(home)
        ctx = Context(run.cli().parse_args(['--no-save','--live-only']),NOW)
        c, history, stats = sessions.collect(ctx)
        page = run.compose(ctx, c, history, stats)
        assert page['overview']['inputs']==sum(len(x[2]) for x in CHATS)
        page['source'] = 'sample'
        target = ROOT/'examples/wrapped-demo.html'
        build.build(page,target)
        print(target)
        print(page['overview'],page['portrait']['title'])
    workshop=ROOT/'examples/wrapped-workshop.html'
    atomic(workshop,comparison(WOOD))
    print(workshop)


if __name__=='__main__':
    main()
