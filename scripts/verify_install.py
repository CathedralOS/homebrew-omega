#!/usr/bin/env python3
"""Verify the installed Homebrew Omega bundle manifest and cold Git build."""

import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

import blake3

HOST_TARGETS = {
    "x86_64-pc-windows-msvc": "windows_x86_64",
    "aarch64-pc-windows-msvc": "windows_arm64",
    "aarch64-apple-darwin": "macos_arm64",
    "x86_64-apple-darwin": "macos_x86_64",
    "x86_64-unknown-linux-gnu": "linux_x86_64",
    "aarch64-unknown-linux-gnu": "linux_arm64",
}

SMOKE_MAIN = """use {omega}/language/core/process/process_exit.omg as process;

public machine start()
reaches |process|::ProcessExit
{
    |process|::ProcessExit::exit_process(42);
}
"""

SMOKE_BUILD_TEMPLATE = """use main.omg as application;
use {omega}/build/dependency.omg;
use {omega}/language/core/process/process_exit.omg as process;

machine build(plan: @mutable BuildPlan) {
    plan.product = BuildProduct::Application { name: "first_program" };
    let system: DependencyDescription = |dependency|::from_source(@SOURCE@);
    let allowed: [BoundaryServiceReference; 1] = [
        Build::service::<|process|::ProcessExit>(plan)
    ];
    _ = |dependency|::add(plan, system, @allowed[..]);
    Build::bind(plan, windows_x86_64::ProgramEntry, |application|::start);
    Build::bind(plan, windows_arm64::ProgramEntry, |application|::start);
    Build::bind(plan, linux_x86_64::ProgramEntry, |application|::start);
    Build::bind(plan, linux_arm64::ProgramEntry, |application|::start);
    Build::bind(plan, macos_arm64::ProgramEntry, |application|::start);
    Build::bind(plan, macos_x86_64::ProgramEntry, |application|::start);
}
"""


def run(arguments, *, cwd, environment, expected=0, timeout=600):
    result = subprocess.run(
        [str(argument) for argument in arguments],
        cwd=str(cwd),
        env=environment,
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    if result.returncode != expected:
        raise RuntimeError(
            f"command failed (exit {result.returncode}, expected {expected}): {arguments}\n"
            f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
        )
    return result.stdout


def library_digest(root):
    entries = []
    for path in root.rglob("*"):
        name = path.relative_to(root).as_posix()
        parts = name.split("/")
        if ".git" in parts or parts[0] == "build" or parts[0].lower() == "omega.lock":
            continue
        if path.is_symlink() or not (path.is_dir() or path.is_file()):
            raise ValueError(f"unsupported library entry: {name}")
        entries.append((name.encode("utf-8"), path))
    digest = blake3.blake3(b"omega-source-tree-v4\0")

    def frame(value):
        digest.update(len(value).to_bytes(8, "little"))
        digest.update(value)

    digest.update(len(entries).to_bytes(8, "little"))
    for name, path in sorted(entries):
        digest.update(b"entry")
        frame(name)
        if path.is_dir():
            digest.update(b"directory")
            digest.update((0o555).to_bytes(2, "little"))
        else:
            digest.update(b"file")
            digest.update(bytes([os.name != "nt" and bool(path.stat().st_mode & 0o111)]))
            frame(path.read_bytes())
    return digest.hexdigest()


def verify_manifest(bundle):
    manifest = json.loads((bundle / "manifest.json").read_text(encoding="utf-8"))
    actual = {
        path.relative_to(bundle).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in bundle.rglob("*")
        if path.is_file() and path != bundle / "manifest.json"
    }
    if actual != manifest["files"]:
        raise ValueError("bundle content differs from manifest")
    if "library_sha256" in manifest:
        if library_digest(bundle / "lib/omega/library") != manifest["library_sha256"]:
            raise ValueError("bundle library digest differs from manifest")
    return manifest


SMOKE_CHECK = """use {omega}/language/core/process/process_exit.omg as process;
public machine smoke(value: u32) -> u32 { value }
"""


def check_smoke(executable, workspace):
    environment = os.environ.copy()
    for name in ("OMEGA_LIBRARY_ROOT", "GH_TOKEN", "GITHUB_TOKEN"):
        environment.pop(name, None)
    check_file = workspace / "check.omg"
    check_file.write_text(SMOKE_CHECK, encoding="utf-8")
    run([executable, "--check", check_file], cwd=workspace, environment=environment, expected=0, timeout=300)


def git_source_smoke(executable, manifest, workspace):
    environment = os.environ.copy()
    for name in ("OMEGA_LIBRARY_ROOT", "GH_TOKEN", "GITHUB_TOKEN"):
        environment.pop(name, None)
    home = workspace / "git smoke home"
    home.mkdir(mode=0o700)
    environment.update(
        HOME=str(home),
        USERPROFILE=str(home),
        LOCALAPPDATA=str(home),
        XDG_CACHE_HOME=str(home),
    )
    project = workspace / "git source smoke"
    project.mkdir()
    source = (
        'Source::Git { repository: "https://github.com/CathedralOS/Omega.git", '
        f'revision: "{manifest["commit"]}", '
        'selection: PackageSelection::Named { package: "system" } }'
    )
    (project / "build.omg").write_text(
        SMOKE_BUILD_TEMPLATE.replace("@SOURCE@", source),
        encoding="utf-8",
    )
    (project / "main.omg").write_text(SMOKE_MAIN, encoding="utf-8")
    target = HOST_TARGETS[(manifest.get("host") or manifest["target"])]
    run(
        [executable, "packages", "update", "--project", project, "--target", target],
        cwd=workspace,
        environment=environment,
        expected=3,
        timeout=600,
    )
    review = project / "build/package-manager" / f"review-{target}.txt"
    document = review.read_bytes().decode("utf-8")
    document, accepted = re.subn(r"(?m)^(decision .+) pending$", r"\1 accept", document)
    if not accepted:
        raise ValueError("git smoke fixture produced no pending review decisions")
    review.write_bytes(document.encode("utf-8"))
    run(
        [executable, "packages", "update", "--resume", "--project", project, "--offline"],
        cwd=workspace,
        environment=environment,
        expected=0,
        timeout=600,
    )
    lock = project / "omega.lock"
    accepted_lock = lock.read_bytes()
    output = workspace / "git native output"
    run(
        [
            executable,
            "build",
            "--offline",
            "--target",
            target,
            "--build-dir",
            output,
            project / "build.omg",
        ],
        cwd=workspace,
        environment=environment,
        expected=0,
        timeout=900,
    )
    program = output / ("omega-program.exe" if os.name == "nt" else "omega-program")
    run([program], cwd=workspace, environment=environment, expected=42, timeout=120)
    if lock.read_bytes() != accepted_lock:
        raise ValueError("offline compilation changed the accepted package lock")


def main():
    located = shutil.which("omega")
    if not located:
        raise RuntimeError("omega is not on PATH")
    executable = Path(located).resolve()
    manifest = verify_manifest(executable.parent.parent)
    workspace = Path("build/public-install").resolve()
    if workspace.exists():
        shutil.rmtree(workspace)
    workspace.mkdir(parents=True)
    check_smoke(executable, workspace)
    git_source_smoke(executable, manifest, workspace)
    host = manifest.get('host') or manifest['target']
    print(f"verified {manifest['version']} ({manifest['commit']}; {host})")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as error:
        print(f"verify_install: {error}", file=sys.stderr)
        sys.exit(1)
