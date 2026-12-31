"""Local, explainable behavior signals. Never use a celebrity or the result as a feature."""
from collections import Counter, defaultdict
import datetime as dt
import re

# Title, static name association, AI role, fictional AI aside, evidence label, reading.
PROFILES = (
    ('总导演','秦始皇','一整个剧组','车同轨，书同文，所有 AI 统一交 Markdown。','安排分工与交付','你常把一件事拆给不同角色，再把各自的成果接起来。'),
    ('创业家','马斯克','联合创始人','地球版还没上线，你已经开始算火星的获客成本了。','讨论产品与商业验证','你的产品问题里常有下半句，谁会用，怎样让它持续运转。'),
    ('科学家','牛顿','研究助理','苹果还没落地，你就想换个梨做对照。','设计实验与对照','你常给一个想法安排检验，也给另一种解释留出位置。'),
    ('艺术家','达利','创意搭档','要哪种蓝？星期三下午三点，刚睡醒的那种。','指定创作形式和风格','你给 AI 的创作任务常带着明确的画面、声音或风格线索。'),
    ('侦探','狄仁杰','情报分析员','我刚写下“据说”，你就要传“据说”本人上堂。','查证说法与依据','你常追问出处，希望知道一条说法是从哪里来的。'),
    ('辩论家','苏格拉底','陪练','我说你是对的。你让我先定义一下“对”。','讨论反例和论证','你经常让 AI 换一边站，再看原来的论证还能不能成立。'),
    ('永远的学生','孔子','私人教师','我写了句“显然成立”。这节课就从“显然”讲起。','追问原理与示例','你会把一个知识点拆开，追问原理，或者请 AI 举例。'),
    ('战略家','诸葛亮','军师','东风还没来，你已经在想，对面也借到了怎么办？','比较方案与推演风险','你常让选项并排出现，把利弊和风险一起放到桌上。'),
    ('发明家','鲁班','工程师','为了少点一次鼠标，咱俩造了台会点鼠标的机器。','动手制作和自动化','你常把需求变成一个能运行的小东西，让重复的动作少一点。'),
    ('夜谈者','李白','深夜电台','举杯邀明月。月亮没回，我回了。','夜间主动邀聊','你好几次在夜里邀请 AI 陪你聊聊，给一天留一点说话的时间。'),
    ('探险家','徐霞客','万事通','跟你聊天，出发地是冰箱里的半颗白菜，目的地是黑洞。','跨领域发问','你在几个相隔很远的领域间切换，总能找到新的问题。'),
    ('完美主义者','王家卫','首席修改官','终于懂了。你想再要一版，比第一版更像第一版。','提出迭代修改要求','你经常让 AI 再改一版，上一稿也能成为下一稿的起点。'),
)

# Two distinct cues per turn, followed by conversation and date thresholds. The nighttime
# signal requires an invitation to talk plus the time window. Exploration requires diversity.
PAIRS = tuple((re.compile(a,re.I),re.compile(b,re.I)) for a,b in (
    (r'分工|分配|指派|拆分|派给|安排|分别|协调|调度|派出|委派',r'角色|团队|负责|并行|任务|汇总|协作|代理|智能体|agents?|组员'),
    (r'创业|产品|商业|市场|生意|订阅|用户增长|生意|mvp',r'获客|付费|盈利|商业模式|定价|收入|成本|转化|变现|留存|需求验证|增长策略'),
    (r'实验|假设|对照|检验|变量|验证|测量|分两组|分成两份|各试一次|各做一份|各留一份',r'对照组?|实验组|变量|复现|样本|指标|数据|测量|验证|假设|实验设计|a/b|比较|比一比|看看哪|哪个更|哪份更'),
    (r'设计|创作|绘制|画一|做一|写一|构思|生成|绘画|海报|插画|作曲|摄影',r'配色|构图|色调|插画|海报|水彩|油画|剪纸|手绘|留白|画风|风格|旋律|诗歌|分镜|故事|字体|角色设定'),
    (r'查证|查找|核实|核查|查一查|查一下|验证|找出|给出|追溯|求证|提供|确认|列出|找一下',r'依据|证据|出处|来源|原始文献|原文|引用|可信度|真假|真伪|事实|原始数据'),
    (r'反驳|反例|反方|辩论|质疑|反对|挑战|反证|驳倒',r'结论|立场|论点|论证|观点|假设|理由|逻辑|命题|主张|说法|论据'),
    (r'讲解|教我|解释|学习|学会|入门|讲讲|讲清楚|理解|说说|从头讲|学一下',r'原理|举例|例子|步骤|一步步|循序渐进|零基础|入门|基础|为什么|通俗|小白|练习|概念|推导'),
    (r'方案|预案|选项|选择|备选|路线|决策|策略|计划|备用办法|哪个更适合|哪个更划算',r'对比|风险|利弊|推演|权衡|取舍|如果|应对|比较|优缺点|后果|优劣|可行性|万一|分别有什么坏处'),
    (r'开发|制作|实现|构建|创建|搭建|写个|写一个|写一段|写份|写一个|写脚本|做个|做一个|编写|造个|做一款|帮我写',r'脚本|插件|工具|应用|小程序|机器人|自动化|自动处理|自动整理|原型|程序|工作流|网页'),
    (r'陪我|一起|想和你|跟你|想找人|和我|想聊|听我|说说话',r'聊|说说|聊天|谈谈|说话|分享|今天|故事|睡不着|心情|说一说|听我说'),
    (r'为什么|为何|如果|假如|怎么|能不能|如何|会不会|是否|要是|是什么|怎样|什么样|吗|呢|[?？]',r'.'),
    (r'再|重新|上一版|上版|另一版|换一版|第二版|第三版|之前那版|还要|第一版|改回|继续改|换个|还是|重来',r'改|调|版|换|润色|精简|短|长|删|保留|措辞|微调|重写|重做|细节|修改|优化|自然|修订|修一下'),
))
DOMAINS = tuple(re.compile(r,re.I) for r in (
    '月亮|宇宙|月球|星球|太阳|行星|火星|太空|引力|黑洞|银河|星星|星系',
    '猫|狗|章鱼|企鹅|恐龙|鲸|海豚|蚂蚁|长颈鹿|动物|水母|斑马|熊猫|鱼类|蜜蜂|乌鸦',
    '白菜|厨房|冰箱|咖啡|面包|奶茶|火锅|土豆|煎蛋|蛋糕|烹饪|饺子|豆腐|披萨|菜谱',
    '沙漠|大海|海洋|云朵|山脉|极光|彩虹|南极|火山|地球|海底|地理|天气|雨滴',
    '古代|唐朝|历史|古人|宋朝|秦朝|考古|博物馆|古埃及|罗马帝国',
    '钢琴|音乐|吉他|小提琴|旋律|音符|交响乐|乐器|节奏',
    '蘑菇|植物|树叶|森林|树木|种子|仙人掌|花朵|大树|向日葵',
    '数学|几何|圆周率|质数|无穷大|概率|三角形|物理|光速|时间旅行',
    '语言|诗词|诗歌|汉字|文字|成语|英语|方言|童话|小说',
    '计算机|编程|代码|Python|算法|机器人|人工智能|电脑|程序|网络',
))
TITLE = {p[0] for p in PROFILES}
TEMPLATE_LINES = frozenset(text for p in PROFILES for text in (p[3],p[5]))


def domains(text):
    return {i for i,pat in enumerate(DOMAINS) if pat.search(text)}


# Combining a means, a physical operation and a result is common in everyday
# making as well as in software. A material noun or a lone verb never votes.
HANDWORK = re.compile(
    r'(?:用|拿|靠|利用)[^，。！？]{2,12}(?:搭|拼|缝|制|搭建|编|改|做|钉|粘|裁|折|织|焊|装|扎|造|刻|编织)'
    r'(?:一个|一只|一条|一件|一个能|出|成|个|了个|了一个|一张|一块|一座|一把|一套)[^，。！？]{2,}|'
    r'(?:把|将)[^，。！？]{2,12}(?:缝|拼|做|装|编|焊|折|制|改造|组装|改|钉|搭|拆|织|扎|裁)成[^，。！？]{2,}')
MAKING = ('从材料到手作成品','你在不同的对话里提过用什么、怎么动手，以及想把它做成什么。')


def classify(events, period, witnesses=None):
    """Input has already passed ownership, period, privacy, integrity and noise checks."""
    signals = defaultdict(list)
    explored = set()
    manual = 0
    matched = defaultdict(list)
    for e in events:
        if not e.sid or e.text in TEMPLATE_LINES:
            continue
        day = period.day(e.when)
        timed = isinstance(e.when, dt.datetime)
        hour = e.when.astimezone(period.tz).hour if timed else None
        for i,(a,b) in enumerate(PAIRS):
            left = a.search(e.text)
            craft = i==8 and HANDWORK.search(e.text)
            if not left and not craft:
                continue
            # An unrelated recurrence earlier in a sentence is not an edit request.
            if i == 11 and not re.search(r'上一版|上版|另一版|换一版|第[一二三]版|改回|重来|继续改|重新|'
                                         r'再(?:给我|来|要|帮我|稍微|试着|做|写|把.{0,6})?.{0,2}(?:一版|改|调|换|润色|精简|短|删|微调|修|优化|重写|重做)',e.text):
                continue
            if craft:
                manual += 1
            elif i == 10:
                topics = domains(e.text)
                if not topics:
                    continue
                explored.update(topics)
            else:
                if not any(m.end()<=left.start() or left.end()<=m.start() for m in b.finditer(e.text)):
                    continue
                if i == 9 and (not timed or 6<=hour<22):
                    continue
            date = day-dt.timedelta(days=1) if i==9 and hour<6 else day
            signals[i].append((e.session,date,len(e.text)))
            if witnesses is not None:
                matched[i].append(e)
    ranked = []
    for i, rows in signals.items():
        sessions = len({s for s,_,_ in rows})
        days = len({d for _,d,_ in rows})
        if (sessions<2 or days<2 or len(rows)<3 or (i==10 and len(explored)<3)):
            continue
        ranked.append((sessions,days,len(rows),i))
    if not ranked:
        return None
    ranked.sort(key=lambda r:(-r[0],-r[1],-r[2],r[3]))
    sessions,days,count,i = ranked[0]
    if witnesses is not None:
        witnesses.extend(matched[i])
    name,celebrity,partner,joke,signal,reading = PROFILES[i]
    if i==8 and manual==count:
        signal,reading=MAKING
    per_session = Counter(s for s,_,_ in signals[i])
    return dict(index=i,title=name,celebrity=celebrity,partner=partner,joke=joke,signal=signal,reading=reading,
                sessions=sessions,days=days,count=count,
                brief=sum(n<=20 for _,_,n in signals[i]), repeated=sum(n>1 for n in per_session.values()),
                domains=len(explored) if i==10 else 0,
                secondary=PROFILES[ranked[1][3]][0] if len(ranked)>1 else '',
                tied=sum(item[:3]==ranked[0][:3] for item in ranked))
