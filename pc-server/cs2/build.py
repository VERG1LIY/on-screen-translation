"""Build from repository root with Python 3.11+, x64 GCC and GNU ld (i386pep)."""
from pathlib import Path
import subprocess
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
SERVER = HERE.parent
IMPORTS = """IMPORTS
KERNEL32.GetModuleFileNameW
KERNEL32.GetEnvironmentVariableW
KERNEL32.GetFileAttributesW
KERNEL32.CreateProcessW
KERNEL32.CloseHandle
KERNEL32.ExitProcess
USER32.MessageBoxW
"""


def build():
    output = SERVER / "Start-CS2.exe"
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp)
        (path / "imports.def").write_text(IMPORTS, encoding="ascii")
        subprocess.run(["gcc", "-mabi=ms", "-fshort-wchar", "-fno-stack-protector",
                        "-fno-asynchronous-unwind-tables", "-mno-red-zone", "-fno-ident",
                        "-ffreestanding", "-Wall", "-Werror", "-Os", "-c", HERE / "launcher.c",
                        "-o", "launch.o"], cwd=path, check=True)
        subprocess.run(["ld", "-mi386pep", "--subsystem", "windows", "--no-insert-timestamp",
                        "-s", "-e", "start", "launch.o", "imports.def", "-o", output],
                       cwd=path, check=True)
    with zipfile.ZipFile(output, "a") as app:
        for directory, files in ((HERE, ("__main__.py", "chat.py", "winclip.py")),
                                 (SERVER, ("appearance.py", "performance.py"))):
            for file in files:
                source = (directory / file).read_bytes().replace(b"\r\n", b"\n")
                compile(source, file, "exec")
                app.writestr(zipfile.ZipInfo(file), source, zipfile.ZIP_DEFLATED)
    print(output)


if __name__ == "__main__":
    build()
