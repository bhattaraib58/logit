import requests
import subprocess
from pprint import pprint

from conf import settings
from standup.standup import git_standup
from git.projects_commits import get_project_commits


def wfh_request(path, days):
    commits = []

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
                "userId": settings.USER_ID,
                "reason": settings.WFH_REASON,
                "availability": settings.WFH_AVAILABILITY,
                "wfhDate": commit.get('date'),
                "wfhPlan": work_done
            }

            print('Work Done:')
            print(work_done)
            print('Submitting WFH Request for', commit.get('date'))

            output = requests.post(
                'https://dev-leave.vyaguta.lftechnology.com/api/leave/wfh',
                json=payload,
                headers={
                    'authorization': 'Bearer {}'.format(settings.ACCESS_TOKEN)})

            print('WFH Response:')
            pprint(output.json())
