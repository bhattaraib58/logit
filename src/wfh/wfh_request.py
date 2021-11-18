import traceback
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
    except BaseException:
        traceback.print_exc()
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
                "wfhPlan": {
                        "type": "classic",
                        "detail": work_done
                }
            }

            print(f"\n{bcolors.BOLD}Work Done for {wfh_date} {wfh_date.strftime('%A')}{bcolors.ENDC}\n")
            print(work_done)

            while True:
                user_input = input('Do you want to submit the WFH Request (Y/N/E): ')

                if user_input.upper() == 'Y':
                    print(f"\n{bcolors.BOLD}Submitting WFH Request:{bcolors.ENDC}")
                    output = httpUtil.post(endpoints.VYAGUTA_WFH_API, payload)

                    print(f"\n{bcolors.BOLD}WFH Response:{bcolors.ENDC}")
                    pretty(output.get('data'))
                    break

                elif user_input.upper() == 'N':
                    break

                elif user_input.upper() == 'E':
                    pass
                else:
                    print("Enter One of (Y/N/E) Only!\n")
