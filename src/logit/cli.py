import argparse
from pathlib import Path


def main(argv=None):
    parser = argparse.ArgumentParser(prog="logit")
    commands = parser.add_subparsers(required=True)
    standup = commands.add_parser("standup", help="Show daily work activity")
    standup.add_argument("-p", "--path", type=Path, default=Path.cwd())
    standup.add_argument("-d", "--days", type=int, default=0)
    args = parser.parse_args(argv)
    from standup.standup import git_standup
    git_standup(args.path, args.days)
