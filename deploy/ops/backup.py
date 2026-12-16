"""Offline logical backup and restore for a SkillNest database and file volumes."""

from argparse import ArgumentParser
from hashlib import file_digest
import json
import ntpath
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import shutil
import subprocess
import sys
import tarfile


PAYLOADS = ("database.dump", "uploads.tar.gz")


def reserved_windows_name(part):
    if hasattr(ntpath, "isreserved"):
        return ntpath.isreserved(part)
    return PureWindowsPath(part).is_reserved()


def pg_command(program, *arguments, capture=False):
    command = Path(os.environ["SKILLNEST_PG_BIN"]) / program if "SKILLNEST_PG_BIN" in os.environ else program
    environment = {
        **os.environ,
        "PGHOST": os.environ["POSTGRES_HOST"],
        "PGPORT": os.environ.get("POSTGRES_PORT", "5432"),
        "PGUSER": os.environ["POSTGRES_USER"],
        "PGDATABASE": os.environ["POSTGRES_DB"],
        "PGPASSWORD": Path(os.environ["POSTGRES_PASSWORD_FILE"]).read_text(encoding="utf-8").rstrip("\r\n"),
    }
    return subprocess.run(
        [str(command), *map(str, arguments)], env=environment, check=True, text=True, capture_output=capture,
    )


def checksum(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def add_directory(archive, root, name):
    if root.is_symlink() or not root.is_dir():
        raise ValueError(f"The {name} volume must be a directory.")
    for path in sorted(root.rglob("*")):
        if path.is_symlink() or not (path.is_dir() or path.is_file()):
            raise ValueError(f"The {name} volume contains an unsupported file type.")
        archive.add(path, arcname=f"{name}/{path.relative_to(root).as_posix()}", recursive=False)


def backup(destination, volumes):
    destination.mkdir(mode=0o700, parents=False)
    pg_command("pg_dump", "--no-password", "--format=custom", "--file", destination / PAYLOADS[0])
    with tarfile.open(destination / PAYLOADS[1], "w:gz", dereference=True) as archive:
        for name, root in volumes.items():
            add_directory(archive, root, name)
    manifest = {filename: checksum(destination / filename) for filename in PAYLOADS}
    (destination / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print("Database and file snapshot written. Protect it as sensitive customer data.")


def archive_path(member, volumes):
    name = PurePosixPath(member.name)
    if (
        not (member.isdir() or member.isfile()) or name.is_absolute() or len(name.parts) < 2
        or name.parts[0] not in volumes or ".." in name.parts or "\\" in member.name
        or any(":" in part or part.endswith((" ", ".")) or reserved_windows_name(part) for part in name.parts)
    ):
        raise ValueError("The file archive contains an unsafe entry.")
    return volumes[name.parts[0]].joinpath(*name.parts[1:])


def restore(source, volumes):
    manifest = json.loads((source / "manifest.json").read_text(encoding="utf-8"))
    if manifest != {filename: checksum(source / filename) for filename in PAYLOADS}:
        raise ValueError("A backup file does not match its recorded checksum.")
    if any(root.is_symlink() or not root.is_dir() or any(root.iterdir()) for root in volumes.values()):
        raise ValueError("Restore requires two empty upload directories.")
    has_tables = pg_command(
        "psql", "--no-password", "-X", "-At", "-v", "ON_ERROR_STOP=1", "-c",
        "SELECT EXISTS(SELECT 1 FROM pg_class WHERE relnamespace = 'public'::regnamespace "
        "AND relkind IN ('r', 'p', 'f', 'v', 'm', 'S'))",
        capture=True,
    )
    if has_tables.stdout.strip() != "f":
        raise ValueError("Restore requires an empty application schema in a fresh database.")
    with tarfile.open(source / PAYLOADS[1], "r:gz") as archive:
        members = archive.getmembers()
        output_paths = [archive_path(member, volumes) for member in members]
        if len(set(output_paths)) != len(output_paths):
            raise ValueError("The file archive contains duplicate paths.")
        pg_command("pg_restore", "--no-password", "--single-transaction", "--no-owner", "--no-privileges", "-d",
                   os.environ["POSTGRES_DB"], source / PAYLOADS[0])
        old_mask = os.umask(0o022)
        try:
            for member, path in zip(members, output_paths, strict=True):
                private = PurePosixPath(member.name).parts[0] == "private_resumes"
                directory_mode = 0o700 if private else 0o755
                if member.isdir():
                    path.mkdir(mode=directory_mode, parents=True, exist_ok=True)
                else:
                    path.parent.mkdir(mode=directory_mode, parents=True, exist_ok=True)
                    with archive.extractfile(member) as content, path.open("xb") as destination:
                        path.chmod(0o600 if private else 0o644)
                        shutil.copyfileobj(content, destination)
        finally:
            os.umask(old_mask)
    print("Database and upload files restored. Apply the release step to refresh grants and collected static files.")


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("backup", "restore"))
    parser.add_argument("directory", type=Path)
    parser.add_argument("--media", type=Path, default=Path("/srv/skillnest/media"))
    parser.add_argument("--resumes", type=Path, default=Path("/srv/skillnest/private_resumes"))
    parser.add_argument("--confirm-empty-target", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    volumes = {"media": args.media, "private_resumes": args.resumes}
    if args.media.resolve().is_relative_to(args.resumes.resolve()) or args.resumes.resolve().is_relative_to(args.media.resolve()):
        parser.error("Use distinct, non-nested upload directories.")
    try:
        if args.operation == "backup":
            backup(args.directory, volumes)
        else:
            if not args.confirm_empty_target:
                parser.error("Restore requires --confirm-empty-target.")
            restore(args.directory, volumes)
    except (OSError, ValueError, tarfile.TarError, subprocess.CalledProcessError) as error:
        sys.exit(f"Snapshot operation failed: {error}")


if __name__ == "__main__":
    main()
