#!/usr/bin/env python3
import os
import re
import sys
import shutil
import tempfile
import subprocess
from pathlib import Path


def run_git(args, cwd=None, env=None, check=True):
    return subprocess.run(
        ["git", *args],
        cwd=cwd,
        env=env,
        check=check,
    )


def remove_path(path: Path):
    if path.is_symlink() or path.is_file():
        path.unlink()
    elif path.is_dir():
        shutil.rmtree(path)


def copy_source(source: Path, destination: Path):
    for entry in destination.iterdir():
        if entry.name != ".git":
            remove_path(entry)

    for entry in source.iterdir():
        if entry.name == ".git":
            continue
        target = destination / entry.name
        if entry.is_symlink():
            target.symlink_to(os.readlink(entry), target_is_directory=entry.is_dir())
        elif entry.is_dir():
            shutil.copytree(entry, target, symlinks=True)
        else:
            shutil.copy2(entry, target)


def main():
    repo_id = os.environ.get("REPO_ID", "").strip()
    username = os.environ.get("USERNAME", "")
    token = os.environ.get("TOKEN", "")
    source_value = os.environ.get("SRC_DIR") or os.environ.get("GITHUB_WORKSPACE", "")
    source = Path(source_value).resolve()
    branch = (
        os.environ.get("GITEE_BRANCH") or os.environ.get("GITHUB_REF_NAME") or "main"
    )
    commit_msg = os.environ.get("COMMIT_MSG") or "Sync from GitHub"

    repo_id = repo_id.removesuffix(".git")
    if not re.fullmatch(r"[^\s@:/\\?#]+/[^\s@:/\\?#]+", repo_id):
        raise ValueError("repo_id must be in the form owner/repo")
    repository = f"https://gitee.com/{repo_id}.git"
    if not username or not token:
        raise ValueError("username and token are required")
    if not source.is_dir():
        raise ValueError(f"Source directory does not exist: {source}")
    if "\n" in commit_msg or "\r" in commit_msg:
        raise ValueError("commit_msg must be a single line")

    git_env = os.environ.copy()
    git_env["GIT_TERMINAL_PROMPT"] = "0"
    git_env["GIT_ASKPASS_REQUIRE"] = "force"
    git_env["SYNC_USERNAME"] = username
    git_env["SYNC_TOKEN"] = token

    with tempfile.TemporaryDirectory(prefix="sync-to-gitee-") as temporary_directory:
        temporary_path = Path(temporary_directory)
        askpass = temporary_path / "askpass.sh"
        askpass.write_text(
            '#!/bin/sh\ncase "$1" in\n'
            '*sername*) printf "%s\\n" "$SYNC_USERNAME" ;;\n'
            '*) printf "%s\\n" "$SYNC_TOKEN" ;;\nesac\n',
            encoding="utf-8",
        )
        askpass.chmod(0o700)
        git_env["GIT_ASKPASS"] = str(askpass)

        clone = temporary_path / "gitee"
        run_git(["check-ref-format", "--branch", branch])
        run_git(["clone", repository, str(clone)], env=git_env)

        remote_branch = f"refs/remotes/origin/{branch}"
        branch_exists = (
            run_git(
                ["show-ref", "--verify", "--quiet", remote_branch],
                cwd=clone,
                env=git_env,
                check=False,
            ).returncode
            == 0
        )
        if branch_exists:
            run_git(
                ["checkout", "-B", branch, f"origin/{branch}"], cwd=clone, env=git_env
            )
        else:
            has_head = (
                run_git(
                    ["rev-parse", "--verify", "HEAD"],
                    cwd=clone,
                    env=git_env,
                    check=False,
                ).returncode
                == 0
            )
            if has_head:
                run_git(["checkout", "-b", branch], cwd=clone, env=git_env)
            else:
                run_git(["checkout", "--orphan", branch], cwd=clone, env=git_env)

        copy_source(source, clone)
        run_git(["config", "user.name", "github-actions[bot]"], cwd=clone, env=git_env)
        run_git(
            [
                "config",
                "user.email",
                "41898282+github-actions[bot]@users.noreply.github.com",
            ],
            cwd=clone,
            env=git_env,
        )
        run_git(["add", "--all"], cwd=clone, env=git_env)
        changes = run_git(
            ["diff", "--cached", "--quiet"],
            cwd=clone,
            env=git_env,
            check=False,
        ).returncode
        if changes == 0:
            print("Gitee is already up to date.")
            return
        if changes != 1:
            raise RuntimeError(
                f"Could not inspect staged changes (git exit code {changes})"
            )

        run_git(["commit", "-m", commit_msg], cwd=clone, env=git_env)
        run_git(["push", "origin", branch], cwd=clone, env=git_env)
        print(f"Synced repository contents to Gitee branch {branch}.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError, RuntimeError) as error:
        print(f"Sync to Gitee failed: {error}", file=sys.stderr)
        sys.exit(1)
