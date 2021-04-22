#! /usr/bin/env python3

"""Top-level package for Log Get/ Log It"""

__author__ = """Biplap Bhattarai"""
__email__ = 'bhattaraib58@gmail.com'
__version__ = '0.0.1'

import argparse
from pathlib import Path

from conf import settings
from constants import commands

from conf.actualizer import set_config
from standup.standup import git_standup
from wfh.wfh_report import wfh_report
from wfh.wfh_request import wfh_request
from wfh.wfh_response import wfh_response
from git.projects_commits import get_project_commits

if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description='These are commands used in various situations:')

    parser.add_argument(
        'task',
        type=str,
        help=f'{commands.SET_CONFIG}, {commands.STANDUP}, {", ".join(commands.WFH)}')
    parser.add_argument('-p', "--path", type=Path, nargs="?", default=Path("."), help="Path to the project directory")
    parser.add_argument('-d', '--days', type=int, default=0,
                        help="number of days to fetch for")
    parser.add_argument('-a', '--all', action='store_true', help="Get All/ Approve All")

    args = parser.parse_args()

    if args.task == commands.SET_CONFIG:
        set_config()
    elif args.task == commands.STANDUP:
        git_standup(args.path, args.days)
    elif args.task in commands.WFH:
        if args.task == commands.WFH_REQUEST:
            wfh_request(args.path, args.days)
        elif args.task == commands.WFH_REPORT:
            wfh_report()
        elif args.task == commands.WFH_RESPONSE:
            wfh_response(args.all)
    else:
        print('Missing Command', 'Enter one of:', f'{commands.SET_CONFIG}, {commands.STANDUP}, {", ".join(commands.WFH)}')
