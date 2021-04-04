from pprint import pprint

from conf.bcolors import bcolors
from git.commit import get_user_commit

def git_standup(days=0):
    commits=[]

    try:
        commits=get_user_commit(days)
    except Exception as e:
        print(e)
        return

    for commit in commits:
        print(f"{bcolors.BOLD}{commit.get('date')}{bcolors.ENDC}")

        if commit.get('message'):
            for message in commit.get('message').split('\n'):
                print(f"\t{message}")
        else:
                print("\tNo Commits found for the day\n")
    
    return commits
