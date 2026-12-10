"""Build minimal, separate CapRover source archives."""

import argparse
import tarfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
FRONTEND_EXTENSIONS = {
    ".ts", ".tsx", ".js", ".css", ".svg", ".png", ".jpg", ".jpeg",
    ".webp", ".ico", ".woff", ".woff2", ".ttf", ".otf", ".json",
}


def add_file(archive: tarfile.TarFile, source: Path, target: str) -> None:
    if source.is_symlink() or not source.is_file():
        raise ValueError(f"Expected a regular file: {source}")
    archive.add(source, arcname=target, recursive=False)


def add_tree(archive: tarfile.TarFile, directory: str, extensions: set[str]) -> None:
    root = ROOT / directory
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root)
        if any(part.startswith(".") or part in {"__pycache__", "test", "tests"} for part in relative.parts):
            continue
        if path.is_symlink():
            raise ValueError(f"Symlinks are not allowed: {path}")
        if path.is_file() and path.suffix in extensions:
            if path.name in {"seed_demo.py", "seed_showcase.py"}:
                continue
            add_file(archive, path, path.relative_to(ROOT).as_posix())


def build(output: Path) -> None:
    output.mkdir(parents=True, exist_ok=True)
    with tarfile.open(output / "fleet-backend.tar", "w") as archive:
        for source, target in (
            ("deploy/caprover/backend/captain-definition", "captain-definition"),
            ("Dockerfile", "Dockerfile"),
            ("backend/requirements.txt", "backend/requirements.txt"),
            ("backend/alembic.ini", "backend/alembic.ini"),
        ):
            add_file(archive, ROOT / source, target)
        add_tree(archive, "backend/app", {".py"})
        add_tree(archive, "backend/alembic", {".py", ".mako"})

    with tarfile.open(output / "fleet-frontend.tar", "w") as archive:
        for source, target in (
            ("deploy/caprover/frontend/captain-definition", "captain-definition"),
            ("deploy/caprover/frontend/nginx.conf", "nginx.conf"),
            ("frontend/Dockerfile", "Dockerfile"),
            ("frontend/package.json", "package.json"),
            ("frontend/package-lock.json", "package-lock.json"),
            ("frontend/index.html", "index.html"),
            ("frontend/postcss.config.js", "postcss.config.js"),
            ("frontend/tailwind.config.js", "tailwind.config.js"),
            ("frontend/tsconfig.json", "tsconfig.json"),
            ("frontend/tsconfig.app.json", "tsconfig.app.json"),
            ("frontend/tsconfig.node.json", "tsconfig.node.json"),
            ("frontend/vite.config.ts", "vite.config.ts"),
        ):
            add_file(archive, ROOT / source, target)
        for directory in ("frontend/src", "frontend/public"):
            root = ROOT / directory
            for path in sorted(root.rglob("*")):
                relative = path.relative_to(root)
                if any(part.startswith(".") or part in {"test", "tests"} for part in relative.parts):
                    continue
                if path.is_symlink():
                    raise ValueError(f"Symlinks are not allowed: {path}")
                if path.is_file() and ".test." not in path.name and path.suffix.lower() in FRONTEND_EXTENSIONS:
                    add_file(archive, path, path.relative_to(ROOT / "frontend").as_posix())
    print(f"Created archives in {output.resolve()}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", required=True, type=Path)
    build(parser.parse_args().output_dir)
