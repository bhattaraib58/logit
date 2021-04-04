from pprint import pprint

from util.util import is_empty
from git.util import find_git_repos
from git.commit import get_user_commit
from util.working_directory import working_directory


def get_project_commits(path, days):
    main_commits = []

    if is_empty(find_git_repos(path)):
        print("No git repositories found in path")
    else:
        for repo_path in find_git_repos(path):
            with working_directory(repo_path):
                commits = []

                try:
                    commits = get_user_commit(days)
                except Exception as e:
                    print(e)
                    return

                main_commits.append(commits)

    pprint(main_commits)
