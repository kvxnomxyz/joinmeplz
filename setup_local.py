from argparse import ArgumentParser
from hashlib import new
import os
from pathlib import Path
from platform import machine
import tarfile
import shutil
import subprocess
import sys
from urllib.request import urlopen
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parent
WORK = ROOT / "work"
COMMIT = "a7b54c8e04d1fcafe56dd302db1557c13f60d506"
DOTNET = (
    "https://builds.dotnet.microsoft.com/dotnet/Sdk/8.0.428/dotnet-sdk-8.0.428-win-x64.zip",
    "sha512", "cce1dc5cfb2c5b73ddd9d3658f6009deb85be3a58dbec44a6dfe3910bb32b044ad2fc6bb28c77aded70c73270a204d207fe790dcb82ffca6c7b42c1335b51c21",
)
LLAMA = (
    "https://github.com/ggml-org/llama.cpp/releases/download/b13146/llama-b13146-bin-win-cpu-x64.zip",
    "sha256", "8664888616ebdfbccf2c0bc0f41506631c36eaff766e220deaf40a5d8a28cdc8",
)
DOTNET_LINUX = (
    "https://builds.dotnet.microsoft.com/dotnet/Sdk/8.0.428/dotnet-sdk-8.0.428-linux-x64.tar.gz",
    "sha512", "33212bb99a2bf003973d41106c7e8fe94208a12958ff601d4a476be379403c85a7dc9183a6ec64dfb44ded7102965be09f35add1758e68e9251bae7891d7b7bf",
)
LLAMA_LINUX = (
    "https://github.com/ggml-org/llama.cpp/releases/download/b13146/llama-b13146-bin-ubuntu-x64.tar.gz",
    "sha256", "804a500dba2cd0096970128fa826a8ba9b60c614ec190407d6ca520183aa9dda",
)
MODEL_NAME = "Qwen3-0.6B-Q8_0.gguf"
MODEL = (
    f"https://huggingface.co/Qwen/Qwen3-0.6B-GGUF/resolve/main/{MODEL_NAME}",
    "sha256", "9465e63a22add5354d9bb4b99e90117043c7124007664907259bd16d043bb031",
)
UPSTREAM = (
    f"https://codeload.github.com/realmrhigh/among-us-llm/zip/{COMMIT}",
    "sha256", "2173364ab2862eae2d193f3e5355fbc24afebc7e7e6b446b07845076e7af395a",
)


def digest(path, algorithm):
    result = new(algorithm)
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(chunk)
    return result.hexdigest()


def acquire(path, release):
    url, algorithm, expected = release
    if path.is_file() and digest(path, algorithm) == expected:
        return path
    if path.is_file():
        raise ValueError(f"{path} failed verification. Move that file aside and run setup again.")
    temporary = path.with_suffix(path.suffix + ".part")
    print(f"Downloading {path.name}", flush=True)
    with urlopen(url, timeout=60) as source, temporary.open("wb") as target:
        shutil.copyfileobj(source, target, 1024 * 1024)
    if digest(temporary, algorithm) != expected:
        raise ValueError(f"Checksum failed for {path.name}.")
    temporary.replace(path)
    return path


def expand(package, folder, marker):
    if marker.is_file():
        return
    if package.name.endswith(".tar.gz"):
        with tarfile.open(package) as archive:
            archive.extractall(folder, filter="data")
    else:
        with ZipFile(package) as archive:
            archive.extractall(folder)
    if not marker.is_file():
        raise FileNotFoundError(f"{marker.name} is missing from {package.name}.")


def main():
    parser = ArgumentParser()
    parser.add_argument("--backend-only", action="store_true", help="Build and skip downloading inference and model files")
    args = parser.parse_args()
    if not (sys.platform == "win32" or sys.platform.startswith("linux")) or machine().lower() not in {"amd64", "x86_64"} or sys.maxsize < 2**32:
        raise SystemExit("Use x86-64 Windows or Linux and 64-bit Python 3.12+.")
    windows = sys.platform == "win32"
    WORK.mkdir(exist_ok=True)
    sdk = WORK / ("dotnet" if windows else "dotnet-linux")
    engine = WORK / "inference"
    dotnet = sdk / ("dotnet.exe" if windows else "dotnet")
    engine.mkdir(exist_ok=True)
    sdk_package = acquire(WORK / ("dotnet.zip" if windows else "dotnet-linux.tar.gz"), DOTNET if windows else DOTNET_LINUX)
    expand(sdk_package, sdk, dotnet)
    if not args.backend_only:
        llama_package = acquire(WORK / ("llama.zip" if windows else "llama-linux.tar.gz"), LLAMA if windows else LLAMA_LINUX)
        llama = engine / ("llama-server.exe" if windows else "llama-b13146/llama-server")
        expand(llama_package, engine, llama)
        acquire(engine / MODEL_NAME, MODEL)
    vendor = WORK / f"among-us-llm-{COMMIT}"
    vendored_zip = ROOT / "vendor" / "upstream.zip"
    package = acquire(vendored_zip if vendored_zip.exists() else WORK / "upstream.zip", UPSTREAM)
    csproj = vendor / "impostor" / "src" / "Impostor.Server" / "Impostor.Server.csproj"
    overlay = ROOT / "source" / "backend"
    stamp = vendor / ".joinmeplz-overlay"
    fingerprint = new("sha256")
    for component in sorted(overlay.iterdir()):
        if component.suffix in {".cs", ".py"} and component.is_file():
            fingerprint.update(component.name.encode())
            fingerprint.update(component.read_bytes())
    revision = fingerprint.hexdigest()
    if not stamp.is_file() or stamp.read_text() != revision:
        with ZipFile(package) as archive:
            archive.extractall(WORK)
        subprocess.run([sys.executable, overlay / "apply.py", vendor], check=True)
        stamp.write_text(revision)
    env = dict(os.environ, DOTNET_GENERATE_ASPNET_CERTIFICATE="false", DOTNET_CLI_TELEMETRY_OPTOUT="1")
    subprocess.run([dotnet, "build", csproj, "-c", "Release", "-o", WORK / ("server" if windows else "server-linux")], check=True, env=env)
    print("JoinMePlz backend is ready.")


if __name__ == "__main__":
    main()
