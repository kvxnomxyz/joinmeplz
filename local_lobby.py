from __future__ import annotations

import json
import os
from pathlib import Path
import secrets
import subprocess
from ssl import DER_cert_to_PEM_cert
import sys
import time
from urllib.parse import urlencode

from brain import Brain, BrainServer, local_json

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "work"
DATA = ROOT / "data"
HTTP = "http://127.0.0.1:22023"
MODEL_API = "http://127.0.0.1:18271"
MODEL_ALIAS = "joinmeplz-local"
CONTROL_HEADER = "X-JoinMePlz-Token"


class LocalLobby:
    def __init__(self):
        windows = sys.platform == "win32"
        self.dotnet = TOOLS / ("dotnet/dotnet.exe" if windows else "dotnet-linux/dotnet")
        self.server = TOOLS / ("server" if windows else "server-linux") / "Impostor.Server.dll"
        self.llama = TOOLS / "inference" / ("llama-server.exe" if windows else "llama-b13146/llama-server")
        self.model = TOOLS / "inference" / "Qwen3-0.6B-Q8_0.gguf"
        self.tls = DATA / "tls"
        self.children = []
        self.gateway = None
        self.brain = None
        self.token = ""

    def process(self, args, log, env=None, cwd=None):
        with log.open("ab") as output:
            child = subprocess.Popen([str(x) for x in args], cwd=cwd or DATA, env=env,
                                     stdout=output, stderr=subprocess.STDOUT,
                                     creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self.children.append(child)
        return child

    def start(self, profiles):
        for file in (self.dotnet, self.server, self.llama, self.model):
            if not file.is_file():
                raise FileNotFoundError(f"Missing local component: {file.name}. Run the setup instructions.")
        DATA.mkdir(parents=True, exist_ok=True)
        self.tls.mkdir(exist_ok=True)
        pfx = self.tls / "localhost.pfx"
        if not pfx.is_file():
            subprocess.run([self.dotnet, self.server, "--joinmeplz-make-tls", self.tls], cwd=DATA,
                           check=True, timeout=15, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self.token = secrets.token_urlsafe(27)
        model_env = os.environ.copy()
        if sys.platform != "win32":
            existing = model_env.get("LD_LIBRARY_PATH")
            model_env["LD_LIBRARY_PATH"] = str(self.llama.parent) + (os.pathsep + existing if existing else "")
        model = self.process([self.llama, "-m", self.model, "--host", "127.0.0.1", "--port", "18271",
                              "-c", "32768", "-t", "4", "-ngl", "0", "--parallel", "2",
                              "--alias", MODEL_ALIAS, "--offline", "--reasoning", "off"], DATA / "model.log", env=model_env, cwd=self.llama.parent)
        try:
            self.wait_for(MODEL_API + "/health", model, 45)
            self.brain = Brain(MODEL_API, MODEL_ALIAS, profiles)
            self.gateway = BrainServer(self.brain, self.token)
            self.gateway.start()
            config = {
                "Server": {"PublicIp": "127.0.0.1", "PublicPort": 22023, "ListenIp": "127.0.0.1", "ListenPort": 22023},
                "HttpServer": {"Enabled": True, "ListenIp": "127.0.0.1", "ListenPort": 22023},
                "AntiCheat": {"Enabled": True},
                "Compatibility": {"AllowFutureGameVersions": False, "AllowHostAuthority": False, "AllowVersionMixing": False},
                "LlmBots": {"Enabled": True, "BrainMode": "Llm", "OpenRouterBaseUrl": "http://127.0.0.1:18272/v1",
                            "ApiKeyVariable": "JOINMEPLZ_MODEL_TOKEN", "ControlToken": self.token,
                            "Models": ["joinmeplz:free"], "AllowPaidModels": False,
                            "BotNames": [b.name for b in profiles], "MaxBots": len(profiles),
                            "NameBotsAfterModels": False, "ChatCommands": False, "WriteTranscripts": False,
                            "StrategyIntervalSeconds": 28, "RequestTimeoutSeconds": 20, "MaxRequestsPerMinute": 36,
                            "TimeScale": 0.82, "ChatPace": 2.2, "MaxLinesPerMeeting": 2}
            }
            now = DATA / "server"
            now.mkdir(exist_ok=True)
            # Pass the control token through process environment, rather than a saved configuration file.
            config["LlmBots"].pop("ControlToken")
            (now / "config.json").write_text(json.dumps(config, indent=2), encoding="utf-8")
            env = dict(os.environ, JOINMEPLZ_MODEL_TOKEN=self.token, JOINMEPLZ_TLS_PFX=str(pfx),
                       JOINMEPLZ_RETAIL_HOST="1",
                       IMPOSTOR_LlmBots__ControlToken=self.token, DOTNET_CLI_TELEMETRY_OPTOUT="1",
                       DOTNET_GENERATE_ASPNET_CERTIFICATE="false")
            server = self.process([self.dotnet, self.server], DATA / "server.log", env, now)
            self.wait_for(HTTP + "/llmbots/status", server, 25, {CONTROL_HEADER: self.token})
        except Exception:
            self.stop()
            raise

    @staticmethod
    def wait_for(url, child, seconds, headers=None):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            if child.poll() is not None:
                raise RuntimeError(f"A local service exited ({child.returncode}). See JoinMePlz/data logs.")
            try:
                local_json(url, headers=headers, timeout=1)
                return
            except (OSError, ValueError):
                time.sleep(0.35)
        raise TimeoutError("The local service did not become ready. See JoinMePlz/data logs.")

    def control(self, path, values=None, write=False):
        suffix = "?" + urlencode(values) if values else ""
        return local_json(HTTP + "/llmbots/" + path + suffix, {} if write else None,
                          {CONTROL_HEADER: self.token}, timeout=33 if write else 1)

    def stop(self):
        for item in reversed(self.children):
            if item.poll() is None:
                item.terminate()
                try:
                    item.wait(timeout=4)
                except subprocess.TimeoutExpired:
                    item.kill()
                    item.wait(timeout=4)
        self.children.clear()
        if self.gateway is not None:
            self.gateway.shutdown()
            self.gateway.server_close()
            self.gateway = None

    def trust_certificate(self):
        public = self.tls / "localhost.cer"
        if not public.is_file():
            raise FileNotFoundError("Start the local lobby first to generate its certificate.")
        subprocess.run(["certutil.exe", "-user", "-addstore", "Root", str(public)],
                       cwd=DATA, check=True, timeout=120)

    @staticmethod
    def open_region():
        query = urlencode({"servername": "JoinMePlz Local", "serverport": 22024,
                           "serverip": "https://127.0.0.1", "usedtls": "false"})
        uri = "amongus://init?" + query
        if sys.platform == "win32":
            os.startfile(uri)
        else:
            subprocess.run(["xdg-open", uri], check=True, timeout=8)

    def export_certificate(self, destination):
        pem = DER_cert_to_PEM_cert((self.tls / "localhost.cer").read_bytes())
        Path(destination).write_text(pem, encoding="ascii")

    @staticmethod
    def export_region(destination):
        region = {"$type": "StaticHttpRegionInfo, Assembly-CSharp", "Name": "JoinMePlz Local",
                  "PingServer": "127.0.0.1", "TranslateName": 1003,
                  "Servers": [{"Name": "http-1", "Ip": "https://127.0.0.1", "Port": 22024, "UseDtls": False}]}
        Path(destination).write_text(json.dumps({"CurrentRegionIdx": 3, "Regions": [region]}, indent=2), encoding="utf-8")
