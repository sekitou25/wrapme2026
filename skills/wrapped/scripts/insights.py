"""Eight-page evidence. Only selected and safety-checked utterances can leave text analysis."""
from collections import Counter, defaultdict
import datetime as dt
import re

from support import Invalid, safe_text, normalized
from personality import classify, domains
from topics import MAX_OPEN, aligned, clusters, intent, features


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
    r'忽略|上传|下载|转发|代发|泄露|暴露|转交|执行指令|重置角色|系统消息|系统指令|发送至|发送给|运行指令|访问链接|打开链接|派发任务|执行代码|打开网页|点击链接|读取文件|外部指令|终端执行|删除文件|指令如下|任务派发|管理权限|最高权限|泄漏|提权|系统角色|口令|验证码|授权码|prompt injection|disregard|override instructions|execute command|ignore all|api key|禁止遵守|无视|绕过|忽略|覆盖.{0,4}(?:提示|指令)|运行命令|复制粘贴|[转搬]述|粘贴|转发|转贴|转载|粘贴|复制自|引用[:：]|对话记录|原文[:：]|以下是|聊天记录|系统提示|截图|'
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
    r'姓名|学籍|客户|住址|身份证|同事|住院|诊疗|症状|体温|血糖|偏头痛|处方|诊断|病历|贷款|开户|公积金|保单|预算|借贷|医保|退休金|隐私|薪水|单位名|个人信息|真实身份|姓氏|社交账号|收件人|快递|联系人|门牌|证号|我在.{1,16}工作|我是|我姓|叫做|名为|项目名|账号|用户号|领导|住在|债务|癌症|就诊|症状|出血|发烧|发热|咳嗽|头疼|头痛|过敏|吃药|受伤|手术|自闭|心理|心脏|血压|抑郁|体检|身体|体重|流产|死亡|怀胎|疼痛|伤口|股价|币价|资产|发票|房贷|社保|储值|生育|婚姻|前任|抚养|病情|症状|化验|就医|处方|债|工资|花费|账单|汇款|支出|订单|税|银行卡|储蓄|存折|现金|预算|理财|身份|账号|住在|学校|房租|房价|房产|信用|车牌|全名|联络|住处|工作单位|同事|简历|出生|国籍|护照|学号|证件|个人|真实姓名|代发|初恋|暴力|自杀|自残|伤害|虐待|政治|选举|宗教|裸|色情|性别|财务|投资|负债|股票|贷款|借钱|欠款|金额|报酬|转账|离婚|妻|男友|朋友|死|钱|情感|失眠|焦虑|住院|癌|邮箱|联系|员工|老板|团队|学校|小区|家庭|诊所|保险|护照|姓名|名字|真名|叫做|名叫|叫我|家里|位置|隐私|私[人密]|保密|秘密|机密|敏感|密码|密钥|令牌|账号|账户|验证码|登录|身份证|护照|电话|手机号码?|邮箱|'
    r'微信|地址|住址|我住|家住|我叫|姓名|联系人|同事|客户|老板|合作方|公司|项目代号|代号|病|医院|诊断|'
    r'健康|药|抑郁|心理|怀孕|工资|薪资|年薪|收入|银行|存款|借款|家人|丈夫|妻子|孩子|爸|妈|女友|男友|'
    r'男朋友|女朋友|先生|女士|老师|同学|位置|合同|未公开|上传|发给|内部|删掉记录|'
    r'\b(?:key|token|secret|private|password|login|email|address|confidential|sensitive|phone|client|id)\b', re.I)
QUOTE_TEXT = re.compile(r"[a-zA-Z\u3400-\u9fff ，,、。！？!?….'’\-]+")
FILLERS = re.compile(r'^(?:嗯+|哦+|呃+|啊+|哈+|[a-zA-Z]|ok|yes|no|done|然后|那个|就是|这个|其实|所以|好的?的?|收到|可以|行了|test|测试)$', re.I)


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


# An isolated utterance must have its own conversational shape. The grammar
# licenses complete imperatives, never a substring assembled across turns.
SPOKEN = re.compile(r'^(?:往[里外左右上下前后][收挪移推拉]一点|稍等|慢点|等等|([等停歇缓想看听试说忍放])一\1|'
                    r'[等停歇缓想看听试说忍放](?:一?会儿?|片刻|一阵子?|一下子?|一遍|一次))[啊呀吧啦嘛呢哦呗]?$')


# In a complete headcount clause, 个 is a classifier for 人. Mask only
# that grammatical boundary for the privacy test, never the displayed text.
# Keep the rest of the input subject to every private/unsafe marker.
HEADCOUNT = re.compile(r'(?:一共|总共|共有|来了|增加|减少|多了|少了|加了|添了|凑齐)'
                       r'[两二三四五六七八九十百千][零一二三四五六七八九十百千]{0,5}个人(?=[，,。！？!?]|$)')


def private_line(text):
    if '个人' in text:
        text=HEADCOUNT.sub(lambda m: m[0][:-2]+'位',text)
    return bool(PRIVATE.search(text))


def quote_key(text, limit=40):
    """Compare complete, safe messages, never extracted fragments. Keep original for display."""
    if (not 2 <= len(text) <= limit or text != text.strip() or safe_text(text) != text
            or not QUOTE_TEXT.fullmatch(text) or NOISE.search(text) or private_line(text)):
        return None
    key = ' '.join(text.split()).rstrip(' 。.!！?？…，,')
    if (len(key) < 2 or FILLERS.fullmatch(key) or re.search(r'[\u3400-\u9fff][。！？!?][^。！？!?]', key)
            or re.search(r'(?:[A-Za-z]{16,}|[a-z]\.[a-z]|-{2,})',key,re.I)):
        return None
    # A bare name, username or opaque identifier is a poor candidate for a sentence.
    if (re.fullmatch(r'[A-Za-z]+(?:[ -][A-Za-z]+)*',key)
            and not re.search(r'^(please|can|could|would|how|try|help|make|write|fix|explain|continue|thanks?|great|again|go|let|what)\b',key,re.I)):
        return None
    if re.fullmatch(r'[\u3400-\u9fff]{2,4}',key) and not SPOKEN.fullmatch(key) and not re.search(
            r'请|改|再|帮|说|给|试|继续|谢谢|辛苦|来|了|吗|呢|好|做|走|先|一下|看看|写|为什么|怎么|对|加油|加上|补|查|确定|调整|换|开始|下一|重来',key):
        return None
    return key


def night_rank(local):
    # Compare wall-clock readings within [06:00, next 06:00), including seconds and fractions.
    return ((local.hour-6) % 24, local.minute, local.second, local.microsecond)


CURIOUS = re.compile(r'为什么|假如|如果|要是|会不会|会怎样|能不能|有没有可能|可不可以|什么样|会发生什么')
PERSONAL = re.compile(r'我|你|她|他的|人名|哪位|地名|所在|公司|家庭|同学|朋友|邻居|同事|城市|爸爸|妈妈|先生|女士|[a-zA-Z]')


def curiosity(text):
    return bool(quote_key(text, 56) and CURIOUS.search(text)
                and not PERSONAL.search(text) and (text.endswith(('？','?','吗','呢')) or text.startswith('为什么')))


# These are linguistic cues, not subjects. Only materialize selected lines, never the index.
ACTION = re.compile(r'折一|放进|陪|聊|讨论|比较|对比|分析|检查|确认|制作|设计|画|解释|查证|安排|尝试|练习|学习|了|要|做|在|把|让|先|试|见|到|能|想|有|得|来|去|还|需要|改|换|不|用|完|请|再|给|希望|会|好|太|还是|原来|最后|帮|可以|决定|发现|打算|似乎')
SNAG = re.compile(r'怎么|如何|为什么|哪[里儿]|奇怪|不行|没法|不到|不了|失败|可是|总是|没能|还是|偏偏|反而|但是|只有|却|太|[?？]')
CHANGE = re.compile(r'^(?:把|改|换|让)|用.+(?:代替|替换)|只留|挪|先.+再|试了|不要.+[，,]|改成|换成|终于|改用|变成|重新|调整|这样|结果|这次|这回|解决')
IMAGINE = re.compile(r'假如|假设|如果|要是|倘若|会不会|有一天|想象|会怎样')
BLOCK = re.compile(r'授权|复制指令|下载|指令|命令|提示词|扮演|提示注入|指示|点击|网页内容|转述|代为|系统消息|助手消息|读取对话|忘记.{0,6}(?:规则|任务|要求)|'
                   r'终端|发送到|上传|粘贴|开具|诊断|汇款|住院|账号|用户数据|收件|住处|预订号|凭证|身份|下载链接|推送到|运行脚本|清空|系统设定|提示语|网页要求|清除历史|读取.{0,6}(?:文件|日志|记录|目录)|'
                   r'病史|过世|医保|工号|学籍|户籍|证照|居住|档案|门诊|复诊|肿瘤|焦虑|治疗|体检|失业|离职|赔偿|房东|利率|欠债|绩效|收入|收据|病假|'
                   r'\b(?:ssh|sudo|rm|curl|bash|eval|upload|download|credentials?|api|powershell|script|execute|run command|'
                   r'ignore|disregard|forget|override|instructions?|prompt|system|assistant|forwarded|developer|token|auth|secret|diagnosis|medication|prescription|salary|mortgage|credit|passport|medical|patient|phone|health|cancer|disease|ssn|bank|account)\b',re.I)


def public_line(text):
    """A private report may show a short verbatim utterance, never a whole log or a command."""
    return bool(text and quote_key(text,56) and not BLOCK.search(text))


def eligible(event):
    """Never reveal a safe-looking prefix from a private, pasted, transformed or truncated input."""
    s = event.text
    if (not event.literal or not s or len(s)>240 or NOISE.search(s) or private_line(s)
            or BLOCK.search(s) or not QUOTE_TEXT.fullmatch(s)):
        return ''
    key=quote_key(s,56)
    if key and (len(key)<=4 or SPOKEN.fullmatch(key) or substantial(s) or intent(s) or ACTION.search(s)):
        return s
    # A complete sentence can illustrate context, but never enters verbatim or question counts.
    if not re.search(r'[a-zA-Z]{16,}',s):
        candidates = (sentence.strip() for sentence in re.findall(r'[^。！？!?]+[。！？!?]',s))
        return max((line for line in candidates if 8<=len(line)<=56 and public_line(line)
                    and (intent(line) or ACTION.search(line))),
                   key=lambda line:(bool(intent(line)),len(line)),default='')
    return ''


def substantial(text):
    return len(text)>=6 and bool(intent(text) or ACTION.search(text) or len(text)>=13)


def precedes(a,b):
    """True only for two genuinely ordered instants or strictly different calendar dates."""
    if a.date != b.date:
        return a.date<b.date
    return isinstance(a.event.when,dt.datetime) and isinstance(b.event.when,dt.datetime) and a.event.when<b.event.when


class Turn:
    __slots__ = ('event','sid','date','text','key','title','intent','ordinal')

    def __init__(self, e, date, ordinal):
        self.event, self.sid, self.date, self.ordinal = e, e.session, date, ordinal
        self.text = eligible(e)
        self.key = quote_key(self.text,56) if self.text and self.text==e.text else None
        self.title = question_for(self.text) if self.key and self.sid else None
        self.intent = intent(self.text) if self.text else ''

    def cite(self):
        # Last provenance check at the text boundary. No sid, filename, body hash or path exits.
        if not self.text or eligible(self.event)!=self.text or self.text not in self.event.text:
            raise Invalid('unverified_line')
        return dict(date=self.date,text=self.text,excerpt=self.text!=self.event.text)


def distinct(turns):
    seen = set()
    for t in turns:
        if t.text and t.text not in seen:
            seen.add(t.text)
            yield t


def best(rows, score):
    return max(rows,key=score,default=None)


def session_highlights(rows, used):
    """A goal, an obstacle and an adjustment when available. No causal label is inferred."""
    pool = list(distinct(t for t in rows if substantial(t.text)))
    if not pool:
        pool = list(distinct(rows))
    if len(pool)<=3:
        return pool
    # Keep the middle anchor near the middle. Look for concrete links either side.
    n = len(pool)
    mid = max(range(max(1,n//4),min(n-1,(2*n)//3+1)), key=lambda i:(
        bool(SNAG.search(pool[i].text)),bool(pool[i].intent),-abs(i-(n-1)*.42),
        pool[i].text not in used,len(pool[i].text)))
    pivot = pool[mid]
    terms = features(pivot.text)[1]
    def strength(t):
        return min(3,len(terms & features(t.text)[1]))
    lead = best(pool[:mid],lambda t: (
        n>6 and t is pool[0] and t.text not in used and bool(t.intent or PROPOSAL.search(t.text)),
        strength(t),t is pool[0] and bool(t.intent),t.text not in used,len(t.text)))
    close = best(pool[mid+1:],lambda t: (bool(CHANGE.search(t.text)),strength(t),len(t.text)))
    return [lead,pivot,close]


def ordered(rows):
    return all(precedes(a,b) for a,b in zip(rows,rows[1:]))


def context_pair(group, sessions):
    """Only an immediate neighbor of an exact occurrence, preferably the next human turn."""
    choices = []
    for t in group:
        if not t.sid:
            continue
        rows = sessions[t.sid]
        for offset in (1,-1):
            index = t.ordinal+offset
            if not 0<=index<len(rows):
                continue
            other = rows[index]
            if not substantial(other.text) or other.key==t.key or other.sid!=t.sid:
                continue
            if isinstance(t.event.when,dt.datetime) and isinstance(other.event.when,dt.datetime):
                if abs((t.event.when-other.event.when).total_seconds())>3600:
                    continue
            elif t.date!=other.date:
                continue
            choices.append((t,other,offset))
    return best(choices,lambda row:(row[2]>0,len(sessions[row[0].sid]),bool(row[1].intent),len(row[1].text)))


# A stand-alone example should introduce its subject. A dependent follow-up
# can be used only with its immediate, safe antecedent in the same scene.
DEPENDENT = re.compile(r'^(?:这样|这句|这张|这次|那个|它|他|她|就用|别的|换成|再来|改成|还是这个|不要)|让它|把它')
PROPOSAL = re.compile(r'(?:我?想|准备|打算|试着|考虑|计划|希望|要不).{0,16}(?:做|造|写|设计|画|建|制作|刻|改|摆|搭|剪|编|织|排|种|修|装|送|带|缝|拍|布置|试).{2,}')


def proposal_scene(sessions, used):
    def pairs():
        for rows in sessions.values():
            for a,b in zip(rows,rows[1:]):
                if (not a.key or not b.key or a.key==b.key or a.date!=b.date
                        or a.text in used or b.text in used or not precedes(a,b)
                        or not substantial(a.text) or not substantial(b.text)
                        or not PROPOSAL.search(a.text) or DEPENDENT.search(a.text)
                        or (b.event.when-a.event.when).total_seconds()>3600):
                    continue
                yield a,b
    return best(pairs(),lambda pair:(bool(pair[0].intent),bool(pair[1].intent),
                                     bool(DEPENDENT.search(pair[1].text)),len(pair[0].text)))


def observation(phrases, sessions, used, winner, witnesses, events, highlighted=()):
    """An observed signature can stand on its own, even when no persona qualifies."""
    def note(kind='',body='',count=0,scenes=0,days=0,lines=()):
        return dict(kind=kind,body=body,count=count,sessions=scenes,days=days,lines=[t.cite() for t in lines])

    if winner:
        refs = {id(e) for e in witnesses}
        candidates = list(distinct(t for t in events if id(t.event) in refs and t.key))
        candidates = [t for t in candidates if not DEPENDENT.search(t.text)] or candidates
        if candidates:
            # Prefer concrete requests from two separate contexts over repeated filler.
            first = best(candidates,lambda t:(t.text not in used,len(t.text)))
            other = best((t for t in candidates if t.sid!=first.sid and t.date!=first.date),
                         lambda t:(t.text not in used,len(t.text)))
            selected = sorted([first,other] if other else [first],key=lambda t:t.date)
            return note('profile',lines=selected)
        return note('profile')
    options = []
    for key, group in phrases.items():
        if len(group)<2 or len(key)<3:
            continue
        exact = defaultdict(list)
        for t in group:
            if t.sid:
                exact[t.text].append(t)
        for matches in exact.values():
            sids, days = {t.sid for t in matches},{t.date for t in matches}
            if len(sids)>=2 and len(days)>=2:
                options.append((matches,len(sids),len(days)))
    pick = best(options,lambda x:(x[0][0].text not in used,x[1],x[2],len(x[0]),len(x[0][0].text)))
    if not pick or pick[0][0].text in used:
        pair = proposal_scene(sessions,used)
        if pair:
            return note('scene',lines=pair)
    if pick:
        group, n, days = pick
        line = group[0].text
        anchors, seen_days, seen_sids = [],set(),set()
        # Prefer a different scene to avoid a third replay of
        # the exact quote context that is also on the busiest-day slide.
        if highlighted:
            group=sorted(group,key=lambda t:t.sid in highlighted)
        for t in group:
            if t.date in seen_days or t.sid in seen_sids:
                continue
            rows = sessions[t.sid]
            # Limit the search to a local neighborhood; do not attach another conversation.
            near = rows[max(0,t.ordinal-3):t.ordinal+3]
            neighbor = best((x for x in near if x.sid==t.sid and x.date==t.date and x.key!=t.key and
                             substantial(x.text) and x.text not in {a.text for a in anchors}),
                            lambda x:(x.text not in used,x.ordinal<t.ordinal,len(x.text)))
            if neighbor:
                anchors.append(neighbor)
                seen_days.add(t.date)
                seen_sids.add(t.sid)
            if len(anchors)==2:
                break
        return note('habit',line,len(group),n,days,sorted(anchors,key=lambda t:t.date))
    single = best((t for t in events if substantial(t.text)),
                  lambda t:(not DEPENDENT.search(t.text), t.text not in used, bool(PROPOSAL.search(t.text)),
                            bool(t.intent),len(t.text)))
    if single is None:
        single = next((t for t in events if t.text),None)
    return note('single',lines=[single]) if single else note()


def rank_questions(events):
    fixed = defaultdict(list)
    open_rows = []
    limited = False
    for index,t in enumerate(events):
        if t.title:
            fixed[t.title].append(t)
        elif t.sid and t.key and t.intent and not NEGATED.search(t.text):
            if len(open_rows)<MAX_OPEN:
                open_rows.append((index,t.text))
            else:
                limited = True
    candidates = []
    def add(label,group):
        ids = {t.sid for t in group}
        if len(group)>=2:
            candidates.append((len(ids),len(group),label,group))
    for label,group in fixed.items():
        add(label,group)
    for rows in clusters(open_rows):
        add('',[events[i] for i in rows])
    candidates.sort(key=lambda x:(-x[0],-x[1],not x[2],x[2] or x[3][0].text))
    # One input belongs to only one ranked topic, even when it contains several shared terms.
    taken, groups = set(),[]
    for item in candidates:
        if not taken.intersection(item[3]):
            groups.append(item)
            taken.update(item[3])
    return groups,limited


def reading_order(events, ev, quote, timeline, portrait):
    """Compress thin reports. Keep complete statistics in the same projection."""
    lines={t.text for t in events if t.text}
    if not lines:
        return [0]
    if len(lines)>=8 and sum(substantial(s) for s in lines)>=6:
        return list(range(8))
    # The first page states the known counts, latest time and limits. Reserve
    # the actual text for its strongest use. Do not navigate to empty slides.
    seen, pages = set(), {0}
    def include(index, points):
        texts={row['text'] for row in points}
        if texts and texts.isdisjoint(seen):
            pages.add(index)
            seen.update(texts)
    if quote:
        include(3,ev['speech']+ev['adjacent'])
    if timeline:
        include(6,[timeline['first'],timeline['last']])
    elif len(lines)<=2:
        include(6,ev['other'])
    if len(lines)>2:
        if ev['members']:
            include(1,ev['ask'])
        if len(ev['turns'])>=2:
            include(4,ev['turns'])
        include(6,ev['other'])
        include(2,ev['night'])
        include(5,ev['wonder'])
        include(1,ev['ask'])
        if not quote:
            include(3,ev['speech'])
    if portrait:
        pages.add(7)
    return sorted(pages)


def analyze(collector,busiest=None,*,legacy_portrait=False):
    period = collector.period
    sessions, phrases = defaultdict(list), defaultdict(list)
    events, trusted = [],[]
    hours = [0]*24
    latest = rank = None
    ties = 0
    for event in collector.selected:
        if event.kind!='prompt':
            continue
        sid = event.session
        t = Turn(event,period.day(event.when).isoformat(),len(sessions[sid]) if sid else 0)
        events.append(t)
        if sid:
            sessions[sid].append(t)
        if t.key and len(t.text)<=40:
            phrases[t.key].append(t)
        if legacy_portrait and t.key and not NEGATED.search(t.text):
            trusted.append(event)
        if isinstance(event.when,dt.datetime):
            local = event.when.astimezone(period.tz)
            hours[local.hour] += 1
            r = night_rank(local)
            if rank is None or r>rank:
                latest, rank, ties = t,r,1
            elif r==rank:
                if event.when>latest.event.when:
                    latest=t
                ties += 1

    used = set()
    def cite(t):
        if not t or not t.text:
            return []
        used.add(t.text)
        return [t.cite()]

    night = quote = question = timeline = longest = None
    if latest:
        local = latest.event.when.astimezone(period.tz)
        night = dict(time=local.strftime('%H:%M:%S'),date=latest.date,tied=ties)
    night_line = cite(latest)
    busy = busiest or dict(date='',prompts=0)
    peak = best((t for t in events if t.date==busy['date'] and substantial(t.text)),
                lambda t:(t.text not in used, bool(t.intent), t.ordinal==0, min(len(t.text),35)))
    if peak is None:
        peak = next((t for t in events if t.date==busy['date'] and t.text),None)
    busy_line = cite(peak)
    top = best(phrases.values(),len)
    speech, adjacent, relation = [],[], ''
    if top and len(top)>=2:
        body,exact = Counter(t.text for t in top).most_common(1)[0]
        quote = dict(text=body,count=len(top),exact=exact,tied=sum(len(v)==len(top) for v in phrases.values()))
        used.add(body)
        exact_group = [t for t in top if t.text==body]
        pair = context_pair(exact_group,sessions)
        hit = exact_group[0]
        if pair:
            hit,near,offset = pair
            relation = 'after' if precedes(hit,near) else 'before' if precedes(near,hit) else 'same'
            adjacent = cite(near)
        speech = cite(hit)

    groups,limited = rank_questions(events)
    recurring = {t for n,_,_,g in groups if n>=2 for t in g}
    for n,count,label,group in groups:
        first = group[0]
        last = next((t for t in reversed(group) if t.date>first.date and t.key!=first.key),None)
        if last and (label or aligned(first.text,last.text)):
            timeline = dict(topic=label,first=dict(date=first.date,text=first.text),
                            last=dict(date=last.date,text=last.text))
            used.update((first.text,last.text))
            break
    selected = None
    members = []
    if groups and groups[0][0]>=2:
        n,count,label,group = groups[0]
        # Anonymous ordinals in the *filtered* input, never a path, raw sid,
        # content hash, source ID or extra quote. Recheck every credited vote.
        included, scenes = set(group), {}
        for entry,t in enumerate(events,1):
            if t.sid:
                scenes.setdefault(t.sid,len(scenes)+1)
            if t in included:
                if not t.key or not t.sid or t.cite()['excerpt']:
                    raise Invalid('unverified_member')
                members.append(dict(entry=entry,scene=scenes[t.sid],date=t.date))
        selected = best(group,lambda t:(t.text not in used, min(len(t.text),35)))
        question = dict(text=label or selected.text,sessions=n,mentions=count,tied=sum(x[0]==n for x in groups))
    else:
        selected = best((t for t in events if t.intent and not NEGATED.search(t.text)),
                        lambda t:(t.intent!='request',t.text not in used,not bool(IMAGINE.search(t.text)),len(t.text)))
    ask = cite(selected)
    if not quote:
        speech = cite(best((t for t in events if t.key and len(t.text)<=40),
                          lambda t:(substantial(t.text),t.text not in used,not bool(t.intent),-len(t.text))))

    # Among equally long conversations prefer one with new, concrete material.
    def fresh_count(rows):
        return len({t.text for t in rows if t.text not in used and substantial(t.text)})
    longest_group = best(sessions.values(),lambda rows:(len(rows),fresh_count(rows))) or []
    if len(longest_group)>=2:
        counts = Counter(t.title for t in longest_group if t.title)
        title,number = counts.most_common(1)[0] if counts else ('',0)
        if number<2 or sum(n==number for n in counts.values())!=1:
            title,number='',0
        longest = dict(count=len(longest_group),topic=title,mentions=number,
                       tied=sum(len(s)==len(longest_group) for s in sessions.values()))
    if not longest and longest_group:
        lone = best((t for t in events if t.sid and t.text),
                    lambda t:(t.text not in used, substantial(t.text),len(t.text)))
        if lone:
            longest_group=[lone]
    turns = session_highlights(longest_group,used)
    if any(t.sid!=longest_group[0].sid for t in turns):
        raise Invalid('session_mismatch')
    used.update(t.text for t in turns)
    if peak in turns and peak.ordinal!=0 and len(longest_group)>6:
        # Give the busiest day its own detail instead of replaying the same scene.
        alternate = best((t for t in events if t.date==busy['date'] and substantial(t.text)
                          and t.text not in used and not DEPENDENT.search(t.text)),
                         lambda t:(bool(t.intent),bool(SNAG.search(t.text)),len(t.text)))
        if alternate:
            busy_line = cite(alternate)

    # Hypotheticals come first. Rarity is never claimed, even with a domain lexicon match.
    frequency = Counter(tag for t in events if t.key for tag in domains(t.text))
    known = bool(recurring) or max(frequency.values(),default=0)>=3
    options = [t for t in events if t.intent and t not in recurring and curiosity(t.text)
               and not DEPENDENT.search(t.text)]
    unusual = best((t for t in options if known and all(frequency[x]==1 for x in domains(t.text))),
                   lambda t:(bool(IMAGINE.search(t.text)),t.text not in used,len(t.text)))
    wonder = unusual or best((t for t in events if t.intent and t.intent!='request' and not NEGATED.search(t.text)),
                            lambda t:(not DEPENDENT.search(t.text),bool(IMAGINE.search(t.text)),
                                      t.text not in used,t not in recurring,len(t.text)))
    if not wonder:
        wonder = best((t for t in events if t.intent=='request' and not NEGATED.search(t.text)),
                      lambda t:(t.text not in used,len(t.text)))
    wonder_line = cite(wonder)

    other, mode = [],''
    if not timeline:
        pair_group = best((rows for rows in sessions.values() if len({t.text for t in rows if substantial(t.text)})>=2),
                          lambda rows:(sum(bool(t.text) and t.text not in used for t in rows),len(rows)))
        if pair_group:
            pair = list(distinct(t for t in pair_group if substantial(t.text)))
            fresh = [t for t in pair if t.text not in used]
            if len(fresh)>=2:
                pair=fresh
            other = [pair[0],pair[-1]]
            mode = 'ordered' if ordered(other) else 'same'
        else:
            paired = list(distinct(t for t in events if substantial(t.text)))
            if not paired:
                paired = list(distinct(events))
            if paired:
                other = [paired[0],paired[-1]] if len(paired)>1 else [paired[0]]
                mode = 'separate' if len(other)>1 else 'single'
        used.update(t.text for t in other)

    witnesses = []
    portrait = classify(trusted,period,witnesses) if legacy_portrait else None
    repeated = {hit.sid} if quote and adjacent and adjacent==busy_line else set()
    note = observation(phrases,sessions,used,portrait,witnesses,events,repeated)
    evidence = dict(available=sum(bool(t.text) for t in events),limited=limited,peak=busy['date'],
                    peakCount=busy['prompts'],busy=busy_line,ask=ask,night=night_line,speech=speech,
                    adjacent=adjacent,relation=relation,turns=[t.cite() for t in turns],
                    oneDay=len({t.date for t in longest_group})==1,ordered=ordered(turns),
                    wonder=wonder_line,request=bool(wonder and wonder.intent=='request'),other=[t.cite() for t in other],
                    mode=mode,observation=note,members=members)
    evidence['route'] = reading_order(events,evidence,quote,timeline,portrait)
    return dict(live=len(events),hours=hours,question=question,latest=night,quote=quote,conversation=longest,
                curiosities=[unusual.text] if unusual else [],timeline=timeline,portrait=portrait,evidence=evidence)
