"""Package only reviewed source and web assets. Never include instance data."""

from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from jinja2 import Environment, FileSystemLoader


def build():
    env = Environment(loader=FileSystemLoader("templates"))
    templates = [
        Path("templates") / name for name in env.list_templates(extensions=["html"])
    ]
    for template in templates:
        env.get_template(template.name)
    shared = [
        Path(name)
        for name in (
            "accounts.py",
            "app.py",
            "requirements.lock",
            "requirements.txt",
            "README.md",
            "static/forms.js",
            "static/style.css",
            "static/terminal.svg",
        )
    ]
    for filename, extra in [
        ("BIAL-release.zip", ["production.py", "setup_pilot.py"]),
        ("BIAL-Windows.zip", ["launch.py", "Start-BIAL.cmd", "test_app.py"]),
    ]:
        with ZipFile(filename, "w", ZIP_DEFLATED) as archive:
            for path in [*shared, *templates, *map(Path, extra)]:
                if path.is_symlink():
                    raise ValueError(path)
                archive.write(path)
        with ZipFile(filename) as archive:
            assert archive.testzip() is None
            print(filename, len(archive.namelist()), "files verified")


if __name__ == "__main__":
    build()
