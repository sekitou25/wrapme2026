"""Constrained discovery. Roots are resolved once per invocation."""
import fnmatch
import os
from pathlib import Path
import sys

from context import LOCAL, NAMES, resolve
from support import BUNDLE, Invalid, data_path, local_path, verify_parents

GEM = [('tmp/*/chats/*.json', 'gemini'), ('tmp/*/chats/*.jsonl', 'gemini'), ('tmp/*/logs.json', 'history')]
AGY = [('brain/*/.system_generated/logs/transcript.jsonl', 'agy'),
       ('brain/*/.system_generated/logs/transcript_full.jsonl', 'agy_full')]
PROJECTS = [('projects/*/*.jsonl', 'local'), ('sessions/*.jsonl', 'local'),
            ('sessions/*/*.jsonl', 'local'), ('sessions/*.json', 'local'), ('sessions/*/*.json', 'local')]
IDE = [('User/workspaceStorage/*/chatSessions/*.json', 'local')]
VSC = [('User/workspaceStorage/*/state.vscdb', 'sql'), ('User/globalStorage/state.vscdb', 'sql')]
PATTERNS = {
    'claude_code': [('projects/*/*.jsonl', 'claude'), ('history.jsonl', 'history')],
    'codex': [('sessions/**/*.jsonl', 'codex'), ('archived_sessions/*.jsonl', 'codex'),
              ('archived_sessions/*.jsonl.zst', 'codex'), ('history.jsonl', 'history')],
    'gemini_cli': GEM, 'antigravity': AGY,
    'orca': [('agy-sessions/*/'+path, mode) for path, mode in AGY],
    'workbuddy': PROJECTS + [('workbuddy.db', 'sql')],
    'qwen_code': [('projects/*/chats/*.jsonl', 'local'), ('projects/*/chats/archive/*.jsonl', 'local')] + GEM,
    'kimi_cli': [('sessions/'+depth+'/'+mode+'.jsonl', mode) for depth in ('*', '*/*') for mode in ('wire', 'context')],
    'qoder': PROJECTS, 'qoderwork': PROJECTS, 'trae': IDE+VSC, 'trae_cn': IDE+VSC,
    'codebuddy': PROJECTS + [('codebuddy-sessions.vscdb', 'sql')] + VSC,
    'lingma': [(d+'/*.'+e, 'local') for d in ('sessions', 'chats') for e in ('json', 'jsonl')] + VSC,
    'openclaw': [('agents/*/sessions/*.jsonl', 'openclaw')],
    'copaw': [('sessions/*.json', 'local'), ('workspaces/*/sessions/*.json', 'local'),
              ('sessions/*.jsonl', 'local')],
}
MEMORY = {
    'claude_code': ['CLAUDE.md', 'projects/*/memory/*.md'],
    'codex': ['AGENTS.md', 'memories/**/*.md', 'memories_v2/*.md'],
    'antigravity': ['knowledge/**/*.md'], 'gemini_cli': ['GEMINI.md'],
    'orca': ['agy-sessions/*/knowledge/**/*.md'],
    'workbuddy': ['WORKBUDDY.md', 'projects/*/memory/*.md'],
    'qwen_code': ['QWEN.md', 'projects/*/memory/*.md'],
    'kimi_cli': ['KIMI.md', 'AGENTS.md'], 'qoder': ['QODER.md'], 'qoderwork': ['QODER.md'],
    'codebuddy': ['CODEBUDDY.md'], 'lingma': ['LINGMA.md'],
    'trae': ['user_rules.md'], 'trae_cn': ['user_rules.md'],
    'openclaw': ['MEMORY.md', 'SOUL.md', 'workspace/MEMORY.md', 'agents/*/memory/*.md'],
    'copaw': ['MEMORY.md', 'SOUL.md', 'workspace/MEMORY.md'],
}
ENV = {'claude_code': ['CLAUDE_CONFIG_DIR'], 'codex': ['CODEX_HOME'], 'gemini_cli': ['GEMINI_HOME'],
       'antigravity': ['ANTIGRAVITY_HOME'], 'workbuddy': ['WORKBUDDY_HOME'],
       'qwen_code': ['QWEN_HOME', 'QWEN_DATA_DIR'], 'kimi_cli': ['KIMI_CODE_HOME', 'KIMI_HOME'],
       'qoder': ['QODER_CONFIG_DIR', 'QODER_HOME'], 'qoderwork': ['QODERWORK_HOME'],
       'orca': ['ORCA_DATA_DIR'], 'trae': ['TRAE_DATA_DIR'], 'trae_cn': ['TRAE_CN_DATA_DIR'],
       'codebuddy': ['CODEBUDDY_HOME'], 'lingma': ['LINGMA_HOME'],
       'openclaw': ['OPENCLAW_STATE_DIR', 'OPENCLAW_HOME'], 'copaw': ['COPAW_HOME']}
DENIED = frozenset(('cookies', 'local storage', 'keychain', 'credentials', 'secrets', '.ssh', 'cache',
                    'node_modules', 'chat-scratch', '.git', 'cache_storage', 'login data', '.env'))
SQL = frozenset(('workbuddy', 'trae', 'trae_cn', 'codebuddy', 'lingma'))


def roots(ctx, platform=None):
    platform = platform or sys.platform
    home = Path.home()
    if platform == 'darwin':
        app = home / 'Library/Application Support'
    elif platform == 'win32':
        app = Path(os.environ.get('APPDATA') or home/'AppData/Roaming')
    else:
        app = Path(os.environ.get('XDG_CONFIG_HOME') or home/'.config')
    gem = Path(os.environ.get('WRAPPED_GEMINI_CLI_ROOT') or os.environ.get('GEMINI_HOME') or home/'.gemini')
    defaults = {'claude_code': [home/'.claude'], 'gemini_cli': [gem],
                'antigravity': [gem/d for d in ('antigravity', 'antigravity-ide', 'antigravity-cli')],
                'orca': [app/'orca'], 'workbuddy': [home/'.workbuddy', app/'WorkBuddy'],
                'qwen_code': [home/'.qwen'], 'kimi_cli': [home/'.kimi', home/'.kimi-code'],
                'trae': [app/'Trae', home/'.trae'], 'trae_cn': [app/'Trae CN', home/'.trae-cn'],
                'codebuddy': [home/'.codebuddy', app/'CodeBuddy'], 'lingma': [home/'.lingma', app/'Lingma']}
    if platform not in ('darwin', 'win32'):
        defaults['orca'].append(Path(os.environ.get('XDG_DATA_HOME') or home/'.local/share') / 'orca')
    elif platform == 'win32' and os.environ.get('LOCALAPPDATA'):
        defaults['orca'].append(Path(os.environ['LOCALAPPDATA'])/'orca')
    for source in LOCAL:
        override = next((os.environ[k] for k in ['WRAPPED_'+source.upper()+'_ROOT']+ENV[source] if os.environ.get(k)), None)
        paths = [override] if override else defaults.get(source, [home/('.'+source)])
        ctx.roots[source] = tuple(dict.fromkeys(local_path(p) for p in paths))
    ctx.sql_root = os.environ.get('WRAPPED_SQLITE_DIR')


def check_root(root):
    data_path(root)
    if root in (Path.home(), Path(root.anchor)) or any(part.casefold() in DENIED for part in root.parts):
        raise Invalid('unsafe_root')
    verify_parents(root)
    if root.is_symlink():
        raise Invalid('unsafe_link')


def walk(root, pattern):
    check_root(root)

    def visit(base, parts, depth):
        if depth > 10:
            raise Invalid('depth_limit')
        name = parts[0]
        if name == '**':
            yield from visit(base, parts[1:], depth)
        if '*' in name:
            try:
                children = []
                with os.scandir(base) as entries:
                    for ent in entries:
                        if len(children) >= 10000:
                            raise Invalid('file_limit')
                        if fnmatch.fnmatchcase(ent.name, name):
                            children.append(base / ent.name)
            except (FileNotFoundError, NotADirectoryError):
                return
        else:
            children = [base/name]
        for path in sorted(children):
            if path == BUNDLE or path.name.casefold() in DENIED or path.is_symlink():
                continue
            if len(parts) == 1:
                if path.is_file():
                    yield path
            elif path.is_dir():
                yield from visit(path, parts if name == '**' else parts[1:], depth+1)

    yield from visit(root, pattern.split('/'), 0)


def candidates(ctx, source):
    for root in ctx.roots[source]:
        if source == 'antigravity' and 'agy-sessions' in root.parts:
            continue
        for pattern, mode in PATTERNS[source]:
            if root.name == 'User' and pattern.startswith('User/'):
                pattern = pattern[5:]
            for path in walk(root, pattern):
                yield path, mode
    if source in SQL and ctx.sql_root:
        for path in walk(local_path(ctx.sql_root)/source, 'messages.db'):
            yield path, 'sql'


def memory_files(ctx, source):
    if not ctx.policy.enabled(source, 'memory') or ctx.policy.skip or ctx.policy.scope == 'work only':
        return
    for root in ctx.roots[source]:
        for pattern in MEMORY[source]+['memory/**/*.md', 'rules/**/*.md']:
            yield from walk(root, pattern)
    if source == 'orca':
        root = local_path(os.environ.get('ORCA_BOTS_DIR') or Path.home()/'.orca/bots')
        for pat in ('*/MEMORY.md', '*/SOUL.md', '*/memory/*.md'):
            yield from walk(root, pat)


def import_files(ctx):
    if not any(ctx.policy.enabled(s, 'import') for s in NAMES):
        return
    root = ctx.imports
    check_root(root)
    if not root.is_dir():
        return
    allowed = {s for s in NAMES if ctx.policy.enabled(s, 'import')}
    children = []
    with os.scandir(root) as entries:
        for entry in entries:
            if len(children) >= 10000:
                raise Invalid('file_limit')
            children.append(root / entry.name)
    for path in sorted(children):
        if path.is_symlink() or path.name.startswith('.'):
            continue
        if path.is_dir():
            try:
                source = resolve(path.name, directory=True)
            except Invalid:
                continue
            if source in allowed:
                for file in walk(path, '*'):
                    if file.suffix.lower() in ('.json', '.jsonl', '.md', '.markdown', '.txt'):
                        yield source, file
        elif len(allowed) == len(NAMES) and path.is_file() and path.suffix.lower() in ('.json', '.jsonl'):
            yield None, path
