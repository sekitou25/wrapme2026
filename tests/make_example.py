"""Render only synthetic records, in an isolated workspace."""
from helpers import ROOT, isolated, sample, sessions, run, build, PERIOD, NOW
from context import Context


def main():
    with isolated() as home:
        sample(home, extras=False)
        ctx = Context(run.cli().parse_args(PERIOD+['--no-save','--live-only']),NOW)
        c, history, stats = sessions.collect(ctx)
        page = run.compose(ctx, c, history, stats)
        assert stats['totals']['prompts_you_typed'] == 6 and stats['totals']['sessions'] == 4
        page['reportMeta']['synthetic'] = True
        target = ROOT/'examples/wrapped-demo.html'
        build.build(page, target)
        print(target)
        print(stats['totals'], stats['peak_hour'])


if __name__ == '__main__':
    main()
