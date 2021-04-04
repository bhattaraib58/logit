import subprocess
from pprint import pprint
from datetime import date, timedelta

from util.util import is_empty
from util.working_directory import working_directory
from git.util import find_git_repos, get_author_name, get_project_name


def get_project_commits(path, days=0, author=''):
    main_commits = []

    if is_empty(find_git_repos(path)):
        print("No git repositories found in path")
    else:
        for day in range(days, -1, -1):
            # Commit Date Since
            if day == 0:
                commit_date = date.today()
            else:
                commit_date = date.today() - timedelta(day)

            commit_date = f'{commit_date}'
            commits_after = "--after={} 00:00".format(commit_date)
            commits_until = "--until={} 23:59".format(commit_date)

            commit_for_day = {
                'date': commit_date,
                'projects': []
            }

            for repo_path in find_git_repos(path):
                with working_directory(repo_path):
                    # Add Author Name
                    author_only = "--author={}".format(get_author_name(author))

                    project_name = get_project_name()

                    # Get Commit Messages
                    commit_message = subprocess.check_output([
                        'git',
                        'log',
                        '--no-merges',
                        '--abbrev-commit',
                        '--date=iso',
                        '--exclude=refs/stash',
                        '--pretty=%s',
                        author_only,
                        commits_after,
                        commits_until],
                        stderr=subprocess.STDOUT
                    ).decode("utf-8")

                    if(commit_message):
                        commit_for_day['projects'].append({
                            "name": project_name,
                            'message': commit_message
                        })

            main_commits.append(commit_for_day)

    return main_commits
