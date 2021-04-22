import traceback
from pprint import pprint

from constants import bcolors
from git.projects_commits import get_project_commits


def git_standup(path, days=0):
    commits = []

    try:
        commits = get_project_commits(path, days)
    except BaseException:
        traceback.print_exc()
        return

    for commit in commits:
        print(f"{bcolors.BOLD}{commit.get('date')}{bcolors.ENDC}")
        projects = commit.get('projects')

        if len(projects):
            for project in projects:
                if project.get('message'):
                    print(f"\t{project.get('name')}")

                    for message in project.get('message').split('\n'):
                        print(f"\t\t{message}")
        else:
            print("\tNo Commits found for the day\n")

    return commits
