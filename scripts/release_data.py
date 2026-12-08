"""Back up or restore the release Compose project's database and upload volume.

Restore refuses any existing target project or volume. Backups contain plaintext
document data and must be moved to an encrypted, access-controlled location.
"""

import argparse
import hashlib
import json
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
EXPECTED_REVISION = "20261118_document_visibility"
SUPPORTED_RESTORE_REVISIONS = {
    "20261111_initial", "20261111_roles", "20261111_accounts",
    "20261113_document_requests", "20261114_approved_only_library",
    "20261115_document_categories", "20261117_work_guides", "20261117_guide_revisions", EXPECTED_REVISION,
}


def run(*args: str, stdout=None, check=True) -> subprocess.CompletedProcess:
    return subprocess.run(args, cwd=ROOT, stdout=stdout or subprocess.PIPE,
                          stderr=subprocess.PIPE, check=check)


def compose(project: str, env_file: str, *args: str, stdout=None) -> subprocess.CompletedProcess:
    return run("docker", "compose", "-p", project, "--env-file", env_file,
               "-f", "docker-compose.release.yml", *args, stdout=stdout)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def files_in(root: Path) -> dict[str, str]:
    result = {}
    for path in root.rglob("*"):
        if path.is_symlink():
            raise ValueError(f"Backup contains an unsupported entry: {path}")
        if path.is_dir():
            continue
        if not path.is_file():
            raise ValueError(f"Backup contains an unsupported entry: {path}")
        result[path.relative_to(root).as_posix()] = sha256(path)
    return result


def check_project_name(value: str) -> str:
    if not re.fullmatch(r"[a-z][a-z0-9-]{2,39}", value):
        raise ValueError("Project name must contain only lowercase letters, digits, and hyphens.")
    return value


def helper_copy(project: str, host_dir: Path, *, restore: bool) -> None:
    volume = f"{project}_release_uploads"
    if restore:
        code = (
            "import os,pwd,shutil; from pathlib import Path; "
            "src=Path('/backup/uploads'); dst=Path('/data/uploads'); "
            "u=pwd.getpwnam('app'); "
            "shutil.copytree(src,dst,dirs_exist_ok=True); "
            "os.chown(dst,u.pw_uid,u.pw_gid); "
            "[os.chown(p,u.pw_uid,u.pw_gid) for p in dst.rglob('*')]"
        )
        volume_arg = f"{volume}:/data/uploads"
        host_arg = f"{host_dir}:/backup:ro"
    else:
        code = (
            "import shutil; from pathlib import Path; "
            "shutil.copytree('/data/uploads','/backup/uploads',dirs_exist_ok=True)"
        )
        volume_arg = f"{volume}:/data/uploads:ro"
        host_arg = f"{host_dir}:/backup"
    run("docker", "run", "--rm", "--user", "root", "-v", volume_arg,
        "-v", host_arg, "--entrypoint", "python", f"{project}-api", "-c", code)


def backup(project: str, env_file: str, destination: Path) -> None:
    if destination.exists():
        raise ValueError("Backup destination already exists; choose a new directory.")
    revision = compose(project, env_file, "exec", "-T", "db", "psql", "-U", "knowledge",
                       "-d", "knowledge", "-tA", "-c", "SELECT version_num FROM alembic_version").stdout.decode().strip()
    if revision != EXPECTED_REVISION:
        raise ValueError(f"Unexpected database revision: {revision!r}")
    destination.mkdir(parents=True)
    compose(project, env_file, "stop", "web", "api", "worker")
    try:
        with (destination / "database.dump").open("wb") as stream:
            compose(project, env_file, "exec", "-T", "db", "pg_dump", "-U", "knowledge",
                    "-d", "knowledge", "-Fc", stdout=stream)
        helper_copy(project, destination, restore=False)
        uploads = destination / "uploads"
        manifest = {
            "format": 1,
            "created_at_utc": datetime.now(timezone.utc).isoformat(),
            "schema_revision": revision,
            "database_sha256": sha256(destination / "database.dump"),
            "uploads": files_in(uploads),
        }
        (destination / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    finally:
        compose(project, env_file, "start", "api", "worker", "web")
    print(f"Backup verified: {len(manifest['uploads'])} uploaded files; {destination}")


def restore(project: str, env_file: str, source: Path) -> None:
    manifest = json.loads((source / "manifest.json").read_text(encoding="utf-8"))
    if manifest.get("format") != 1 or manifest.get("schema_revision") not in SUPPORTED_RESTORE_REVISIONS:
        raise ValueError("Unsupported backup format or schema revision.")
    if sha256(source / "database.dump") != manifest.get("database_sha256"):
        raise ValueError("Database dump checksum mismatch.")
    if files_in(source / "uploads") != manifest.get("uploads"):
        raise ValueError("Uploaded-file checksums do not match the manifest.")
    containers = run("docker", "ps", "-a", "--filter", f"label=com.docker.compose.project={project}",
                     "--format", "{{.ID}}").stdout.strip()
    if containers:
        raise ValueError("Restore requires a new, empty Compose project.")
    for name in (f"{project}_release_postgres_data", f"{project}_release_uploads"):
        if run("docker", "volume", "inspect", name, check=False).returncode == 0:
            raise ValueError(f"Restore refuses existing volume: {name}")
    compose(project, env_file, "build", "api", "worker", "web")
    compose(project, env_file, "up", "-d", "--wait", "db")
    with (source / "database.dump").open("rb") as stream:
        subprocess.run([
            "docker", "compose", "-p", project, "--env-file", env_file,
            "-f", "docker-compose.release.yml", "exec", "-T", "db", "pg_restore",
            "-U", "knowledge", "-d", "knowledge", "--no-owner", "--no-privileges",
        ], cwd=ROOT, stdin=stream, check=True)
    helper_copy(project, source, restore=True)
    compose(project, env_file, "up", "-d", "--wait", "api", "worker", "web")
    print(f"Restored into new Compose project {project}; verify the application before using it.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("backup", "restore"))
    parser.add_argument("path", type=Path)
    parser.add_argument("--project", required=True, type=check_project_name)
    parser.add_argument("--env-file", default=".env.release")
    args = parser.parse_args()
    if not (ROOT / args.env_file).is_file():
        raise SystemExit(f"Environment file not found: {args.env_file}")
    path = args.path.resolve()
    try:
        if args.action == "backup":
            backup(args.project, args.env_file, path)
        else:
            restore(args.project, args.env_file, path)
    except (ValueError, FileNotFoundError) as exc:
        parser.error(str(exc))
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or b"").decode(errors="replace").strip()
        raise SystemExit(f"Docker operation failed: {detail[:500]}") from exc


if __name__ == "__main__":
    main()
