import subprocess
from pathlib import Path
from typing import Iterable
from util.working_directory import working_directory


def is_git_repo(path: Path) -> bool:
    try:
        with working_directory(path):
            is_git_repo = subprocess.check_output(['git', 'rev-parse', '--is-inside-work-tree'],
                                                  stderr=subprocess.STDOUT).decode("utf-8").strip()

            return is_git_repo == "true"
    except BaseException:
        return (path / ".git").is_dir()


def find_git_repos(path: Path, depth=3) -> Iterable[Path]:
    if depth:
        if is_git_repo(path):
            yield path.resolve()
        else:
            for child in path.iterdir():
                if child.is_dir():
                    if is_git_repo(child):
                        yield child
                    else:
                        yield from find_git_repos(child, depth - 1)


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


def get_project_name():
    try:
        project_path = subprocess.check_output(['git', 'rev-parse', '--show-toplevel'],
                                               stderr=subprocess.STDOUT).decode("utf-8").strip()
        project_name = project_path.split('/')[-1]

        return project_name

    except BaseException:
        project_path = subprocess.check_output(['pwd'],
                                               stderr=subprocess.STDOUT).decode("utf-8").strip()
        return project_path
