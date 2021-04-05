from conf import settings
from constants import bcolors
from constants import endpoints

from util import httpUtil
from util.print import pretty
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
            wfh_date = commit.get('date')

            payload = {
                "userId": settings.USER_ID,
                "reason": settings.WFH_REASON,
                "availability": settings.WFH_AVAILABILITY,
                "wfhDate": f'{wfh_date}',
                "wfhPlan": work_done
            }

            print(f"\n{bcolors.BOLD}Work Done:{bcolors.ENDC}")
            print(work_done)

            print(f"\n{bcolors.BOLD}Submitting WFH Request for {wfh_date} {wfh_date.strftime('%A')}{bcolors.ENDC}")
            output = httpUtil.post(endpoints.VYAGUTA_WFH_APPLY, payload)

            print(f"\n{bcolors.BOLD}WFH Response:{bcolors.ENDC}")
            pretty(output.get('data'))
