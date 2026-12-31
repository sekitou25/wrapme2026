"""Decoders emit candidate events, never counters or actions."""
import re
from dataclasses import dataclass
from personality import TEMPLATE_LINES
from partners import recipient
from support import Invalid, arr, obj, clean_id

BUILTIN_CMDS = {
    'clear', 'compact', 'model', 'config', 'help', 'login', 'logout', 'resume', 'mcp', 'init', 'cost',
    'status', 'exit', 'permissions', 'context', 'agents', 'plugin', 'plugins', 'hooks', 'memory', 'doctor',
    'add-dir', 'bug', 'feedback', 'vim', 'terminal-setup', 'ide', 'export', 'rewind', 'fast', 'effort',
    'output-style', 'statusline', 'usage', 'upgrade', 'release-notes', 'theme', 'privacy-settings', 'todos',
    'loop', 'schedule', 'review', 'security-review', 'skills', 'tasks', 'btw', 'insights',
    'goal', 'browser', 'plan', 'grill-me', 'teamwork', 'learn', 'boost', 'swarm',
    'quit', 'new', 'reset', 'continue', 'branch', 'fork', 'rename', 'color', 'copy', 'diff', 'files', 'settings', 'stats',
    'install', 'install-github-app', 'install-slack-app', 'keybindings', 'remote-control', 'rc', 'remote-env', 'sandbox',
    'chrome', 'desktop', 'mobile', 'voice', 'allowed-tools', 'reload-plugins', 'extra-usage', 'bashes', 'pr-comments',
    'rate-limit-options', 'permission-mode', 'update', 'auto-mode-setup',
}
SKILL_PATH_RE = re.compile(r'/skills/([\w-]+)/SKILL\.md$')
USER_REQ_RE = re.compile(r'<USER_REQUEST>\s*(.*?)\s*</USER_REQUEST>', re.S)
LONG = 100  # words. Longer messages are mostly pasted text, so --count reports them separately.
PASTE_RE = re.compile(r'<pasted_content\b.*?</pasted_content[^>]*>', re.S)
CUT = 4000  # characters kept of each message in the --messages file
PASTED = ' [pasted text] '
PASTE_MARK_RE = re.compile(r'\[(?:Pasted text|\.\.\.Truncated text) #\d+[^\]]*\]')  # how history.jsonl shows pasted text
# notes the app adds to a message you typed
APP_NOTE_RE = re.compile(r'<(system-reminder|artifact-view-context|widget_context_hint)\b[^>]*>.*?</\1\b[^>]*>', re.S)
SLASH_RE = re.compile(r'^/([\w:.-]+)(?:\s|$)')
CODEX_IMAGE_RE = re.compile(r'</?image\b[^>]*>')  # Codex wraps each screenshot in these
AUTOMATED = ('Automation: ', 'Background (from the session that started this one)', 'Task (from the session that started this one)')  # scheduled runs and briefs written by an AI
CODEX_PREAMBLE = ('# Files mentioned by the user', '# Files pasted by the user', '# In app browser')



COMMAND = re.compile(r'^<command-name>/?([\w:.-]+)</command-name>')
ORCHESTRATION = re.compile(r'^(?:You are working inside Orca, a multi-agent IDE\. You are a dispatched worker\.|'
                           r'\[Agent mail[.\]]|[─-]*\s*From:\s*ORCA_SESSION_ID:|Heartbeat:|'
                           r'\[cron:|<environment_context>|# AGENTS\.md|Caveat:|\[Request interrupted)', re.I)


@dataclass
class Raw:
    sid: str
    stamp: object
    text: str
    mid: str = ''
    cwd: str = ''
    kind: str = 'prompt'
    parent: str = ''
    copied_at: object = None
    literal: bool = True
    recipient: tuple = ()


def content(value, image=False):
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, dict):
        value = value.get('parts', [value])
    parts = arr(value)
    if any(obj(x).get('type') in ('tool_result', 'tool_use', 'function_call') for x in parts):
        return ''
    words = []
    for x in parts:
        if isinstance(x, str):
            words.append(x)
        elif isinstance(x, dict) and x.get('type', 'text') in ('text', 'input_text') and isinstance(x.get('text'), str):
            words.append(x['text'])
    return ' '.join(words).strip() or ('[image]' if image and any(obj(x).get('type') == 'image' for x in parts) else '')


def single_text(value):
    """A concatenation of blocks is never a quote."""
    if isinstance(value, dict):
        value = value.get('parts', [value])
    return isinstance(value, str) or (isinstance(value, list) and len(value) == 1)


def prompt(sid, stamp, value, *args, target=()):
    return Raw(sid, stamp, content(value), *args, literal=single_text(value), recipient=target)


def robot(d):
    return (any(d.get(k) for k in ('isSidechain', 'isMeta', 'isCompactSummary', 'isVisibleInTranscriptOnly',
                                  'automated', 'is_bot', 'isBot', 'forwarded', 'forwarded_from',
                                  'isForwarded', 'is_automation', 'is_heartbeat', 'is_system', 'is_tool'))
            or obj(d.get('origin')).get('kind') not in (None, 'human')
            or d.get('source') in ('cron', 'heartbeat', 'bot', 'automation', 'agent', 'system', 'forwarded', 'tool')
            or d.get('sender') in ('assistant', 'system', 'tool', 'bot', 'agent'))


def cleaned(text):
    text = APP_NOTE_RE.sub(' ', text).strip()
    text = PASTE_MARK_RE.sub(PASTED, PASTE_RE.sub(PASTED, text)).strip()
    if (not text or text.startswith(AUTOMATED) or ORCHESTRATION.match(text)
            or re.match(r'^(?:\[?(?:system|tool|assistant|bot|agent mail|forwarded(?: message)?|自动派发|系统消息|转发(?:消息)?)\]?\s*[:：]|<tool_result\b|<system\b|<developer\b|<environment_context\b|[- ]+Forwarded message)',text,re.I)):
        return ''
    if text in TEMPLATE_LINES or ('wrapme2026' in text.casefold() and 'skills/wrapped/SKILL.md' in text):
        return ''
    m = SLASH_RE.match(text)
    if m and m[1].split(':')[-1] in BUILTIN_CMDS:
        return ''
    return text


def claude(d, fallback='', strict=False):
    typ, msg = d.get('type'), obj(d.get('message'))
    sid = clean_id(d.get('sessionId')) or ('' if strict else fallback)
    stamp, cwd = d.get('timestamp'), d.get('cwd', '')
    if not sid or not msg or msg.get('role', typ) != typ or d.get('isSidechain'):
        return
    if typ == 'user' and not robot(d) and not robot(msg):
        original = content(msg.get('content'), True)
        text = APP_NOTE_RE.sub(' ', original).strip()
        cmd = COMMAND.match(text)
        if cmd:
            args = re.search(r'<command-args>(.*?)</command-args>', text, re.S)
            text = '/' + cmd[1] + (' '+args[1] if args else '')
        elif text.startswith('<') and not text.startswith('<pasted_content'):
            return
        yield Raw(sid, stamp, text, clean_id(d.get('uuid')), cwd,
                  literal=single_text(msg.get('content')) and text == original)
    elif typ == 'assistant':
        if msg.get('model'):
            yield Raw(sid, stamp, msg['model'], clean_id(msg.get('id')), cwd, 'model')
        for block in map(obj, arr(msg.get('content'))):
            if block.get('type') == 'tool_use' and block.get('name') == 'Skill':
                yield Raw(sid, stamp, obj(block.get('input')).get('skill'), clean_id(block.get('id')), cwd, 'skill')


def codex(rows):
    sid, parent, cwd, copied = '', '', '', None
    for d in rows:
        typ, stamp, p = d.get('type'), d.get('timestamp'), obj(d.get('payload'))
        if typ == 'session_meta':
            if p.get('parent_thread_id') or isinstance(p.get('source'), dict) or p.get('source') == 'exec':
                return
            sid, cwd = clean_id(p.get('id')), p.get('cwd', '')
            parent = clean_id(p.get('forked_from_id'))
            copied = stamp if parent else None
        elif sid and typ == 'turn_context':
            cwd = p.get('cwd') or cwd
            if p.get('model'):
                yield Raw(sid, stamp, p['model'], '', cwd, 'model')
        elif sid and typ == 'response_item' and p.get('role') == 'user' and not robot(p) and not robot(d):
            text = CODEX_IMAGE_RE.sub(' ', content(p.get('content'))).strip()
            if text.startswith('<skill>'):
                name = re.search(r'<name>([^<]+)</name>', text)
                if name:
                    yield Raw(sid, stamp, name[1], '', cwd, 'skill', parent, copied)
                continue
            if text.startswith(CODEX_PREAMBLE):
                request = re.search(r'^## My request(?: for Codex)?:\s*(.*)', text, re.S | re.M)
                text = request[1].strip() if request else '[files]'
            if text and not text.startswith('<'):
                yield Raw(sid, stamp, text, clean_id(p.get('id')), cwd, 'prompt', parent, copied,
                          single_text(p.get('content')) and text == content(p.get('content')))


def agy(rows, sid, source=None):
    # Planner arguments are only path hints. Never execute or follow a command.
    events, hints = [], []
    for d in rows:
        stamp = d.get('created_at')
        if d.get('type') == 'USER_INPUT' and d.get('source') == 'USER_EXPLICIT' and not robot(d):
            raw = d.get('content')
            if not isinstance(raw, str) or ORCHESTRATION.match(raw.strip()):
                continue
            requests = USER_REQ_RE.findall(raw)
            if len(requests) > 1:
                continue
            text = (requests[0] if requests else raw).strip()
            if text and not text.startswith('<'):
                # step_index is a local position, never an identity.
                events.append(Raw(sid, stamp, text, clean_id(d.get('message_id')),
                                  recipient=recipient(d) if source == 'orca' else ()))
        elif d.get('type') == 'PLANNER_RESPONSE':
            if d.get('model'):
                events.append(Raw(sid, stamp, d['model'], kind='model'))
            for tool in map(obj, arr(d.get('tool_calls'))):
                args = obj(tool.get('args'))
                for field in ('Cwd', 'Directory', 'Path'):
                    path = args.get(field)
                    if not isinstance(path, str):
                        continue
                    path = path.replace('\\', '/')
                    if any(x in path for x in ('/.gemini/', '/skills/', '/agy-sessions/', '/chat-scratch/')):
                        continue
                    hints.append(path if field != 'Path' else path.rpartition('/')[0])
                if tool.get('name') == 'read_file':
                    m = SKILL_PATH_RE.search(str(args.get('Path', '')).replace('\\', '/'))
                    if m:
                        events.append(Raw(sid, stamp, m[1], kind='skill_read'))
    for event in events:
        event.cwd = tuple(hints) if hints else ''
        yield event


def gemini(rows, fallback, cwd):
    sid, messages = '', {}
    for part in rows:
        data = obj(part.get('$set')) or part
        next_sid = clean_id(part.get('sessionId') or data.get('sessionId'))
        if next_sid and sid and next_sid != sid:
            raise Invalid('session_conflict')
        sid = sid or next_sid
        for m in map(obj, arr(data.get('messages')) if 'messages' in data else [data]):
            mid = clean_id(m.get('id')) or ('row', len(messages))
            messages.setdefault(mid, {}).update(m)
    for m in messages.values():
        role = m.get('type') or m.get('role')
        stamp = m.get('timestamp') or m.get('createdAt')
        address = (sid or fallback, stamp)
        if role == 'user' and m.get('role', 'user') == 'user' and not robot(m):
            text = content(m.get('content') or m.get('text'))
            if text and not text.startswith('<'):
                yield Raw(*address, text, clean_id(m.get('id')), cwd,
                          literal=single_text(m.get('content') or m.get('text')))
        elif role in ('assistant', 'gemini', 'model') and m.get('model'):
            yield Raw(*address, m['model'], '', cwd, 'model')


def history(rows, source, folder=''):
    for d in rows:
        if source == 'codex':
            sid, stamp, text = d.get('session_id'), d.get('ts'), d.get('text')
        elif source == 'claude_code':
            sid, stamp, text = d.get('sessionId'), d.get('timestamp'), d.get('display')
        elif d.get('type') == 'user':
            sid, stamp, text = d.get('sessionId'), d.get('timestamp'), d.get('message')
        else:
            continue
        if isinstance(text, str) and not robot(d) and not text.startswith('!') and text.lower() not in ('exit', 'quit'):
            yield Raw(clean_id(sid), stamp, text, '', d.get('project') or folder)


def owned(d, actor):
    if robot(d):
        return False
    if d.get('sender_id') is not None:
        return bool(actor and clean_id(d['sender_id']) == actor)
    return obj(d.get('origin')).get('kind') == 'human' and d.get('channel') == 'local'


def local_messages(rows, source, mode, fallback, actor, note):
    """Only the whitelisted paths for each family reach this decoder."""
    claw, header = '', {}
    for d in rows:
        if mode == 'openclaw':
            if d.get('type') == 'session':
                claw = clean_id(d.get('id'))
                header = d
            elif claw and d.get('type') == 'message' and not robot(d):
                msg = obj(d.get('message'))
                if msg.get('role') == 'user':
                    if owned(msg, actor) and d.get('session_id', claw) == claw:
                        yield prompt(claw, d.get('timestamp'), msg.get('content'), clean_id(d.get('id')),
                                     target=recipient(header, d, msg))
                    else:
                        note('ambiguous_actor')
            continue
        if robot(d):
            continue
        if mode in ('wire', 'context'):
            if clean_id(d.get('session_id')) not in ('', fallback):
                note('session_conflict')
                continue
            if mode == 'wire':
                msg = obj(d.get('message')) or d
                if msg.get('type') == 'TurnBegin' and not robot(msg) and msg.get('role','user') == 'user':
                    yield prompt(fallback, d.get('timestamp'), obj(msg.get('payload')).get('user_input'),
                              clean_id(d.get('id')))
            elif d.get('role') == 'user':
                yield prompt(fallback, d.get('timestamp') or d.get('created_at'), d.get('content'),
                          clean_id(d.get('id')))
            continue
        if source in ('workbuddy', 'qwen_code', 'qoder', 'qoderwork', 'codebuddy') and 'message' in d:
            yield from claude(d, strict=True)
            continue
        if source == 'qwen_code':
            sid = clean_id(d.get('sessionId'))
            if sid and d.get('type') == 'user' and d.get('role', 'user') == 'user':
                yield prompt(sid, d.get('timestamp'), d.get('content'), clean_id(d.get('id')), d.get('cwd'))
            continue
        if source in ('qoder', 'qoderwork', 'lingma') and d.get('sender') == 'human':
            sid = clean_id(d.get('conversation_id'))
            if sid and d.get('role', 'user') == 'user':
                yield prompt(sid, d.get('created_at'), d.get('text'), clean_id(d.get('id')), d.get('cwd'))
            continue
        if 'messages' in d or (source == 'copaw' and 'memory' in d):
            sid = clean_id(d.get('session_id') if source == 'copaw' else d.get('sessionId'))
            messages = arr(d.get('messages')) or arr(obj(d.get('memory')).get('content'))
            field = 'timestamp'
        elif source not in ('trae', 'trae_cn') or mode == 'sql':
            sid, messages, field = clean_id(d.get('session_id')), [d], 'created_at'
        else:
            continue
        if not sid:
            continue
        for msg in map(obj, messages):
            cwd = msg.get('cwd') or d.get('cwd') or d.get('projectPath')
            if robot(msg) or msg.get('role') != msg.get('type', msg.get('role')):
                continue
            if msg.get('role') == 'user':
                if source == 'copaw' and not owned(msg, actor):
                    note('ambiguous_actor')
                    continue
                yield prompt(sid, msg.get(field), msg.get('content'), clean_id(msg.get('id')), cwd,
                             target=recipient(d, msg) if source == 'copaw' else ())
            elif msg.get('role') == 'assistant' and msg.get('model'):
                yield Raw(sid, msg.get(field), msg['model'], '', cwd, 'model')
