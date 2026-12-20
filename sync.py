#!/usr/bin/env python3
import os
import sys
import shutil
import tempfile
import subprocess
from pathlib import Path
from urllib.parse import urlparse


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
    repository = os.environ.get("GITEE_REPOSITORY", "").strip()
    username = os.environ.get("GITEE_USERNAME", "")
    token = os.environ.get("GITEE_TOKEN", "")
    source_value = os.environ.get("SOURCE_DIRECTORY") or os.environ.get(
        "GITHUB_WORKSPACE", ""
    )
    source = Path(source_value).resolve()
    branch = (
        os.environ.get("GITEE_BRANCH") or os.environ.get("GITHUB_REF_NAME") or "main"
    )
    commit_message = os.environ.get("SYNC_COMMIT_MESSAGE") or "Sync from GitHub"

    parsed_repository = urlparse(repository)
    if (
        parsed_repository.scheme != "https"
        or not parsed_repository.hostname
        or not (
            parsed_repository.hostname == "gitee.com"
            or parsed_repository.hostname.endswith(".gitee.com")
        )
        or parsed_repository.username
        or parsed_repository.password
    ):
        raise ValueError(
            "gitee_repository must be an HTTPS Gitee repository URL without embedded credentials"
        )
    if not username or not token:
        raise ValueError("gitee_username and gitee_token are required")
    if not source.is_dir():
        raise ValueError(f"Source directory does not exist: {source}")
    if "\n" in commit_message or "\r" in commit_message:
        raise ValueError("commit_message must be a single line")

    git_env = os.environ.copy()
    git_env["GIT_TERMINAL_PROMPT"] = "0"
    git_env["GIT_ASKPASS_REQUIRE"] = "force"
    git_env["GITEE_USERNAME"] = username
    git_env["GITEE_TOKEN"] = token

    with tempfile.TemporaryDirectory(prefix="sync-to-gitee-") as temporary_directory:
        temporary_path = Path(temporary_directory)
        askpass = temporary_path / "askpass.sh"
        askpass.write_text(
            '#!/bin/sh\ncase "$1" in\n'
            '*sername*) printf "%s\\n" "$GITEE_USERNAME" ;;\n'
            '*) printf "%s\\n" "$GITEE_TOKEN" ;;\nesac\n',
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
        run_git(["config", "user.name", "GitHub Actions"], cwd=clone, env=git_env)
        run_git(
            ["config", "user.email", "github-actions[bot]@users.noreply.github.com"],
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

        run_git(["commit", "-m", commit_message], cwd=clone, env=git_env)
        run_git(["push", "origin", branch], cwd=clone, env=git_env)
        print(f"Synced repository contents to Gitee branch {branch}.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError, RuntimeError) as error:
        print(f"Sync to Gitee failed: {error}", file=sys.stderr)
        sys.exit(1)
