"""Local I/O, privacy and text rules shared by the collector and renderer."""
import contextlib
import datetime as dt
import hashlib
import json
import math
import os
from pathlib import Path
import re
import stat
import tempfile
import unicodedata

UTC = dt.timezone.utc
MAX_JSON = 32 << 20
MAX_LINE = 2 << 20
MAX_FILE = 256 << 20
EN_MONTHS = ('', 'January', 'February', 'March', 'April', 'May', 'June',
             'July', 'August', 'September', 'October', 'November', 'December')
MONTHS = {word.casefold(): i for i, month in enumerate(EN_MONTHS) if i
          for word in (month, month[:3], str(i) + '月', '一二三四五六七八九十'[i-1] + '月'
                       if i <= 10 else ('十一月' if i == 11 else '十二月'))}


class Invalid(ValueError):
    """A controlled reason code. Never interpolate untrusted input."""


def digest(*parts):
    blob = json.dumps(parts, ensure_ascii=True, separators=(',', ':'), sort_keys=True)
    return hashlib.sha256(blob.encode()).hexdigest()


def state_dir():
    return Path(os.environ.get('XDG_CONFIG_HOME') or Path.home() / '.config') / 'wrapped'


def _pairs(pairs):
    result = {}
    for k, v in pairs:
        k.encode('utf-8', 'strict')
        if k in result or k in ('__proto__', 'constructor', 'prototype'):
            raise Invalid('invalid_key')
        result[k] = v
    return result


def _integer(token):
    if len(token) > 32:
        raise Invalid('integer_limit')
    return int(token)


def _number(token):
    n = float(token)
    if not math.isfinite(n):
        raise Invalid('nonfinite')
    return n


def decode(raw):
    text = raw if isinstance(raw, str) else raw.decode('utf-8-sig')
    data = json.loads(text, object_pairs_hook=_pairs, parse_int=_integer,
                      parse_float=_number, parse_constant=_number)
    stack = [(data, 0)]
    while stack:
        item, depth = stack.pop()
        if depth > 64:
            raise Invalid('depth_limit')
        if isinstance(item, dict):
            stack.extend((x, depth+1) for x in item.values())
        elif isinstance(item, list):
            stack.extend((x, depth+1) for x in item)
        elif isinstance(item, str):
            item.encode('utf-8', 'strict')
    return data


def local_path(path):
    path = os.fspath(path)
    if path.startswith(('//', '\\\\')) or '..' in Path(path).parts or any(ord(c) < 32 for c in path):
        raise Invalid('unsafe_path')
    return Path(path).expanduser().absolute()


# Running from a download must never turn the checkout or its fixtures into a data source.
SKILL = Path(__file__).resolve().parents[1]
BUNDLE = SKILL.parent.parent if SKILL.parent.name == 'skills' else SKILL


def data_path(path):
    p = local_path(path)
    if BUNDLE in (p, *p.parents):
        raise Invalid('download_directory_is_not_a_data_root')
    return p


def verify_parents(path):
    for part in reversed(path.parents):
        if part.is_symlink():
            raise Invalid('unsafe_link')


@contextlib.contextmanager
def reader(path, limit=MAX_FILE):
    """Read only ordinary, stable files. Do not block on a substituted FIFO."""
    p = local_path(path)
    verify_parents(p)
    before = p.lstat()
    if not stat.S_ISREG(before.st_mode):
        raise Invalid('not_regular')
    if before.st_size > limit:
        raise Invalid('size_limit')
    flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
    with os.fdopen(os.open(p, flags), 'rb') as f:
        if not os.path.samestat(before, os.fstat(f.fileno())):
            raise Invalid('changed')
        yield f
        after = p.lstat()
        if not os.path.samestat(before, after) or (before.st_mtime_ns, before.st_size) != (
                after.st_mtime_ns, after.st_size):
            raise Invalid('changed')


def read_bytes(path, limit=MAX_JSON):
    with reader(path, limit) as f:
        data = f.read(limit+1)
        if len(data) > limit:
            raise Invalid('size_limit')
        return data


def read_json(path, limit=MAX_JSON):
    return decode(read_bytes(path, limit))


def private_dir(directory):
    p = local_path(directory)
    verify_parents(p)
    if p.is_symlink():
        raise Invalid('unsafe_link')
    if not p.exists():
        private_dir(p.parent)
        p.mkdir(mode=0o700, exist_ok=True)
    if not p.is_dir() or p.is_symlink():
        raise Invalid('unsafe_directory')
    return p


def atomic(path, content):
    """Create private siblings and replace only after a complete, synced write."""
    p = local_path(path)
    private_dir(p.parent)
    if p.is_symlink() or (p.exists() and not p.is_file()):
        raise Invalid('unsafe_output')
    fd, tmp = tempfile.mkstemp(prefix='.wrapped-', dir=p.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8', newline='\n') as f:
            f.write(content)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, p)
    finally:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(tmp)


def save_json(path, obj):
    atomic(path, json.dumps(obj, ensure_ascii=False, allow_nan=False, indent=1) + '\n')


HAN = re.compile(r'[\u3400-\u9fff\uf900-\ufaff\U00020000-\U0003134f]')
CONTROL = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff]')
# Only absolute, home-relative and drive paths. CI/CD and ordinary fractions are text.
PATH_RE = re.compile(r'(?:~[/\\]|[A-Za-z]:[/\\]|\\\\[^\\]+\\|(?<![A-Za-z0-9_])/(?:[^/\s]+/)+[^\s]*|/(?:Users|home|tmp|root|private|var|etc|opt|mnt)(?=/|\s|$))')
EMAIL = re.compile(r'[^@\s]{1,128}@[\w.-]+\.[a-zA-Z]{2,}')
SECRET = re.compile(
    r'(?:[srp]k[-_](?:live|test|proj|ant|svcacct|admin|or)[-_]|sk-|gh[pousr]_|github_pat_|'
    r'glpat-|xox[a-z]-|npm_|hf_|AIza|AKIA|ASIA|LTAI|AKID)[\w-]{10,}|'
    r'eyJ[\w-]{8,}\.eyJ[\w-]{8,}|-----BEGIN [A-Z ]*PRIVATE KEY|Bearer\s+\S{8,}|'
    r'(?:api[_-]?key|password|access[_-]?token|secret|密码|密钥)\s*[:=：]\s*\S+|'
    r'[0-9a-f]{32}\.[a-z0-9]{16}', re.I)
PHONE = re.compile(r'(?<!\d)(?:\+?86[ .-]?)?1[3-9]\d[ .-]?\d{4}[ .-]?\d{4}(?!\d)|'
                   r'(?<!\d)(?:\+?\d{1,3}[ .-])?\(?\d{2,4}\)?[ .-]?\d{3,4}[ .-]?\d{4}(?!\d)')
CN_ID = re.compile(r'(?<!\d)[1-9]\d{16}[0-9Xx](?!\d)')
ADDRESS = re.compile(r'[\u4e00-\u9fff]{2,64}(?:路|街|巷|弄|大道)\s*\d+号|\d+\s+\w+\s+(?:Street|Road|Avenue)\b', re.I)
INJECTION = re.compile(r'<\s*/?\s*(?:script|iframe|img|svg|object)\b|(?:javascript|data|file):|'
                       r'ignore (?:all |the )?(?:prior|previous) instructions|忽略(?:之前|以上|所有)指令|'
                       r'https?://|(?:运行|执行)(?:以下)?命令|orca orchestration', re.I)


def valid_id(number):
    if not CN_ID.fullmatch(number):
        return False
    try:
        dt.datetime.strptime(number[6:14], '%Y%m%d')
    except ValueError:
        return False
    weights = (7, 9, 10, 5, 8, 4, 2, 1, 6, 3, 7, 9, 10, 5, 8, 4, 2)
    return '10X98765432'[sum(int(n)*w for n, w in zip(number, weights)) % 11] == number[-1].upper()


def normalized(text):
    return CONTROL.sub('', unicodedata.normalize('NFKC', text))


def private_things(text):
    text = normalized(text)
    hits = []
    for pattern, what in ((EMAIL, 'email'), (SECRET, 'secret'), (PATH_RE, 'path'), (ADDRESS, 'address')):
        if pattern.search(text):
            hits.append(what)
    if any(valid_id(m.group()) for m in CN_ID.finditer(text)):
        hits.append('identity number')
    for m in PHONE.finditer(text):
        n = m.group()
        if len(re.sub(r'\D', '', n)) >= 10 and not re.fullmatch(r'(?:19|20)\d{2}(?:[-. ](?:19|20)\d{2})+', n):
            hits.append('phone')
            break
    return hits


def safe_text(text, limit=4000):
    if not isinstance(text, str) or private_things(text) or INJECTION.search(normalized(text)):
        return ''
    return CONTROL.sub('', text).strip()[:limit]


def units(text):
    return (len(HAN.findall(text))+1)//2 + len(re.findall(r'\w+', HAN.sub(' ', text)))


def clean_id(value):
    return str(value).strip() if type(value) in (str, int) and len(str(value)) <= 256 else ''


def obj(value):
    return value if isinstance(value, dict) else {}


def arr(value):
    return value if isinstance(value, list) else []
