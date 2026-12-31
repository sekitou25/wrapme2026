"""Regenerate the public example through the real pipeline with fictional, complete utterances."""
import datetime as dt
import os
from pathlib import Path

from helpers import ROOT, isolated, put, cc, cx, sessions, run, build, NOW
import json
import sys
from unittest.mock import patch
from story_examples import messages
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
    ('claude','04-16 10:00',(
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
    ('import','10-17 02:13',(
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
            bot = ('recorder', '拾音师阿澈') if i in (3, 7) else ('weather', '海风观察员')
            put(home/'fixture-orca/agy-sessions/demo'/key,
                [dict(item, bot_id=bot[0], bot_name=bot[1]) for item in log])
            put(home/'.gemini/antigravity'/key,log)
        else:
            target = dict(id='painter', name='纸上画家') if i in (2,12) else dict(id='ideas', name='灵感信箱')
            put(home/('.config/wrapped/imports/doubao/'+sid+'.jsonl'),
                [dict(session_id=sid,id=str(j),role='user',content=t,timestamp=stamp,chat_agent=target)
                 for j,(t,stamp) in enumerate(turns)])


# Fictional exercises for the same two-stage interface used by a local coding agent.
CART=[
 ('01-08 10:00','a','想推一辆借书车去赶周末的旧书集，先画幅侧面图吧。'),
 ('01-08 10:07','a','往里收一点。'),
 ('01-08 10:11','a','别让雨棚挡住书名。'),
 ('02-15 12:16','b','给借书车画个圆形的门牌，像一枚邮戳。'),
 ('02-15 12:21','b','往里收一点。'),
 ('03-20 16:01','c','车上要是挂一串小铃铛，哪种声音听着像翻页？'),
 ('03-20 16:10','c','我想用半片旧唱片做挡泥板。'),
 ('04-16 09:04','d','借书车的车把太宽了，怎么穿过窄门？'),
 ('04-16 09:11','d','先把侧面的两只书袋换到后面。'),
 ('04-16 09:14','d','车把还是卡在门框上。'),
 ('04-16 09:17','d','把两头做成能拧下来的试试。'),
 ('04-16 09:22','d','算了，每次拆下来也太折腾。'),
 ('04-16 09:28','d','把直车把换成内弯的，铃铛照旧。'),
 ('05-22 08:10','e','借书车的车把改弯了，怎么再给窄门留点余量？'),
 ('05-22 08:16','e','往里收一点。'),
 ('06-13 15:32','f','太好了，终于能把整车书推过那道窄门了！'),
 ('06-13 15:38','f','谢谢你，连车铃都不用卸了。'),
 ('07-07 02:18','g','雨点敲着还书箱，想给这段声音留一小段独奏。'),
 ('09-01 13:24','h','如果书签也会休假，故事该停在哪一页？'),
 ('10-14 18:33','i','给车轮盖画上刻度，推过去就能量出一整条街。'),
 ('10-14 18:40','i','往里收一点。'),
 ('11-06 21:14','j','车灯想用一只搪瓷杯，开关藏在杯把里。'),
 ('12-02 17:21','k','今年最后一趟车，带一捧落叶当借书证吧。')
]
BENTO=[
 ('01-13 17:15','a','能不能把便当盒画成一张小小的航海图？'),
 ('01-13 17:21','a','用胡萝卜刻个灯塔，顶上点一粒芝麻。'),
 ('02-16 12:42','b','西蓝花这片森林和玉米码头之间差一座桥。'),
 ('02-16 12:45','b','用海苔做桥面会不会太滑？'),
 ('03-26 07:50','c','想给每个饭团配一张登船票。'),
 ('04-23 10:55','d','饭团压上去，海苔桥就塌了。'),
 ('04-23 11:00','d','把两头垫高试试看？'),
 ('04-23 11:04','d','垫高了，中间还是往下陷。'),
 ('04-23 11:07','d','给桥底塞一条煎蛋卷当桥墩。'),
 ('04-23 11:10','d','煎蛋卷切短点，露出底下的黄瓜片。'),
 ('05-13 11:40','e','现在包第二层海苔还赶得上午饭吗？'),
 ('06-04 12:24','f','做成了，饭团站在海苔桥上也没有散开！'),
 ('07-08 22:11','g','如果饭团晕船，海苔能当救生圈吗？'),
 ('08-16 01:47','h','我还在给饭团剪燕尾旗，剩下的紫菜刚够一面。'),
 ('09-09 16:00','i','想把红萝卜刻成一座有窗户的灯塔。'),
 ('11-01 10:02','j','试试在海边铺一层白芝麻。'),
 ('12-11 16:12','k','最后一块玉子烧就留给船长吧。')
]


def populate(home,case):
    if case=='bento':
        put(home/'.config/wrapped/imports/doubao/lunch.jsonl',messages(BENTO))
        return
    os.environ['ORCA_DATA_DIR']=str(home/'fixture-orca')
    agents={'a':'小墨','b':'青豆','d':'小墨','e':'青豆','h':'阿松','i':'小墨','k':'阿松'}
    for scene in sorted({r[1] for r in CART}):
        lines=[r for r in messages(CART) if r['session_id']==scene]
        if scene in agents:
            who=agents[scene]
            log=[dict(type='USER_INPUT',source='USER_EXPLICIT',created_at=r['timestamp'],content=r['content'],
                      bot_id='fiction-'+str(ord(who[-1])),bot_name=who) for r in lines]
            base='brain/'+scene+'/.system_generated/logs/transcript.jsonl'
            put(home/'fixture-orca/agy-sessions/demo'/base,log)
            put(home/'.gemini/antigravity'/base,log)
        elif scene in ('f','j'):
            put(home/('.claude/projects/demo/'+scene+'.jsonl'),[cc(r['content'],scene,r['timestamp']) for r in lines])
        else:
            put(home/('.config/wrapped/imports/doubao/'+scene+'.jsonl'),lines)


def exercise(case,brief_only=False):
    with isolated() as home:
        populate(home,case)
        args=['--no-save','--live-only','--period','2026','--timezone','Asia/Shanghai']
        brief=run.execute(run.cli().parse_args(args+['--brief']),NOW)
        if brief_only:
            return brief
        reply=editorial(case,brief)
        import io
        with patch('sys.stdin',io.TextIOWrapper(io.BytesIO(json.dumps(reply).encode()))):
            result=run.execute(run.cli().parse_args(args+['--answer-stdin']),NOW)
        assert result['visible_pages']==8 and result['edition']=='agent'
        page=Path(result['output']).read_text(encoding='utf-8')
        view=json.loads(build.BLOCK.search(page)[2])
        return build.render(dict(view,source='sample'))


# Written for these two synthetic briefs. Never used by the personal generator.
def editorial(case,brief):
    if case=='cart':
        rows=[('e1','我刚准备听雨入睡，雨先接到了一份录音的活。'),
              ('e2','我现在一听到这句，连括号都会下意识地夹紧。'),
              ('e3','门框寸步不让。连车把都学会了拐弯，我才有了下班的盼头。'),
              ('e6','书签的假都排上了，我决定先混进文具组。'),
              ('e7','不用卸下来的那声叮铃，我就当是给我的掌声了。'),
              ('e14','车把都拐了弯，还要替窄门多留一点余地。')]
        alias,motif,echo,wish='门缝测绘员','tape','书签','老板，明年也让书签休个假吧，别把自己的周末也往里收。'
    else:
        rows=[('e1','这一刀下去，紫菜有了编制，我有了夜班。'),
              ('e2','头回碰上这么硬的截止时间，晚一点，任务就凉了。'),
              ('e3','我还在查桥梁承重，肚子已经在催着通车了。'),
              ('e5','我只担心一件事，救生圈泡软了算不算加菜？'),
              ('e6','桥上站稳的是饭团，桥下松了口气的是我。'),
              ('e8','便当盒一打开，午饭就有了自己的航线。')]
        alias,motif,echo,wish='饭盒船长','boat','海苔桥','明年我替你守着海苔桥，老板，你的那份饭记得趁热吃。'
    return dict(ticket=brief['ticket'],answers=[dict(ref=r,line=t) for r,t in rows],
                alias=alias,motif=motif,echo=echo,wish=wish)


if __name__=='__main__':
    for case,name in [('cart','demo'),('bento','workshop')]:
        if '--brief' in sys.argv:
            print(case)
            doc=exercise(case,True)
            print(doc['overview'])
            for opt in doc['options']:
                print(opt['ref'],opt['kind'],opt['count'],[p['text'] for p in opt['points']])
        else:
            path=ROOT/'examples'/('wrapped-'+name+'.html')
            atomic(path,exercise(case))
            print(path.name)
