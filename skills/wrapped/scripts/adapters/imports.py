"""Strict, non-recursive offline export readers."""
import re

from context import NAMES, resolve
from partners import recipient
from support import Invalid, arr, obj, clean_id
from adapters.records import Raw, content, robot, prompt, single_text

USERS = {'human', 'user', '用户', '我'}
DENY = {'assistant', 'ai', 'model', 'bot', 'tool', 'system', '回答', '助手', '系统', '工具',
        '豆包', '腾讯元宝', '元宝', '智谱清言', '清言', '文心一言', 'deepseek', 'claude',
        'chatgpt', 'kimi', 'doubao', 'yuanbao', 'ernie', 'zhipu'}
ROLE = re.compile(
    r'^(?:#{1,6}[ \t]+)?(?:\[([^\]]+)\]\s*)?(?:\*\*)?([\w -]{1,32}?)(?:\*\*)?'
    r'(?:[ \t]*\[(?!id=)([^\]]+)\])?(?:[ \t]*\[id=([^\]]+)\])?[ \t]*(?:[:：](.*)|$)', re.I)
DATE = re.compile(r'^Date:\s*(\d{4}-\d\d-\d\d)\s*(\(all messages\)|\(全部消息\))?$', re.I)


def transcript(text, expected, period, note):
    """Record boundaries are explicit. Never render or execute markup."""
    sid, date, all_day, provider = '', '', False, expected
    messages, active, fence, header = [], None, None, True
    stamps = []
    for line in text.splitlines():
        if not line.strip():
            continue
        if header:
            if line.startswith('Session:'):
                sid = clean_id(line[8:].strip())
                continue
            if line.startswith('Provider:'):
                provider = check_provider(provider, line[9:].strip())
                continue
            if line.casefold() == 'date-scope: all':
                all_day = True
                continue
            match = DATE.match(line)
            if match:
                if date and date != match[1]:
                    raise Invalid('date_conflict')
                date, all_day = match[1], all_day or bool(match[2])
                continue
            header = False
        if line.lstrip().startswith(('```', '~~~')):
            if active is not None:
                messages[-1][0].literal = False
            marker = line.lstrip()[:3]
            if fence is None:
                fence = marker
            elif fence == marker:
                fence = None
            continue
        if fence or line.lstrip().startswith('>'):
            if active is not None:
                messages[-1][0].literal = False
            continue
        m = ROLE.fullmatch(line[:512]) if len(line) <= 512 else None
        if len(line) > 512:
            prefix = re.match(r'^(.{1,256}[:：])', line)
            if prefix:
                m = ROLE.fullmatch(prefix[1])
        if m:
            role = m[2].strip().casefold()
            if m[1] and m[3]:
                raise Invalid('date_conflict')
            if m[1] or m[3]:
                stamps.append(m[1] or m[3])
            if role in USERS:
                body = (m[5] or '') + line[len(m[0]):]
                active = [body.strip()]
                messages.append((Raw(sid, m[1] or m[3], '', clean_id(m[4])), active))
                continue
            if role in DENY or m[5] is not None or line.startswith(('#', '**', '[')):
                active = None
                continue
        if line.startswith(('#', '**', '[')) or re.match(r'^\S{1,40}[:：]', line):
            active = None
        if active is not None:
            active.append(line)
    if fence and active is not None:
        messages.pop()
        note('unclosed_fence')
    if date and all_day:
        try:
            if any(period.day(period.parse(stamp)).isoformat() != date for stamp in stamps):
                raise Invalid('date_conflict')
        except (ValueError, OverflowError, OSError):
            note('date_conflict')
            all_day = False
    for item, parts in messages:
        item.text = '\n'.join(parts).strip()
        if date and all_day:
            item.stamp = item.stamp or date
    return provider or 'other', 'transcript', [item for item, _ in messages]


def check_provider(expected, declared):
    if declared is None:
        return expected
    if not isinstance(declared, str):
        raise Invalid('provider_conflict')
    value = resolve(declared, directory=True)
    if value not in NAMES or (expected and value != expected):
        raise Invalid('provider_conflict')
    return value


def chain(mapping, current):
    if not isinstance(mapping, dict) or not mapping or len(mapping) > 50000:
        raise Invalid('invalid_tree')
    parents = {}
    for key, node in mapping.items():
        if not isinstance(node, dict) or clean_id(node.get('id', key)) != key:
            raise Invalid('invalid_node')
        p = node.get('parent')
        if p is not None and clean_id(p) not in mapping:
            raise Invalid('invalid_parent')
        parents[key] = None if p is None else clean_id(p)
    if current is None:
        leaves = set(mapping) - set(parents.values())
        if len(leaves) != 1:
            raise Invalid('ambiguous_branch')
        head = leaves.pop()
    else:
        head = clean_id(current)
    seen, selected = set(), []
    while head is not None:
        if head not in parents or head in seen:
            raise Invalid('invalid_chain')
        selected.append((head, mapping[head]))
        seen.add(head)
        head = parents[head]
    if current is None and len(seen) != len(mapping):
        raise Invalid('invalid_chain')
    return reversed(selected)


def tree(d):
    sid = clean_id(d.get('conversation_id') or d.get('chat_session_id') or d.get('id'))
    if not sid:
        raise Invalid('missing_session')
    candidates = []
    kinds = set()
    for nid, node in chain(d.get('mapping'), d.get('current_node')):
        msg = obj(node.get('message'))
        if not msg or robot(msg) or obj(msg.get('metadata')).get('is_visually_hidden_from_conversation'):
            continue
        mid = clean_id(msg.get('id')) or nid
        if 'fragments' in msg:
            kinds.add('deepseek')
            if msg.get('role', 'user') not in ('USER', 'user'):
                continue
            parts = [f['content'] for f in map(obj, arr(msg['fragments']))
                     if f.get('type') == 'REQUEST' and isinstance(f.get('content'), str)]
            candidates.append(prompt(sid, msg.get('inserted_at'), parts, mid))
        elif 'author' in msg:
            kinds.add('chatgpt_web')
            role, when = obj(msg['author']).get('role'), msg.get('create_time')
            if role == 'user':
                if msg.get('role','user') != 'user':
                    raise Invalid('role_conflict')
                candidates.append(prompt(sid, when, arr(obj(msg.get('content')).get('parts')), mid))
            elif role == 'assistant' and obj(msg.get('metadata')).get('model_slug'):
                candidates.append(Raw(sid, when, msg['metadata']['model_slug'], mid, kind='model'))
    if len(kinds) != 1:
        raise Invalid('ambiguous_tree')
    return kinds.pop(), candidates


def claude_web(d):
    sid = clean_id(d.get('uuid'))
    messages = arr(d.get('chat_messages'))
    if not sid or not messages:
        raise Invalid('invalid_export')
    if any(obj(m).get('parent_message_uuid') is not None for m in messages):
        mapping = {}
        for m in map(obj, messages):
            mid = clean_id(m.get('uuid'))
            parent = m.get('parent_message_uuid')
            if not mid or mid in mapping:
                raise Invalid('invalid_node')
            mapping[mid] = {'parent': None if parent == '00000000-0000-0000-0000-000000000000' else parent,
                            'message': m}
        messages = [n['message'] for _, n in chain(mapping, d.get('current_leaf_message_uuid'))]
    result = []
    for m in map(obj, messages):
        if m.get('sender') != 'human' or robot(m) or not clean_id(m.get('uuid')):
            continue
        if m.get('role','user') not in ('user','human'):
            raise Invalid('role_conflict')
        a, b = content(m.get('text')), content(m.get('content'))
        if a and b and a != b:
            raise Invalid('content_conflict')
        result.append(Raw(sid, m.get('created_at'), a or b, clean_id(m.get('uuid')),
                          literal=bool(a) or single_text(m.get('content'))))
    return result


def structured(rows, expected):
    """Do not reinterpret malformed vendor trees as loosely matching text."""
    source, fmt, result = expected, None, []
    for top in rows:
        source = check_provider(source, top.get('provider'))
        if top.get('format', 'wrapped.chat.v1') != 'wrapped.chat.v1':
            raise Invalid('unsupported_version')
        for d in map(obj, arr(top['conversations']) if 'conversations' in top else [top]):
            source = check_provider(source, d.get('provider'))
            if d.get('format', 'wrapped.chat.v1') != 'wrapped.chat.v1':
                raise Invalid('unsupported_version')
            if 'mapping' in d:
                kind, records = tree(d)
                source = check_provider(source, kind)
                form = kind + '_tree'
            elif 'chat_messages' in d:
                records, form = claude_web(d), 'claude_export'
                source = check_provider(source, 'claude_web')
            else:
                form, records = 'wrapped.chat.v1', []
                sid = clean_id(d.get('session_id'))
                # A single automated row in JSONL must not discard adjacent human rows.
                if robot(d) or robot(top):
                    continue
                if not sid:
                    raise Invalid('missing_session')
                for msg in map(obj, arr(d['messages']) if 'messages' in d else [d]):
                    if 'provider' in msg:
                        source = check_provider(source, msg['provider'])
                    if clean_id(msg.get('session_id', sid)) != sid:
                        raise Invalid('session_conflict')
                    role = clean_id(msg.get('role')).casefold()
                    if role in USERS and not robot(msg):
                        if any(clean_id(msg.get(k)).casefold() in DENY for k in ('sender','type','source')):
                            raise Invalid('role_conflict')
                        roots = tuple(x for row in (top,d,msg) for key in ('cwd','project','projectPath')
                                      for x in [row.get(key)] if isinstance(x, str) and x)
                        records.append(prompt(sid, msg.get('timestamp'), msg.get('content'),
                                           clean_id(msg.get('id')), roots, target=recipient(d, msg)))
            if fmt and fmt != form:
                raise Invalid('mixed_formats')
            fmt = form
            result.extend(records)
    return source or 'other', fmt or 'unknown', result
