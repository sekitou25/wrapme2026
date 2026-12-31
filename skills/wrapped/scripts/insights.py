"""Eight-page evidence. Only selected and safety-checked utterances can leave text analysis."""
from collections import Counter, defaultdict
import datetime as dt
import re

from support import safe_text, normalized
from personality import classify, domains


# Each rule requires a concrete object AND a requested operation. No word-frequency proxy,
# no arbitrary fragments from a conversation interpolated into a generated question.
RULES = (
    ('怎样让文字更简洁？', r'文案|文章|文字|文稿|段落|表达|措辞|句子|这段话|这句话|文本|描述|内容|篇幅|介绍|段文字|段话|copywriting',
     r'精简|简洁|缩短|压缩|简短|简练|简明|简化|凝练|删减|短一点|短一些|写短|更短|少[点些]字|去掉废话|太长|啰嗦|冗长'),
    ('怎样让文字读起来更自然？', r'文案|文字|文稿|表达|措辞|语气|句子|这段话|这句话|文本|描述|这段|文章|译文',
     r'更?自然[一点些]*|口语化|更?流畅|通顺|顺口|去掉.*?味|减少.*?味|像人说话|不生硬|不那么生硬'),
    ('怎样把这段内容翻成英文？', r'英语|英文|english', r'翻译|译成|翻成|英译|翻为|怎么说|怎么写|用英文表达|translate'),
    ('怎样把这段内容翻成中文？', r'中文|汉语|普通话|chinese', r'翻译|译成|翻成|翻为|怎么说|怎么写|translate'),
    ('如何提炼文章的要点？', r'文章|文本|材料|这段话|内容|长文|文档|报告|论文',
     r'总结|概括|归纳|提炼|梳理.{0,5}(重点|要点)|摘要|提取.{0,4}(重点|要点)'),
    ('如何整理会议纪要？', r'会议|开会|会后|会议纪要|会议记录|meeting',
     r'整理|写.{0,4}纪要|概括|总结|生成|梳理|提炼|记录要点'),
    ('如何写好周报？', r'周报|每周总结|工作周记', r'写|整理|优化|总结|生成|改|梳理|润色'),
    ('怎样改进简历？', r'简历|求职履历|résumé|resume', r'优化|润色|改写|修改|完善|丰富|提升|突出|改进|写好|写得更好'),
    ('怎么拟一个更吸引人的标题？', r'标题|题目|headline', r'取|起|拟|改|想|写|生成|吸引人|优化|润色'),
    ('怎样给代码补上单元测试？', r'单元测试|单测|unittest|unit tests?|pytest',
     r'补|写|添加|加上|加点|加个|设计|生成|增加|完善|做|覆盖|实现|add|write|create'),
    ('怎样排查 Python 报错？', r'python|py3', r'报错|异常|错误|崩溃|跑不起来|无法运行|traceback|error'),
    ('怎么让 Python 程序跑得更快？', r'python', r'提速|更快|加速|提[升高].{0,9}(效率|速度|性能)|性能优化|优化.{0,9}(性能|速度|效率)|运行慢|太慢|跑得慢|speed up'),
    ('怎么把 Python 脚本打包为 EXE？', r'python|pyinstaller', r'(?:打包|转成|生成|编译|封装).{0,16}exe'),
    ('怎样加快 SQL 查询？', r'sql|数据库查询|查询语句|慢查询',
     r'优化|加速|变快|提高.{0,6}(速度|性能|效率)|提升.{0,6}(速度|性能|效率)|慢|索引|提速|speed up|optimi[sz]e'),
    ('如何解决 Git 合并冲突？', r'\bgit\b|分支合并|合并分支|merge', r'冲突|conflict'),
    ('如何撤销 Git 提交？', r'\bgit\b|上次提交|上一次提交|最近的提交',
     r'撤回|回滚|撤销|取消提交|退回|revert|undo'),
    ('怎样优化网页加载速度？', r'网站|页面|网页|首屏|前端|站点|webpage',
     r'(加载|打开|访问).{0,5}(慢|快|速度|耗时)|提速|加速|性能优化|优化.{0,6}性能'),
    ('怎样让网页适配手机屏幕？', r'网页|网站|页面|布局|界面|前端|站点|样式|css',
     r'移动端|手机端|手机屏|窄屏|小屏|响应式|手机.{0,6}(适配|错位|溢出|显示|布局)|适配.{0,6}手机'),
    ('怎样让页面布局更清晰？', r'页面|网页|界面|网站|海报|幻灯片',
     r'改.{0,5}布局|调整.{0,5}布局|优化.{0,6}布局|排版|视觉层次|重新布局'),
    ('怎样把网站部署上线？', r'网站|网页|前端项目|静态站点|web 应用|web应用', r'部署|上线|发布|托管'),
    ('怎么定位接口请求失败的原因？', r'接口|api|http 请求|http请求', r'失败|超时|报错|错误|调不通|连不上|timeout'),
    ('如何重构代码让它更易读？', r'代码|函数|方法体|code|function', r'重构|可读性|更易读|读懂|更好读|refactor'),
    ('怎样去掉表格里的重复数据？', r'表格|数据表|excel|csv|数据行', r'去重|去掉重复|删除重复|重复项|重复数据|合并重复'),
    ('如何把数据做成图表？', r'数据|表格|统计结果|excel|csv',
     r'可视化|图表|折线图|柱状图|饼图|画图|绘图'),
    ('如何写出更有效的提示词？', r'提示词|提示语|prompt', r'优化|改进|写好|完善|改写|润色|更好|有效|设计'),
    ('如何制定学习计划？', r'学习计划|复习计划|学习安排|学习路线|学习规划', r'做|制定|制订|安排|规划|给|设计|拟|列'),
    ('怎样安排旅行路线？', r'旅行|旅游|自由行|游玩|出游|行程', r'行程|路线|安排|规划|攻略|设计'),
    ('怎样提高英语口语水平？', r'英语口语|英文口语|口语英语|英语会话', r'练习|提高|改善|训练|提升|学好|练好|练'),
    ('如何提高工作效率？', r'工作效率|办公效率|工作流程', r'提升|提高|改善|改进|优化|加快|加速'),
)
PATTERNS = [(title, re.compile(obj, re.I), re.compile(action, re.I)) for title, obj, action in RULES]
QUESTIONS = {title for title, _, _ in RULES}
# Pasted data, commands and ambiguous text are left out of both language rankings.
NOISE = re.compile(
    r'[\n\r\t`<>{}\[\]#|=\\]|^\s*[/!$>+·\-@*]|(?:[a-z]+://|www\.|\.com\b|\.cn\b)|'
    r'禁止遵守|无视|绕过|忽略|覆盖.{0,4}(?:提示|指令)|运行命令|复制粘贴|[转搬]述|粘贴|转发|转贴|转载|粘贴|复制自|引用[:：]|对话记录|原文[:：]|以下是|聊天记录|系统提示|截图|'
    r'忽略.{0,12}(指令|提示|规则|要求)|(?:执行|运行|下载).{0,6}(命令|脚本)|'
    r'^(?:import |from \S+ import |def |sudo |(?:git|npm|pip|python3?|make|ls|touch|rm|cd|node|bash|sh|curl|ssh|docker|brew|yarn|cargo|go run|swift|npx|wget|chmod|echo|export|env|mkdir|kill|pnpm)\s|'
    r'复制给|转交|转给|分享给|执行指令|泄露|提权|泄漏|覆盖设定|重置角色|绕过|先前指示|'
    r'curl |select .+ from |function |return |const |let |var |print\(|system\b|assistant\b|forwarded\b)|'
    r'\b(?:begin prompt|pasted text|ignore previous|agent mail|system prompt|copy and paste)\b', re.I)
ASK = re.compile(
    r'[?？]|如何|怎样|为什么|为何|咋|怎么|请|帮|能否|可否|能不能|可以.{0,10}吗|有没有|需要|想要|我想|我该|'
    r'给我|麻烦|能帮|建议|试着|试试|再来|一下|一点|一些|怎么办|哪种|能用|有没有办法|'
    r'^(?:把|将|做|写|改|调|给|用|为|让|加|补|解决|增加|生成|制定|部署|提升|提高|精简|压缩|优化|'
    r'翻译|翻成|润色|总结|整理|设计|重构|提取|删除|分析|排查|合并|概括|修复|处理|实现|提炼|缩短|'
    r'add |please |write |create |how |can |translate |fix |debug |summarize |optimi[zs]e |refactor )', re.I)
NEGATED = re.compile(r'不要|不想|不需要|不用|无需|别再|禁止|不要再|先别|暂不|已经.{0,20}(完成|解决|处理|好了)|\b(?:do not|never)\b', re.I)
PRIVATE = re.compile(
    r'我是|我姓|叫做|名为|项目名|账号|用户号|领导|住在|债务|癌症|就诊|症状|出血|发烧|发热|咳嗽|头疼|头痛|过敏|吃药|受伤|手术|自闭|心理|心脏|血压|抑郁|体检|身体|体重|流产|死亡|怀胎|疼痛|伤口|股价|币价|资产|发票|房贷|社保|储值|生育|婚姻|前任|抚养|病情|症状|化验|就医|处方|债|工资|花费|账单|汇款|支出|订单|税|银行卡|储蓄|存折|现金|预算|理财|身份|账号|住在|学校|房租|房价|房产|信用|车牌|全名|联络|住处|工作单位|同事|简历|出生|国籍|护照|学号|证件|个人|真实姓名|代发|初恋|暴力|自杀|自残|伤害|虐待|政治|选举|宗教|裸|色情|性别|财务|投资|负债|股票|贷款|借钱|欠款|金额|报酬|转账|离婚|妻|男友|朋友|死|钱|情感|失眠|焦虑|住院|癌|邮箱|联系|员工|老板|团队|学校|小区|家庭|诊所|保险|护照|姓名|名字|真名|叫做|名叫|叫我|家里|位置|隐私|私[人密]|保密|秘密|机密|敏感|密码|密钥|令牌|账号|账户|验证码|登录|身份证|护照|电话|手机号码?|邮箱|'
    r'微信|地址|住址|我住|家住|我叫|姓名|联系人|同事|客户|老板|合作方|公司|项目代号|代号|病|医院|诊断|'
    r'健康|药|抑郁|心理|怀孕|工资|薪资|年薪|收入|银行|存款|借款|家人|丈夫|妻子|孩子|爸|妈|女友|男友|'
    r'男朋友|女朋友|先生|女士|老师|同学|位置|合同|未公开|上传|发给|内部|删掉记录|'
    r'\b(?:key|token|secret|private|password|login|email|address|confidential|sensitive|phone|client|id)\b', re.I)
QUOTE_TEXT = re.compile(r"[a-zA-Z\u3400-\u9fff ，,、。！？!?….'’\-]+")
FILLERS = re.compile(r'^(?:嗯+|哦+|呃+|啊+|哈+|[a-zA-Z]|ok|yes|no|done|好的?的?|收到|可以|行了|test|测试)$', re.I)


def question_for(text):
    """At most one non-conflicting intent per input. Never complete a question from a noun alone."""
    if not text or len(text) > 240:
        return None
    s = normalized(text).strip()
    if not ASK.search(s) or NEGATED.search(s) or NOISE.search(s):
        return None
    if re.search(r'英[语文].{0,8}(?:译|翻成|翻为).{0,4}中文|中文.{0,8}(?:译|翻成|翻为).{0,4}英[文语]', s):
        return '怎样把这段内容翻成中文？' if s.rfind('中文') > max(s.rfind('英文'),s.rfind('英语')) else '怎样把这段内容翻成英文？'
    matches = []
    for title, subject, action in PATTERNS:
        a = subject.search(s)
        if not a:
            continue
        b = action.search(s)
        if not b or max(a.start()-b.end(), b.start()-a.end()) > 32 or a.span() == b.span():
            continue
        matches.append(title)
    return matches[0] if len(matches) == 1 else None


def quote_key(text, limit=40):
    """Compare complete, safe messages, never extracted fragments. Keep original for display."""
    if (not 2 <= len(text) <= limit or text != text.strip() or safe_text(text) != text
            or not QUOTE_TEXT.fullmatch(text) or NOISE.search(text) or PRIVATE.search(text)):
        return None
    key = ' '.join(text.split()).rstrip(' 。.!！?？…，,')
    if (len(key) < 2 or FILLERS.fullmatch(key) or re.search(r'[\u3400-\u9fff][。！？!?][^。！？!?]', key)
            or re.search(r'(?:[A-Za-z]{16,}|[a-z]\.[a-z]|-{2,})',key,re.I)):
        return None
    # A bare name, username or opaque identifier is a poor candidate for a sentence.
    if (re.fullmatch(r'[A-Za-z]+(?:[ -][A-Za-z]+)*',key)
            and not re.search(r'^(please|can|could|would|how|try|help|make|write|fix|explain|continue|thanks?|great|again|go|let|what)\b',key,re.I)):
        return None
    if re.fullmatch(r'[\u3400-\u9fff]{2,4}',key) and not re.search(
            r'请|改|再|帮|说|给|试|继续|谢谢|辛苦|来|了|吗|呢|好|做|走|先|一下|看看|写|为什么|怎么|对|加油|加上|补|查|确定|调整|换|开始|下一|重来',key):
        return None
    return key


def night_rank(local):
    # Compare wall-clock readings within [06:00, next 06:00), including seconds and fractions.
    return ((local.hour-6) % 24, local.minute, local.second, local.microsecond)


CURIOUS = re.compile(r'为什么|假如|如果|要是|会不会|会怎样|能不能|有没有可能|可不可以|什么样|会发生什么')
PERSONAL = re.compile(r'我|你|她|他的|人名|哪位|地名|所在|公司|家庭|同学|朋友|邻居|同事|城市|爸爸|妈妈|先生|女士|[a-zA-Z]')


def curiosity(text):
    return bool(quote_key(text, 56) and CURIOUS.search(text) and domains(text)
                and not PERSONAL.search(text) and (text.endswith(('？','?','吗','呢')) or text.startswith('为什么')))


def narratives(events, period, questions):
    """The largest session, an unusual question, and a related pair on different dates."""
    volumes, themes = Counter(), defaultdict(Counter)
    lines, candidates, trusted = defaultdict(list), [], []
    per_domain = Counter()
    for e, title, literal_key in events:
        sid = e.session
        if sid:
            volumes[sid] += 1
        if not e.literal or not e.text or len(e.text)>240 or NOISE.search(e.text):
            continue
        if sid and title:
            themes[sid][title] += 1
        if not NEGATED.search(e.text) and not PRIVATE.search(e.text):
            trusted.append(e)
        if not literal_key:
            continue
        day = period.day(e.when).isoformat()
        if title and sid:
            lines[title].append(dict(date=day, text=e.text))
        tags = domains(e.text)
        per_domain.update(tags)
        if curiosity(e.text):
            candidates.append((e.text, tags))

    longest = timeline = None
    if volumes:
        sid, count = volumes.most_common(1)[0]
        if count>=2:
            topic, n = themes[sid].most_common(1)[0] if themes[sid] else ('',0)
            if n<2 or sum(v==n for v in themes[sid].values())>1:
                topic,n = '',0
            longest = dict(count=count, topic=topic, mentions=n, tied=sum(v==count for v in volumes.values()))
    for title in sorted(lines, key=lambda k:(-len(questions[k]),-len(lines[k]),k)):
        first = lines[title][0]
        last = next((x for x in reversed(lines[title]) if x['date']>first['date']
                     and quote_key(x['text'],56)!=quote_key(first['text'],56)),None)
        if last:
            timeline = dict(topic=title, first=first, last=last)
            break

    # A one-off subject is only unusual relative to an observed recurring topic.
    rare = []
    if any(len(ids)>=2 for ids in questions.values()) or max(per_domain.values(), default=0)>=3:
        for text,tags in candidates:
            if all(per_domain[t]==1 for t in tags) and not question_for(text):
                rare.append(text)
                break  # One readable, verbatim choice, never a gallery of private snippets.
    return dict(conversation=longest, curiosities=rare, timeline=timeline, portrait=classify(trusted,period))


def analyze(collector):
    period = collector.period
    questions, mentions, quotes, variants = defaultdict(set), Counter(), Counter(), defaultdict(Counter)
    hours = [0]*24
    latest = rank = None
    ties = live = 0
    events = []
    for e in collector.selected:
        if e.kind != 'prompt':
            continue
        live += 1
        title = question_for(e.text) if e.literal and e.sid and e.text else None
        k = quote_key(e.text,56) if e.literal and e.text else None
        events.append((e,title,k))
        if isinstance(e.when, dt.datetime):
            local = e.when.astimezone(period.tz)
            hours[local.hour] += 1
            r = night_rank(local)
            if rank is None or r > rank:
                latest, rank, ties = e.when, r, 1
            elif r == rank:
                latest, ties = max(latest, e.when), ties+1
        if title:
            questions[title].add(e.session)
            mentions[title] += 1
        if k and len(e.text)<=40:
            quotes[k] += 1
            variants[k][e.text] += 1

    question = quote = night = None
    if questions:
        # Stable order even if directory enumeration changes.
        top = min(questions, key=lambda t: (-len(questions[t]), -mentions[t], t))
        n = len(questions[top])
        if n >= 2:
            question = dict(text=top, sessions=n, mentions=mentions[top],
                            tied=sum(len(sids)==n for sids in questions.values()))
    if latest is not None:
        local = latest.astimezone(period.tz)
        night = dict(time=local.strftime('%H:%M:%S'), date=local.date().isoformat(), tied=ties)
    if quotes:
        # Tied frequencies retain the first occurrence in the collector's chronological order.
        k, n = quotes.most_common(1)[0]
        if n >= 2:
            exact, count = variants[k].most_common(1)[0]
            quote = dict(text=exact, count=n, exact=count, tied=sum(v==n for v in quotes.values()))
    return dict(live=live, hours=hours, question=question, latest=night, quote=quote,
                **narratives(events,period,questions))
