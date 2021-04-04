import subprocess
from pathlib import Path
from typing import Iterable


def is_git_repo(path: Path) -> bool:
    try:
        with working_directory(path):
            is_git_repo = subprocess.check_output(['git', 'rev-parse', '--is-inside-work-tree'],
                                                  stderr=subprocess.STDOUT).decode("utf-8").strip()

            return is_git_repo == "true"
    except BaseException:
        return (path / ".git").is_dir()


def find_git_repos(path: Path) -> Iterable[Path]:
    if is_git_repo(path):
        yield path.resolve()
    else:
        for child in path.iterdir():
            if child.is_dir():
                if is_git_repo(child):
                    yield child
                else:
                    yield from find_git_repos(child)


def get_author_name(author):
    if author:
        return author
    else:
        user_name = subprocess.check_output(['git', 'config', 'user.name'],
                                            stderr=subprocess.STDOUT).decode("utf-8").strip()
        if user_name:
            return user_name
        else:
            return ".*"
