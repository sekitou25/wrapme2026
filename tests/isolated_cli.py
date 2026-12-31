"""Exercise real CLI with no stdin, network or access to personal source paths."""
import os
from pathlib import Path
import runpy
import sys

root = Path(__file__).resolve().parents[1]
work = Path(os.environ['HOME']).parent.resolve()
assert root not in (work, *work.parents) and work.name.startswith('.wrapped-test-')
scripts = root/'skills/wrapped/scripts'


def guard(event, args):
    if event.startswith('socket.') or event in ('os.system', 'subprocess.Popen'):
        raise AssertionError('unexpected network or process')
    if event not in ('open', 'os.listdir', 'os.scandir') or not isinstance(args[0], (str,bytes)):
        return
    path = Path(os.fsdecode(args[0])).absolute()
    if work in (path, *path.parents):
        return
    if event == 'open' and (args[2] & (os.O_WRONLY | os.O_RDWR | os.O_CREAT)):
        raise AssertionError('out of scope write')
    if root in path.parents or str(path).startswith(('/usr/', '/Library/Developer/', '/Applications/Xcode', '/System/', '/var/db/timezone/')):
        return
    raise AssertionError('out of scope read')


sys.addaudithook(guard)
sys.path.insert(0, str(scripts))
sys.argv = [str(scripts/(sys.argv[1]+'.py'))]+sys.argv[2:]
runpy.run_path(sys.argv[0], run_name='__main__')
