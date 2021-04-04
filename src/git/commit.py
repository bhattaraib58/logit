import subprocess
from datetime import date, timedelta


def get_user_commit(days=0, author=''):
    # Add Author Name
    author_only = "--author={}"
    if author:
        author_only = author_only.format(author)
    else:
        user_name = subprocess.check_output(['git', 'config', 'user.name'],
                                            stderr=subprocess.STDOUT).decode("utf-8").strip()

        if user_name:
            author_only = author_only.format(user_name)
        else:
            author_only = author_only.format(".*")

    commits = []

    # Loop Commit for each day
    for day in range(days, -1, -1):
        # Commit Date Since
        if day == 0:
            commit_date = date.today()
        else:
            commit_date = date.today() - timedelta(day)

        commit_date = f'{commit_date}'
        commits_after = "--after={} 00:00".format(commit_date)
        commits_until = "--until={} 23:59".format(commit_date)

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

        commits.append({
            'date': commit_date,
            'message': commit_message
        })

    return commits
