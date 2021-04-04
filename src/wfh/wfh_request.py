import requests
import subprocess
from sys import argv
from pprint import pprint

from conf import settings, commands
from git.commit import get_user_commit
from standup.standup import git_standup


def wfh_request(days=settings.DAYS_SINCE):
    days_since = days
    user_id = settings.USER_ID
    wfh_reason = settings.WFH_REASON
    wfh_availability = settings.WFH_AVAILABILITY
    token = settings.TOKEN

    if(len(argv) > 2):
        try:
            days_since = int(argv[2])
            user_id = int(argv[2])
            wfh_reason = argv(3)
            wfh_availability = argv(4)
        except BaseException:
            pass

    commits = git_standup(days=days_since)

    for commit in commits:
        if commit.get('message'):
            payload = {
                "userId": user_id,
                "wfhDate": commit.get('date'),
                "reason": wfh_reason,
                "wfhPlan": commit.get('message'),
                "availability": wfh_availability
            }

            print('Submitting WFH Request for', commit.get('date'))

            output = requests.post(
                'https://leave.vyaguta.lftechnology.com/api/leave/wfh',
                json=payload,
                headers={
                    'authorization': 'Bearer {}'.format(token)})

            print('WFH Response:')
            pprint(output.json())
