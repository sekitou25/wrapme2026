"""Optional *recipient* metadata. Never use actors, directories, routing or model events."""
from collections import Counter, defaultdict
import re

from context import NAMES
from insights import BLOCK, private_line
from support import clean_id, digest, normalized, obj, safe_text

# () means absent. Conflicting assertions, even across exact mirrors, must stay anonymous.
CONFLICT = ('', '')
GENERIC = {'', 'agent', 'bot', 'assistant', 'other', 'anonymous', 'unknown', 'default', 'user',
           'ai', 'null', 'none', '未命名', '匿名', '未知', '其他', '助手', '默认', '未命名助手',
           '未命名智能体', '匿名用户', '匿名助手', '未知来源', '未知助手', '默认助手', '豆包', '腾讯元宝', '文心一言',
           *(value.casefold() for value in NAMES.values())}
INTERNAL = re.compile(r'[/\\<>{}@:=#]|[0-9a-f]{16}|[0-9a-f]{8}-[0-9a-f]{4}-|'
                      r'(?:^|\s)(?:orca[_-])?(?:session|thread|agent|bot|user|task|msg|ctx)[_-]\w+|'
                      r'^(?:gpt[- ]?\d|o[134](?:\b|-)|claude(?:\b|-)|gemini(?:\b|-)|'
                      r'qwen[- ]?\d|deepseek(?:\b|-)|model[-_ ])|^[a-z0-9_-]{30,}$', re.I)


def display(name):
    if not isinstance(name, str) or not 1 <= len(name) <= 80 or safe_text(name) != name:
        return False
    key = normalized(name).casefold()
    return (key not in GENERIC and not INTERNAL.search(key) and not private_line(key)
            and not BLOCK.search(key) and name.isprintable()
            and any(c.isalpha() or ord(c) >= 0x1f000 for c in key))


def recipient(*records):
    """Only explicit ID + display name pairs on the accepted envelope, never free text."""
    found = set()
    for row in records:
        pairs = []
        if 'chat_agent' in row:
            spec = obj(row['chat_agent'])
            pairs.append((spec.get('id'), spec.get('name')))
        for key, label in (('bot_id', 'bot_name'), ('botId', 'botName')):
            if key in row or label in row:
                pairs.append((row.get(key), row.get(label)))
        for identity, name in pairs:
            identity = clean_id(identity)
            if not identity or not display(name):
                return CONFLICT
            internal = normalized(identity).casefold()
            label = normalized(name).casefold()
            if internal == label or len(internal) >= 8 and internal in label:
                return CONFLICT
            found.add((digest('recipient', identity), name))
    return next(iter(found)) if len(found) == 1 else CONFLICT if found else ()


def ranking(collector):
    """One vote per reconciled human input. Session counts are distinct within each row."""
    groups = {}
    for event in collector.selected:
        if event.kind != 'prompt' or event.source == 'other' or not event.recipient or event.recipient == CONFLICT:
            continue
        origin, identity, name = event.recipient
        if origin != event.source:  # A mirror can change ownership, not recipient namespace.
            continue
        key = (NAMES[event.source], identity)
        row = groups.setdefault(key, dict(name=name, tool=key[0], count=0, sessions=set()))
        row['name'] = name  # The latest confirmed name follows a rename.
        row['count'] += 1
        if event.session:
            row['sessions'].add(event.session)
    labels = [(row['tool'], normalized(row['name']).casefold()) for row in groups.values()]
    same, serial = Counter(labels), defaultdict(int)
    for label, row in zip(labels, groups.values()):
        serial[label] += 1
        row['ordinal'] = serial[label] if same[label] > 1 else 0
        row['sessions'] = len(row['sessions'])
    return sorted(groups.values(), key=lambda row: (-row['count'], row['tool'], row['name'], row['ordinal']))
