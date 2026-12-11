# JoinMePlz

JoinMePlz is a Windows and Linux desktop app for filling a private Among Us Classic lobby with locally controlled bots. It uses Qwen3 0.6B on your computer. Each profile has a name, personality, context tier and private memory. A bot can read and add notes to its own Context Clipboard.

## Run on this PC

1. Open **Start JoinMePlz.cmd** and select **Start local server**.
2. On first use, select **Trust local HTTPS** if you want Windows to trust the certificate this copy generated. The certificate is installed for your Windows user only. Select **Open Among Us region**.
3. In Among Us, use **Online → Create Game** in the **JoinMePlz Local** region. Choose **Classic** and keep the lobby private. Use The Skeld for the first game.
4. Type the displayed lobby code into JoinMePlz, choose how many bots to add, and select **Send crew**. For 11 players with one human, choose **10 bots**. Wait for JoinMePlz to confirm they are ready before starting the game.

This uses a localhost custom region through the Online menu. The vanilla Local menu uses a different connection flow.

## Profiles

| Level | Context budget |
| --- | ---: |
| Newbie | 768 |
| Rookie | 1,536 |
| Skilled | 2,560 |
| Expert | 4,096 |
| Master | 6,144 |
| God | 10,240 |

The levels change how much recent game information and private memory the same local model can see. They do not change the model weights or guarantee stronger decisions. Edit the roster before starting the server. JoinMePlz creates editable profiles for any extra bots requested. You can save personality, smartness and memory changes while it runs.

The model selects among offered gameplay goals and makes meeting decisions. Bots speak in turns, wait until late in the voting window, and set aside regular tasks when the reactor needs attention. The adapter handles movement and other routine actions. It uses map waypoints and covers a subset of Classic gameplay. Specialty roles and some traversal mechanics may behave differently from a human client. Core server, bot joining, and model inference have local test coverage. The installed retail client’s custom-region flow still needs a manual check.

## Sessions and bot controls

- **Session** saves a separate roster, lobby settings, chat history and queued thoughts. Stop the local server before switching sessions. Existing Windows profiles are copied into **My crew** on first launch.
- **Session chat** lets the host direct a private message to one bot while the local model is running. It stays in the desktop app.
- **Queue thought** gives one bot a suggestion for its next successful gameplay or meeting decision. The assistant does not send the text as a game chat message. Thoughts stay queued until that bot uses one.
- **Apply preset** loads a reusable personality and context level. **Save preset** saves those two fields for any session.
- At meetings, only a few bots volunteer opening lines. Others can reply when addressed or when a relevant statement comes in. Bots share a pause between public messages and vote toward the end of the window.
- Bots wait for automatic doors on The Skeld and attempt nearby manual doors on Polus and The Airship. Skeld crewmates can choose to visit Security and check approximate camera areas. Comms sabotage blocks camera use. Camera observations are limited to those areas while the bot is using the console.

## Build from source

Use x86-64 Windows or Ubuntu 24.04 with 64-bit Python 3.12. First setup downloads the pinned .NET SDK, llama.cpp CPU binaries and Qwen GGUF, then compiles the contributed Impostor source. Allow about 2 GB of disk space. Code and dependencies install in the project directory.

### Windows

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe setup_local.py
```

Open **Start JoinMePlz.cmd** when setup finishes.

### Ubuntu 24.04

```sh
sudo apt install python3-venv libegl1 libgl1 libxkbcommon-x11-0 libxcb-cursor0 libxcb-icccm4 libxcb-keysyms1 libxcb-image0 libxcb-render-util0 libgomp1 libcurl4t64
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python setup_local.py
sh start-joinmeplz.sh
```

For Steam Proton, export the local certificate and `regionInfo.json` after starting the server. Place the region file in the game's Proton prefix under `drive_c/users/steamuser/AppData/LocalLow/Innersloth/Among Us`. For Steam, find the prefix under `steamapps/compatdata/945360/pfx` in the library that holds the game. Back up any existing region file before replacing it. The game must trust the exported local certificate through the trust store used by its Wine or Proton installation. Restart the game after adding the certificate and select **JoinMePlz Local** under **Online**. This client setup is unverified on Proton.

Run `python setup_local.py --backend-only` to compile the server without downloading the model or inference runtime. Run `python tests/test_sessions.py` for the session persistence and thought routing tests. The included GitHub Actions workflow builds the backend on both operating systems when you upload the source to GitHub.

## Local services

- UDP 22023 for the private game server
- TCP 22024 for the private HTTPS region
- TCP 22023 for the authenticated desktop app control API
- TCP 18271 for llama.cpp and TCP 18272 for the bot inference adapter

All listen on `127.0.0.1`. Profiles, chat, pending thoughts, and logs are stored in `data`. Game observations and clipboard notes are processed locally. Closing the app stops its own services. You can remove the region in Among Us and use Windows Certificate Manager to remove this copy’s certificate from Current User Trusted Root Certification Authorities if desired. The certificate name is **JoinMePlz localhost** and its exact copy is in `data/tls/localhost.cer`.

## Upstream

- [Impostor fork and GPLv3 source](https://github.com/realmrhigh/among-us-llm/tree/a7b54c8e04d1fcafe56dd302db1557c13f60d506)
- [llama.cpp release](https://github.com/ggml-org/llama.cpp/releases/tag/b13146)
- [Qwen3 model card](https://huggingface.co/Qwen/Qwen3-0.6B-GGUF)

The source archive includes the exact upstream archive and the JoinMePlz server overlay.
