import requests
import subprocess
from pprint import pprint

from conf import settings, commands
from standup.standup import git_standup
from git.projects_commits import get_project_commits


def wfh_request(path, days):
    commits = []
    token = settings.TOKEN
    user_id = settings.USER_ID
    wfh_reason = settings.WFH_REASON
    wfh_availability = settings.WFH_AVAILABILITY

    try:
        commits = get_project_commits(path, days)
    except Exception as e:
        print(e)
        return

    for commit in commits:
        work_done = ''
        projects = commit.get('projects')

        if len(projects):
            for project in projects:
                work_done += f"{project.get('name')}\n"

                for message in project.get('message').split('\n'):
                    work_done += f"\t{message}\n"

        if work_done:
            payload = {
                "userId": user_id,
                "wfhDate": commit.get('date'),
                "reason": wfh_reason,
                "wfhPlan": work_done,
                "availability": wfh_availability
            }

            print('Work Done:')
            print(work_done)
            print('Submitting WFH Request for', commit.get('date'))

            output = requests.post(
                'https://leave.vyaguta.lftechnology.com/api/leave/wfh',
                json=payload,
                headers={
                    'authorization': 'Bearer {}'.format(token)})

            print('WFH Response:')
            pprint(output.json())
