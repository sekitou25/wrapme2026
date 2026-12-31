"""Local lexical evidence for requests not covered by the curated paraphrase rules.

Learn anchors from the current speaker, never from files, names of tools or a product
dictionary. Every member must support the *same* key. Do not chain pairwise matches.
"""
from collections import defaultdict
import re

# Order matters: a location question can also contain a generic request marker.
INTENTS = tuple((kind, re.compile(pattern,re.I)) for kind,pattern in (
    ('place',r'去哪|哪里|哪儿|哪[个座处家片块条].{0,4}(?:地方|场地|位置|地点|路)|何处|什么地方|\bwhere\b'),
    ('time',r'几点|多久|多长时间|什么时候|哪天|何时|哪一?年|\bwhen\b'),
    ('cause',r'为什么|为啥|为何|什么原因|咋回事|怎么回事|\bwhy\b'),
    ('method',r'怎么|怎样|咋|如何|什么办法|什么方法|想个办法|\bhow\b'),
    ('choice',r'哪一种|哪款|哪个|选哪|哪样|哪种|还是.+好|有啥区别|\bwhich\b'),
    ('quantity',r'多少|多大|几[个种本张次份台]'),
    ('possible',r'是不是|行不行|能不能|可不可以|能否|可否|会不会|是否|[吗嘛]'),
    ('ask',r'[?？]|[呢么]$|啥|什么|谁来|能不能|得了不|行不行'),
    ('request',r'^(?:帮|请|给|做|写|查|改|试试|把|将|设计|整理|安排|找|麻烦|推荐|教|我想|我希望|我需要|让|想要|重新|换|调|再做|再给|再写|再改|能否|拜托|来一|替我)|帮我|想个|需要|\bplease\b'),
))
FUNCTION = re.compile(
    r'为什么|怎么样|是不是|怎么|怎样|如何|哪里|哪儿|什么|哪样|哪种|能不能|可不可以|会不会|能否|可否|帮忙|'
    r'一点|一下|一些|多点|一点儿|想要|希望|需要|可以|比较|最好|之前|这回|这次|这边|那个|这个|这个月|'
    r'遇到|遇上|碰上|遭遇|出现|关于|开始|知道|了解|学习|如果|要是|假设|假如|周末|到底|麻烦|顺便|请教|看来|实在|具体|办法|问题|方案|有没有|还有|大家|东西|地方|一起|明天|今天|昨天|今年|这样|一样|时候|最近|感觉|'
    r'[\s，,。！？!?、.的了是我你他她它们把给让帮请吗呢也和要想得着在这那都时还很会对能才啊吧就有不去又再与或到被几多像真好点]|'
    r'\b(?:i|how|can|could|you|we|would|what|the|a|to|please|and|of|is|my|for|this|an|do)\b',re.I)
# Ignore function words, single numerals, pronouns and grammatical joins as secondary evidence.
WEAK = set('一二三四五六七八九十百千万半每次个只条场张天第大小更最上下来先后以从里外换种改人某事中为自已较总才叫用些现过没做等当该看说写开新老原按再别')
TOKEN = re.compile(r'[\u3400-\u9fff]+|[a-z]{3,}',re.I)
MAX_OPEN = 16000


def intent(text):
    if len(text)<5:
        return ''
    return next((kind for kind,pattern in INTENTS if pattern.search(text)),'')


def features(text):
    parts = TOKEN.findall(FUNCTION.sub(' ',text.casefold()))
    pairs = set()
    for part in parts:
        if part.isascii():
            pairs.add(part)
        else:
            pairs.update(part[j:j+2] for j in range(len(part)-1)
                         if not set(part[j:j+2])<=WEAK)
    return parts, pairs


# A shared title, a generic "how", and another occurrence of a character from
# that title do not identify a task. Index a referent AND the relation that was
# actually requested. The atoms below describe grammatical roles, not products.
QUESTION = re.compile(r'有什么办法|什么方法|能不能|会不会|能否|怎样|怎么|如何|可不可以|要不要|何处|哪里|哪儿|咋|什么地方')
BREAK = re.compile(r'[，,。！？!?、]')
FILLER = re.compile(r'^(?:一点|一下|一些|尽量|总是|有点|非常|顺便|其他|别的|目前|一起|现在|时候|重新|有没|还有|有没有|别再|一下子|这个|一个|什么|办法|方法|问题|比较|怎么样|事情|完成|起来|下去|出来|下来|过去|之前|以后|原来|上次|最近|具体|这么|那么|可以|调整|处理|解决|还是|真的|最后|怎样|大家|避免|帮忙|预防|如何|设计|需要|应该|才能|下次|今年|以前|或者|继续|尝试|进行|已经|如果|可能|但是|更好|大概|本来|最好|一直|明天|昨天|不要|这次|帮我|想要|感觉|就是|的确|这样|一遍|而且|东西|合适|前面|后面|部分|简单|情况|地方|所有|再来|计划|一般|特别|方面|project|would|which|what|that|about)$',re.I)
# Keep the scope word out of the independent goal. Retain positional information
# until a posting is made. Never pass any of these raw strings to the renderer.
PERSON = re.compile(r'(?:让|把|使|叫|避免|免得|保证|确保|帮|照顾)([^，,。！？!?]{0,10}?(?:人|者|员|友|同伴|伙伴|大伙|大家|学徒|新手|小孩|成员|同学|同行者))([^，,。！？!?]{1,14})')
LOSS = re.compile(r'(?:别|不|免|防|避免|不能|不至于|莫|不会|甭).{0,7}(?:掉|落|丢|散|甩|弃|漏|脱离|抛下|走失)(?:[在到离下了]|[\u3400-\u9fff]{1,2}$|$)')
JOIN = re.compile(r'(?:跟|追|赶|带|捎|拉|接|搭)(?:得|的|不|得了)?上(?:来|去|大伙|大家|队伍|我们|[啊呢吗呀])?$|(?:同行|跟住|跟紧|到齐|一起走|一起到|并肩|同步)$')
FAILURE = re.compile(r'(?:后|就|容易|总是|反复|不断地|老是|老会|还是会|会|老|又|防止|避免|出现|动不动|总爱|老爱|一再|老是会|经常|总会|防|总|一直|不断)(?:还是会|容易|依旧|仍然|又会|还是|照样|仍)?([\u3400-\u9fff]{1,4}?)(?:了|啦|呀|怎么办|咋办|呢|啊)?(?=[，,。！？!?]|$)')
CHANGE_DEGREE = re.compile(r'(?:更|再|比较|太|稍微|更为|变得|变)([\u3400-\u9fff])(?=一点|一些|点|些|了|[，,。！？!?呢啊]|$)|([\u3400-\u9fff])(?=一点|一些|点儿)')
PRESERVE = re.compile(r'防|挡|遮|护|阻|压|降|减|防止|避免|保护|隔|保留|抑制|消除|去掉|抵|别|不被|扛|拦|缓解|去除|留住|维持|守住|保住|太[大小强重]|轻了|小了|弱了|少了')
# Candidate head of a condition or an obstacle. It needs a matching intent
# in a different utterance and an independent concrete anchor in BOTH.
CONDITION = re.compile(r'(?:遇到|遇上|碰到|碰上|赶上|要是|万一|假如|如果|要是遇到|突然|下|起|刮)(?:大|小|强|弱|一阵|一场)?([\u3400-\u9fff])(?=天|时|后|季|了|的话|[，,。！？!?]|$)')
OBSTACLE = re.compile(
    r'(?:让|被)([\u3400-\u9fff])(?=别|老|总|不|太|.{1,2}[，,。！？!?])|'
    r'(?:这股|那股|一股|一阵|一场|防|挡|抗|避|抵|压|拦|隔)([\u3400-\u9fff])(?=[，,。！？!?]|$)|'
    r'的([\u3400-\u9fff])(?=.(?:太.|[大小强弱多少轻重]了|(?:怎么|如何|怎样)(?:减|压|防|降|消)))|'
    r'([\u3400-\u9fff])(?=[大小强弱多少](?:怎么|如何|怎样|[，,。！？!?]))|'
    r'(?:刮|起)(?:大|小)?([\u3400-\u9fff])(?=时|的|了|[，,。！？!?])')
# The same root can be expressed as an obstacle, an instruction to prevent
# it, or an affirmative desired result. Do not merge opposite targets.
FAULT = re.compile(r'(?:进.|断|坏|裂|脱|漏.|散|卡.|掉|破|失.|错)了?$')
DIRECTION = re.compile(r'(?:调|加|提|增|放|拉|升|变|更|减|降|缩|压)(大|小|深|浅|高|低|快|慢|亮|暗|长|短|宽|窄|厚|薄|强|弱|轻|重|多|少)')
OPPOSITE = ('大小','深浅','高低','快慢','亮暗','长短','宽窄','厚薄','强弱','轻重','多少')
MODAL = re.compile(r'^(?:才|也|还|能|让|给|去|不|再|把|将|可以|才能|应该|想|要|请|帮|我|你|该|来|能否|可|得|让它|使)+')
# Common verb/result constructions, independent of the object being discussed.
ACTION = re.compile(r'^(修补|修好|修理|修复|补好|缝补|补救|修|补|调节|调好|调整|调|降低|减少|减轻|提高|增加|提升|加快|加大|减小|缩小|缩短|放大|清理|清除|清洗|去除|去掉|消除|洗掉|擦掉|清洁|洗|除|防止|防|避免|保护|保证|保留|保持|保住|解决|处理|改善|改进|制作|做个|做|选择|选|安装|装|安排|组织|收纳|存放|保存|整理|固定|粘牢|粘住|绑紧|找出|找|学会|练习|练|编写|写|画|设计|遮住|遮|挡住|挡|拆下|拆|移除|删除|关掉|关闭|打开)')
SYNONYMS = (
    ('修补','修好','修理','修复','补好','缝补','补救','补','修'),
    ('减少','减轻','降低','减小'),('增加','提高','提升','加大'),
    ('清除','去除','消除','去掉','擦掉','洗掉','除'),('清洗','洗','清洁'),
    ('保持','保留','保住'),('固定','粘牢','粘住','绑紧'),('练习','练'),
    ('收纳','存放','保存'),('关掉','关闭'),('安装','装'),('选择','选'),
    ('遮住','挡住','遮','挡'),('拆下','拆','移除'),('做个','制作','做'))
ROOT = {v:group[0] for group in SYNONYMS for v in group}
BARE = set('一二三四五六七八九十这那我你他她它们让的把给呢吗再以从时用个下上来做法好有可新说要还才都对其为和或不也很能没得人支去过就事点些只大多看又着怕向往在到是啊吧换更会')
BOOKEND = re.compile(r'^(?:这个|那个|这里|上次|总是|一直|帮忙|我想|最近|今天|麻烦|大家|你们|请问|要是|重新|先把|帮我|上周|现在|一下|想问|不知道|怎么办|以前|一个|一份|一张|一只|调整|优化|设计|问题|怎么|如何|就是|还是|请帮|有点|可以|有什么|什么|比较|再做|做个|请给|才能|能不能|别的|一下子|一块|有些|多少|真的|比较好|一点点|下次|别人|先|帮|改|让|做|新|写|请|要|很|又|刚|想)+')
WEAK_POST = re.compile(r'(?:一点|一些|一下|最好|比较好|比较合适|怎么样|怎么办|更好|合适|可以|方法|办法|东西|看看|呢|吗|嘛|好|吧|啊|呀|了|着|来|去|的|一下子|一遍|一次|起来|下去|点儿|才行)+$')


def useful(word):
    return word and not FILLER.fullmatch(word) and not set(word)<=BARE


def clean(word):
    return WEAK_POST.sub('',BOOKEND.sub('',word))


def outcome(text):
    """Detect a person being brought along, or a request to avoid losing one.

    A recurring name with no affected participant and no directional predicate
    cannot vote. A lone '上' or '人' cannot vote either.
    """
    for m in PERSON.finditer(text):
        tail=m[2].rstrip('呢嘛吗呀啊')
        if (JOIN.search(tail) and not re.search(r'不要|别再|放弃|不让',text)) or LOSS.search(m[0]):
            yield ('participant','include'),m.start(),m.end()


def goals(text, kind=None):
    """Extract bounded relation / content / span tuples. No cross-message inference."""
    kind=intent(text) if kind is None else kind
    if not kind:
        return
    # "why", "when", location and value questions are not interchangeable.
    if kind in ('cause','time','quantity','choice'):
        for m in QUESTION.finditer(text):
            tail=clean(MODAL.sub('',BREAK.split(text[m.end():],1)[0]))
            if 2<=len(tail)<=10 and useful(tail):
                yield (kind,tail),m.end(),m.end()+len(tail)
        return
    if kind=='place':
        for m in CONDITION.finditer(text):
            if useful(m[1]):
                yield ('place-condition',m[1]),m.start(1),m.end(1)
    else:
        yield from outcome(text)
        for m in FAILURE.finditer(text):
            root=m[1]
            if len(root)==2 and root[-1]=='掉':
                root=root[0]
            if len(root)==2 and root[0] in '开变发':
                root=root[-1]
            if useful(root):
                yield ('state',root),m.start(),m.end(1)
        for m in CHANGE_DEGREE.finditer(text):
            if useful(m[1] or m[2]):
                yield ('degree',m[1] or m[2]),m.start(),m.end()
        if PRESERVE.search(text):
            for expr in (OBSTACLE,CONDITION):
                for m in expr.finditer(text):
                    w=next(w for w in m.groups() if w)
                    if useful(w):
                        yield ('constraint',w),m.start(),m.end()
    # Compare actual requests after the question marker or polite introduction,
    # not two nouns in the same preamble. A verb alone is insufficient.
    marker=QUESTION.search(text)
    start=marker.end() if marker else 0
    body=BREAK.split(text[start:],1)[0]
    # A trailing comparative modifies the request, not the direct object.
    body=re.sub(r'(?<=.)(?:比较|更加|更为|显得|最为|足够|更)(?:[\u3400-\u9fff]{1,4})$', '',body)
    tail=clean(MODAL.sub('',body))
    if len(tail)>=2 and useful(tail):
        left=text.find(tail,start)
        if left>=0 and len(tail)<=10 and (marker or kind=='request') and not ACTION.fullmatch(tail):
            yield (kind if kind=='place' else 'request',tail),left,left+len(tail)
    act=ACTION.match(tail)
    if act and kind!='place':
        op=ROOT.get(act[1],act[1])
        rest=clean(tail[act.end():])
        if len(rest)>=2 and useful(rest):
            if len(rest)<=10:
                yield ('action:'+op,rest),start,len(text)
        # Same predicate with the affected object *before* the question.
        before=BREAK.split(text[:marker.start()]) if marker else []
        if before and not rest:
            head=clean(before[-1])
            if len(head)>=2:
                yield ('object-action',op),start,start+len(act[1])
        if len(act[1])>=2 and len(before)>1 and not before[-1]:
            # The complete preceding situation must coincide in this case.
            state=clean(before[-2])
            if 3<=len(state)<=10 and useful(state) and FAULT.search(state):
                yield ('situation:'+op,state),start,len(text)
    if kind=='request':
        # Two independently explicit content phrases around a clause boundary.
        parts=BREAK.split(text)
        if len(parts)>1:
            pos=len(parts[0])+1
            for word in parts[1:]:
                piece=clean(word)
                if len(piece)>=2 and useful(piece):
                    for pair in sorted(features(piece)[1]):
                        if useful(pair) and not ACTION.fullmatch(pair):
                            yield ('request-detail',pair),pos,pos+len(word)
                pos+=len(word)+1


def support(parts,anchor,kind):
    """Compatibility diagnostic for older inspectors. Never infer a task from a single glyph."""
    return {x for p in parts if anchor not in p for x in features(p)[1] if useful(x)}


def anchors(text):
    """Retain positions to reject title-internal co-occurrences."""
    spaced=FUNCTION.sub(lambda m:' '*len(m[0]),text.casefold())
    for match in TOKEN.finditer(spaced):
        part=match[0]
        if part.isascii():
            if useful(part):
                yield part,match.start(),match.end()
        else:
            for j in range(len(part)-1):
                key=part[j:j+2]
                if useful(key) and not set(key)<=WEAK and not ACTION.fullmatch(key):
                    yield key,match.start()+j,match.start()+j+2


SCOPE = re.compile(r'的|那种|这种|那批|这批|下周|上周|今年|下次|这次|那次')
POSSESSIVE = re.compile(r'的(?:(?!太|更|稍|再|怎么|如何)[\u3400-\u9fff]){2}')


# Chinese result complements distinguish an obstacle ("看不清") from
# a desired outcome ("怎样才能看清"). Keep both arguments and the sense
# together. A shared venue or a nearby project name is not an argument.
PERCEPTION = re.compile(r'([听看])([得不]?)(清楚?|见|到)')
MEANS = re.compile(r'怎么|怎样|如何|咋|办法|方法|能不能|能否|可不可以')
# A failure followed by a question about something else is not a request
# to fix the failure. Consume the entire question, including its ending.
REMEDY = re.compile(r'([\u3400-\u9fff]{2,10}?)(?:的问题|的情况)?[，,]?(?:该|又|还|能|可以|应该)*'
                    r'(?:(?:怎么|如何|怎样|咋)(?:办|解决|改善|处理|调整|修复|改进)|'
                    r'(?:有什么|有没有)(?:别的|其他|好)?办法)(?:呢|啊|呀|吗|么)?[？?。]?')
OBSERVER_END = re.compile(r'(?:还是|仍然|依然|总是|一直|完全|根本|可以|也|都|仍|能|才|总|还|就)+$')


def perception(text, kind):
    """Return None outside the construction, an empty set for unclear polarity."""
    m=PERCEPTION.search(text)
    if not m or kind not in ('method','possible','ask','request'):
        return None
    before,after=text[:m.start()],text[m.end():]
    observer=re.split(r'[，,。！？!?、时让使给在]|怎样|如何|怎么|能不能|能否',before)[-1]
    observer=OBSERVER_END.sub('',observer)
    if not 2<=len(observer)<=8 or not useful(observer):
        return None
    # Asking to block perception is not a request to improve it. Nor is a
    # statement of success followed by an unrelated question.
    if (re.search(r'不让|不要|避免|防止|不想|别让|已经|终于|故意|不再',before)
            or PERCEPTION.search(after)):
        return set()
    if m[2]=='不':
        fix=REMEDY.fullmatch(after)
        if MEANS.search(before) or not fix:
            return set()
        target=fix[1]
    else:
        if not MEANS.search(BREAK.split(before)[-1]) or '不' in before[before.rfind(observer):]:
            return set()
        target=after.rstrip('吗呢啊呀？?。')
    if m[1]=='听':
        target=re.sub(r'(?<=..)(?:的声音|的声响|声音|声)$','',target)
    if not 2<=len(target)<=10 or not useful(target):
        return set()
    return {('perception:'+m[1],target,observer)}


def signatures(text, kind=None):
    """Independent scoped evidence for a single question, with bounded fan-out."""
    if kind is None:
        kind=intent(text)
    observed=perception(text,kind)
    if observed is not None:
        return observed
    positions=list(anchors(text))
    result=set()
    marker=QUESTION.search(text)
    for role,start,end in goals(text,kind):
        family,term=role
        # Do not treat the owner of a different object as the object itself.
        boundary=0
        if family in ('state','request') or family.startswith('action:'):
            boundary=start-len(SCOPE.split(text[:start])[-1])
        if family=='request' and marker:
            # For unlisted predicates the only reliable argument before the
            # interrogative is its immediate noun, not every word in a title.
            arg=text[:marker.start()].rstrip('，,了该要又还呢呀啊')
            if len(arg)>=2:
                boundary=max(boundary,len(arg)-2)
        if family=='state':
            # A simple contiguous subject, as in "屋顶总漏水", ends right
            # before the recurrence marker. Other clauses can still state an
            # explicit object, e.g. the object of a following repair request.
            local=BREAK.split(text[boundary:start])[-1]
            if (len(local)>2 and not QUESTION.search(local)
                    and not re.search(r'一|了|过|着|起来|下来|上去|之后|完成',local)
                    and not text[start:end].startswith('后')):
                boundary=max(boundary,start-2)
        if family=='request-detail':
            # One independent clause of context, not an n-gram cross product.
            before=clean(BREAK.split(text[:start],1)[0])
            head=before[-2:]
            if len(head)==2 and useful(head) and head!=term and not ACTION.fullmatch(head):
                result.add((family,term,head))
            continue
        # A literal object after a verb is independent of its normalized
        # action even when there is no other context before the request.
        if family.startswith('action:') and len(term)<=6 and not ACTION.fullmatch(term):
            result.add(('object-action',family.partition(':')[2],term))
        # The referent and the relation must be disjoint in the actual string.
        # Two pieces of the same name do not establish an independent outcome.
        for head,a,b in positions:
            if b>start and a<end:
                continue
            if family.startswith('situation:'):
                if head in term:
                    result.add((family,term,head))
                continue
            if head in term or term in head:
                continue
            if a<boundary or family=='request' and a>=start:
                continue
            if family=='degree' and POSSESSIVE.search(text,b,start):
                continue
            if family=='object-action':
                before=text[:start].rstrip('怎么如何怎样才能呀')
                if not before.endswith(head) or FAULT.fullmatch(head):
                    continue
            result.add((family,term,head))
    return result


def directions(text):
    return frozenset(DIRECTION.findall(text))


def opposed(left,right):
    return any(hi in left and lo in right or lo in left and hi in right for hi,lo in OPPOSITE)


def common_signatures(texts):
    values=iter(texts)
    first=next(values,None)
    if first is None:
        return set()
    keys=signatures(first)
    for text in values:
        keys.intersection_update(signatures(text))
        if not keys:
            break
    return keys


def shared_goals(texts):
    """Inspection helper for local tests only. Do not persist raw keys with a report."""
    return sorted(common_signatures(texts))[:10]


def aligned(a,b):
    """Check the raw endpoints directly. Never infer a link via a group member."""
    if not intent(a) or not intent(b):
        return False
    if opposed(directions(a),directions(b)):
        return False
    # Exact scene postings also require an explicit state, an operation
    # and direct evidence of both in each endpoint. A title alone cannot link.
    for kind,term,_ in common_signatures([a,b]):
        if not kind.startswith('situation:'):
            return True
        if FAULT.search(term):
            return True
    return False


def clusters(lines):
    """Inverted postings, no all-pairs walk, no transitive union."""
    bins=defaultdict(list)
    seen=set()
    polarity={}
    for i,text in lines:
        polarity[i]=directions(text)
        kind=intent(text)
        if len(text)>=8 and kind:
            bins[('literal',text)].append(i)
        for key in sorted(signatures(text,kind)):
            bins[key].append(i)
    for ids in bins.values():
        if len(ids)<2:
            continue
        signature=tuple(ids)
        if signature in seen:
            continue
        seen.add(signature)
        marks=set()
        for i in ids:
            marks.update(polarity[i])
        if opposed(marks,marks):
            # Do not let an ambiguous third request bridge opposite targets.
            split=defaultdict(list)
            for i in ids:
                if polarity[i] and not opposed(polarity[i],polarity[i]):
                    split[polarity[i]].append(i)
            for subset in split.values():
                if len(subset)>=2 and tuple(subset) not in seen:
                    seen.add(tuple(subset))
                    yield subset
        else:
            yield ids
