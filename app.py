from dataclasses import replace
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
import sys
from subprocess import SubprocessError
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parent))

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QApplication, QComboBox, QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget,
    QInputDialog, QMainWindow, QMessageBox, QPlainTextEdit, QPushButton, QSpinBox, QTabWidget, QVBoxLayout, QWidget,
)

from brain import BotProfile, LEVELS
from local_lobby import DATA, LocalLobby
from sessions import BUILTINS, Session, SessionStore


STORE = DATA / "profiles.json"
MAX_BOTS = 14
STYLE = """
QWidget { background: #111f23; color: #eef6ee; font: 14px 'Segoe UI'; }
QFrame[card="true"] { background: #192d31; border-radius: 16px; }
QFrame[card="true"] QLabel { background: transparent; }
QLabel[muted="true"] { color: #a9c5bf; }
QLabel#brand { font-size: 41px; font-weight: 750; color: #e7f7d8; }
QLabel[section="true"] { font-size: 18px; font-weight: 700; }
QLabel#status { color: #aee8c2; font-weight: 650; }
QPushButton, QLineEdit, QComboBox, QSpinBox, QListWidget, QPlainTextEdit {
    background: #102125; border: 1px solid #406260; border-radius: 8px; padding: 8px 10px;
}
QPushButton { background: #254443; font-weight: 600; }
QPushButton[primary="true"] { background: #b7edbd; color: #15291e; border-color: #b7edbd; }
QPushButton:hover { border-color: #c1e9be; }
QPushButton:disabled, QLineEdit:disabled { color: #819691; background: #223537; border-color: #304c4d; }
QListWidget::item { padding: 9px; border-radius: 6px; }
QListWidget::item:selected { background: #38625b; color: #f0fff2; }
QLineEdit:focus, QComboBox:focus, QPlainTextEdit:focus { border-color: #b7edbd; }
"""


def load_profiles(*, legacy=True):
    if legacy and STORE.exists():
        return [BotProfile(**row) for row in json.loads(STORE.read_text(encoding="utf-8"))]
    return [
        BotProfile("Pip", "Newbie", "Friendly and quick to volunteer. Admit when you are unsure."),
        BotProfile("Clover", "Skilled", "Observe routes carefully and keep a calm tone."),
        BotProfile("Miso", "Expert", "Ask short questions and compare players' accounts."),
    ]


def label(text, *, muted=False, section=False):
    item = QLabel(text)
    item.setProperty("muted", muted)
    item.setProperty("section", section)
    return item


def button(text, callback, *, primary=False):
    item = QPushButton(text)
    item.setProperty("primary", primary)
    item.clicked.connect(callback)
    return item


def card():
    frame = QFrame()
    frame.setProperty("card", True)
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(17, 15, 17, 15)
    layout.setSpacing(9)
    return frame, layout


class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.store = SessionStore(DATA / "sessions.json", load_profiles)
        self.session = self.store.current
        self.profiles = self.session.profiles
        self.lobby = LocalLobby()
        self.worker = ThreadPoolExecutor(max_workers=1)
        self.pending = None
        self.running = False
        self.setWindowTitle("JoinMePlz · Among Us")
        self.resize(1000, 830)
        self.setMinimumSize(780, 655)

        page = QWidget()
        self.setCentralWidget(page)
        outer = QVBoxLayout(page)
        outer.setContentsMargins(27, 21, 27, 22)
        outer.setSpacing(13)
        brand = QLabel("JoinMePlz")
        brand.setObjectName("brand")
        outer.addWidget(brand)
        session_row = QHBoxLayout()
        session_row.addWidget(label("Session", section=True))
        self.sessions = QComboBox()
        self.sessions.setAccessibleName("Current session")
        self.sessions.currentIndexChanged.connect(self.switch_session)
        session_row.addWidget(self.sessions, 1)
        self.new_session = button("New session", self.create_session)
        self.rename_session = button("Rename", self.rename_current_session)
        session_row.addWidget(self.new_session)
        session_row.addWidget(self.rename_session)
        self.delete_session = button("Delete", self.remove_current_session)
        session_row.addWidget(self.delete_session)
        outer.addLayout(session_row)

        server_card, server = card()
        header = QHBoxLayout()
        header.addWidget(label("Local lobby", section=True))
        header.addStretch()
        self.status = label("Offline")
        self.status.setObjectName("status")
        header.addWidget(self.status)
        server.addLayout(header)
        tools = QHBoxLayout()
        self.start = button("Start local server", self.start_lobby, primary=True)
        self.stop = button("Stop", self.stop_lobby)
        self.trust = button("Trust local HTTPS" if sys.platform == "win32" else "Export TLS certificate", self.trust_local)
        self.region = button("Open Among Us region" if sys.platform == "win32" else "Export game region", self.open_region)
        for item in (self.start, self.stop, self.trust, self.region):
            tools.addWidget(item)
        tools.addStretch()
        server.addLayout(tools)
        lobby_row = QHBoxLayout()
        self.code = QLineEdit()
        self.code.setPlaceholderText("Lobby code")
        self.code.setMaxLength(6)
        self.code.setText(self.session.code)
        self.code.editingFinished.connect(self.persist)
        self.code.setFixedWidth(127)
        self.count = QSpinBox()
        self.count.setRange(1, MAX_BOTS)
        self.count.setValue(self.session.count)
        self.count.editingFinished.connect(self.persist)
        self.count.setAccessibleName("Bots to add")
        self.count.setToolTip("Bots to add. The host counts toward the lobby limit.")
        self.join = button("Send crew", self.send_crew, primary=True)
        self.leave = button("Remove crew", self.remove_crew)
        lobby_row.addWidget(self.code)
        lobby_row.addWidget(label("Bots to add", muted=True))
        lobby_row.addWidget(self.count)
        lobby_row.addWidget(self.join)
        lobby_row.addWidget(self.leave)
        lobby_row.addStretch()
        self.activity = label("No model decisions yet", muted=True)
        lobby_row.addWidget(self.activity)
        server.addLayout(lobby_row)
        outer.addWidget(server_card)

        panes = QHBoxLayout()
        panes.setSpacing(13)
        roster_card, roster = card()
        roster_card.setFixedWidth(223)
        roster.addWidget(label("Your crew", section=True))
        self.crew = QListWidget()
        self.crew.currentRowChanged.connect(self.load_editor)
        roster.addWidget(self.crew, 1)
        roster_actions = QHBoxLayout()
        self.add = button("Add", self.add_profile)
        self.remove = button("Remove", self.remove_profile)
        roster_actions.addWidget(self.add)
        roster_actions.addWidget(self.remove)
        roster.addLayout(roster_actions)
        panes.addWidget(roster_card)

        editor_card, editor = card()
        editor.addWidget(label("Player profile", section=True))
        editor.addWidget(label("Name and smartness", muted=True))
        fields = QHBoxLayout()
        self.name = QLineEdit()
        self.name.setMaxLength(10)
        fields.addWidget(self.name, 1)
        self.level = QComboBox()
        for level, count in LEVELS.items():
            self.level.addItem(f"{level}  ·  {count:,} tokens", level)
        fields.addWidget(self.level)
        editor.addLayout(fields)
        editor.addWidget(label("Personality", muted=True))
        self.persona = QLineEdit()
        self.persona.setMaxLength(350)
        editor.addWidget(self.persona)
        presets = QHBoxLayout()
        presets.addWidget(button("Apply preset", self.apply_preset))
        presets.addWidget(button("Save preset", self.save_preset))
        presets.addStretch()
        self.thought = button("Queue thought", self.queue_thought)
        presets.addWidget(self.thought)
        editor.addLayout(presets)
        editor.addWidget(label("Context Clipboard", section=True))
        editor.addWidget(label("Private memory. You and this bot can both edit it.", muted=True))
        self.clipboard = QPlainTextEdit()
        self.clipboard.setMinimumHeight(78)
        self.clipboard.setPlaceholderText("Give this bot something to remember…")
        self.clipboard.textChanged.connect(self.memory_changed)
        self.memory_dirty = False
        self.syncing_memory = False
        editor.addWidget(self.clipboard, 1)
        details = QHBoxLayout()
        self.decision = label("Waiting for a game", muted=True)
        details.addWidget(self.decision, 1)
        self.save = button("Save profile", self.save_profile, primary=True)
        details.addWidget(self.save)
        editor.addLayout(details)
        chat_card, chat = card()
        chat.addWidget(label("Private session chat", section=True))
        self.chat_log = QPlainTextEdit()
        self.chat_log.setReadOnly(True)
        self.chat_log.setPlaceholderText("Start the local server to chat with a bot.")
        chat.addWidget(self.chat_log, 1)
        compose = QHBoxLayout()
        self.chat_to = QComboBox()
        self.chat_to.setAccessibleName("Bot to message")
        compose.addWidget(self.chat_to)
        self.chat_entry = QLineEdit()
        self.chat_entry.setMaxLength(500)
        self.chat_entry.setPlaceholderText("Message a bot…")
        self.chat_entry.returnPressed.connect(self.send_session_chat)
        compose.addWidget(self.chat_entry, 1)
        self.chat_send = button("Send", self.send_session_chat, primary=True)
        compose.addWidget(self.chat_send)
        chat.addLayout(compose)
        tabs = QTabWidget()
        tabs.addTab(editor_card, "Bot profile")
        tabs.addTab(chat_card, "Session chat")
        panes.addWidget(tabs, 1)
        outer.addLayout(panes, 1)
        self.message = label("Start the server, open its Among Us region, and create a private Classic lobby.", muted=True)
        self.message.setWordWrap(True)
        outer.addWidget(self.message)
        self.refresh_sessions()
        self.refresh_roster(0)
        self.render_chat()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.timer.start(250)
        self.update_actions()

    def persist(self):
        self.session.code = self.code.text().strip().upper()
        self.session.count = self.count.value()
        self.store.save()

    def refresh_sessions(self):
        self.sessions.blockSignals(True)
        self.sessions.clear()
        for session in self.store.sessions:
            self.sessions.addItem(session.name, session.id)
        self.sessions.setCurrentIndex(self.sessions.findData(self.session.id))
        self.sessions.blockSignals(False)

    def switch_session(self, index):
        identifier = self.sessions.itemData(index)
        if not identifier or identifier == self.session.id:
            return
        if not self.save_profile():
            self.refresh_sessions()
            return
        self.store.selected = identifier
        self.session = self.store.current
        self.profiles = self.session.profiles
        self.code.setText(self.session.code)
        self.count.setValue(self.session.count)
        self.refresh_roster(0)
        self.render_chat()
        self.persist()
        self.update_actions()

    def create_session(self):
        name, ok = QInputDialog.getText(self, "New session", "Session name")
        name = name.strip()[:50]
        if ok and name:
            session = Session(name, load_profiles(legacy=False))
            self.store.sessions.append(session)
            self.refresh_sessions()
            self.sessions.setCurrentIndex(self.sessions.findData(session.id))

    def rename_current_session(self):
        name, ok = QInputDialog.getText(self, "Rename session", "Session name", text=self.session.name)
        if ok and name.strip():
            self.session.name = name.strip()[:50]
            self.refresh_sessions()
            self.persist()

    def remove_current_session(self):
        if len(self.store.sessions) <= 1:
            return
        result = QMessageBox.question(self, "Delete session?",
            f"Delete {self.session.name} and its roster, private chat, and queued thoughts?")
        if result != QMessageBox.StandardButton.Yes:
            return
        self.store.sessions.remove(self.session)
        self.store.selected = self.store.sessions[0].id
        self.session = self.store.current
        self.profiles = self.session.profiles
        self.code.setText(self.session.code)
        self.count.setValue(self.session.count)
        self.refresh_sessions()
        self.refresh_roster(0)
        self.render_chat()
        self.persist()
        self.update_actions()

    def apply_preset(self):
        presets = {**BUILTINS, **self.store.presets}
        choice, ok = QInputDialog.getItem(self, "Bot presets", "Preset", list(presets), editable=False)
        if ok:
            self.persona.setText(presets[choice]["persona"])
            self.level.setCurrentIndex(self.level.findData(presets[choice]["level"]))
            self.save_profile()

    def save_preset(self):
        name, ok = QInputDialog.getText(self, "Save bot preset", "Preset name")
        name = name.strip()[:50]
        if ok and name:
            if name in BUILTINS:
                self.message.setText("Choose a different name for your preset.")
                return
            self.store.presets[name] = {"persona": self.persona.text().strip(), "level": self.level.currentData()}
            self.store.save()
            self.message.setText(f"Saved preset {name}.")

    def queue_thought(self):
        row = self.crew.currentRow()
        if row < 0:
            return
        name = self.profiles[row].name
        pending = self.session.hints.get(name.casefold(), [])
        cue, ok = QInputDialog.getMultiLineText(
            self, f"Thought for {name}", f"Private suggestion for the next game decision · {len(pending)} queued")
        cue = " ".join(cue.split())[:400]
        if ok and cue:
            if len(pending) >= 8:
                self.message.setText(f"{name} already has eight queued thoughts.")
                return
            if self.running and self.lobby.brain:
                self.lobby.brain.queue_hint(name, cue)
                self.session.hints = self.lobby.brain.pending_hints()
            else:
                self.session.hints.setdefault(name.casefold(), []).append(cue)
            self.store.save()
            self.message.setText(f"Queued a private thought for {name}.")

    def render_chat(self):
        self.chat_log.setPlainText("\n\n".join(f"{line['speaker']}  ·  {line['message']}" for line in self.session.chat))
        scroll = self.chat_log.verticalScrollBar()
        scroll.setValue(scroll.maximum())

    def send_session_chat(self):
        name = self.chat_to.currentText()
        text = self.chat_entry.text().strip()
        brain = self.lobby.brain
        if not self.running or self.pending or not name or not text or brain is None:
            return
        self.chat_entry.clear()
        self.session.add_chat("You", f"@{name} {text}")
        self.render_chat()
        self.store.save()
        history = self.session.chat.copy()

        def reply(message):
            self.session.add_chat(name, message)
            self.store.save()
            self.render_chat()
            self.message.setText(f"{name} replied in session chat.")

        self.schedule(lambda: brain.chat(name, history), reply, f"{name} is replying privately…")

    def set_memory(self, value):
        self.syncing_memory = True
        self.clipboard.setPlainText(value)
        self.syncing_memory = False
        self.memory_dirty = False

    def memory_changed(self):
        if not self.syncing_memory:
            self.memory_dirty = True

    def refresh_roster(self, row):
        target = self.chat_to.currentText()
        self.chat_to.clear()
        self.chat_to.addItems([profile.name for profile in self.profiles])
        if target:
            self.chat_to.setCurrentText(target)
        self.crew.clear()
        for profile in self.profiles:
            self.crew.addItem(f"{profile.name}  ·  {profile.level}")
        self.crew.setCurrentRow(row)

    def load_editor(self, row):
        if row < 0:
            return
        profile = self.profiles[row]
        self.name.setText(profile.name)
        self.level.setCurrentIndex(self.level.findData(profile.level))
        self.persona.setText(profile.persona)
        if self.lobby.brain is not None and self.running:
            memory, _ = self.lobby.brain.snapshot(profile.name)
        else:
            memory = profile.clipboard
        self.set_memory(memory)

    def save_profile(self):
        row = self.crew.currentRow()
        if row < 0:
            return False
        previous = self.profiles[row]
        name = self.name.text().strip()
        if not re.fullmatch(r"[A-Za-z0-9_]{1,10}", name) or any(
            item.name.casefold() == name.casefold() for i, item in enumerate(self.profiles) if i != row
        ):
            self.message.setText("Choose a unique name with up to 10 letters, numbers, or underscores.")
            return False
        memory = self.clipboard.toPlainText()[-32000:]
        if self.running and self.lobby.brain and not self.memory_dirty:
            memory, _ = self.lobby.brain.snapshot(previous.name)
        profile = BotProfile(name, self.level.currentData(), self.persona.text().strip(), memory)
        if name != previous.name:
            if previous.name.casefold() in self.session.hints:
                self.session.hints[name.casefold()] = self.session.hints.pop(previous.name.casefold())
            self.chat_to.setItemText(row, name)
        self.profiles[row] = profile
        if self.running and self.lobby.brain:
            self.lobby.brain.set_profile(replace(profile))
        self.memory_dirty = False
        self.persist()
        self.crew.item(row).setText(f"{name}  ·  {profile.level}")
        self.message.setText(f"Saved {name}’s profile.")
        return True

    def append_profile(self):
        existing = {p.name.casefold() for p in self.profiles}
        name = next(f"Bot{i}" for i in range(1, 21) if f"bot{i}" not in existing)
        self.profiles.append(BotProfile(name))

    def add_profile(self):
        self.append_profile()
        self.refresh_roster(len(self.profiles) - 1)
        self.persist()
        self.update_actions()

    def remove_profile(self):
        row = self.crew.currentRow()
        if row >= 0 and len(self.profiles) > 1:
            self.session.hints.pop(self.profiles[row].name.casefold(), None)
            del self.profiles[row]
            self.refresh_roster(max(0, row - 1))
            self.persist()
            self.update_actions()

    def schedule(self, operation, done, message):
        self.message.setText(message)
        self.pending = (self.worker.submit(operation), done)
        self.update_actions()

    def start_lobby(self):
        if self.save_profile():
            selected = self.crew.currentRow()
            while len(self.profiles) < self.count.value():
                self.append_profile()
            self.refresh_roster(selected)
            self.persist()
            self.schedule(lambda: self.lobby.start([replace(p) for p in self.profiles]),
                          self.started, "Loading Qwen3 and starting the localhost server…")

    def started(self, _):
        self.running = True
        self.lobby.brain.set_hints(self.session.hints)
        self.message.setText("Open the JoinMePlz Local region, create a private Classic lobby, then enter its code here.")

    def stop_lobby(self):
        self.commit_memory()
        self.schedule(self.lobby.stop, self.stopped, "Stopping local services…")

    def stopped(self, _):
        self.running = False
        self.lobby.brain = None
        self.message.setText("Local lobby stopped. Bot memories are saved.")

    def trust_local(self):
        if sys.platform != "win32":
            path, _ = QFileDialog.getSaveFileName(self, "Export TLS certificate", "JoinMePlz-local.crt", "Certificate (*.crt)")
            if path:
                try:
                    self.lobby.export_certificate(path)
                    self.message.setText("Certificate exported. See README for the Linux game setup.")
                except OSError as error:
                    self.message.setText(str(error))
            return
        answer = QMessageBox.question(self, "Trust JoinMePlz’s local certificate?",
            "Windows will add the certificate generated by this copy of JoinMePlz to your current user’s trusted roots. Among Us can then connect to its private HTTPS region.")
        if answer == QMessageBox.StandardButton.Yes:
            self.schedule(self.lobby.trust_certificate,
                          lambda _: self.message.setText("Local certificate trusted. Open the Among Us region next."),
                          "Waiting for Windows certificate confirmation…")

    def open_region(self):
        if sys.platform != "win32":
            path, _ = QFileDialog.getSaveFileName(self, "Export Among Us region", "regionInfo.json", "JSON files (*.json)")
            if path:
                try:
                    self.lobby.export_region(path)
                    self.message.setText("Region exported. See README for the Steam Proton path.")
                except OSError as error:
                    self.message.setText(str(error))
            return
        try:
            self.lobby.open_region()
            self.message.setText("In Among Us, select Online and Create Game in the JoinMePlz Local region.")
        except OSError as error:
            self.message.setText(str(error))

    def lobby_code(self):
        code = self.code.text().strip().upper()
        if not re.fullmatch(r"(?:[A-Z]{4}|[A-Z]{6})", code):
            self.message.setText("Enter the four- or six-letter code shown in your lobby.")
            return ""
        return code

    def send_crew(self):
        code = self.lobby_code()
        if code:
            count = self.count.value()
            self.schedule(lambda: self.lobby.control("join", {"code": code, "count": count}, True),
                          lambda result: self.message.setText(result.get("message", "Crew sent.")), "Connecting your crew…")

    def remove_crew(self):
        code = self.lobby_code()
        if code:
            self.schedule(lambda: self.lobby.control("leave", {"code": code}, True),
                          lambda result: self.message.setText(f"Removed {result['removed']} bots."), "Removing your crew…")

    def update_actions(self):
        ready = self.pending is None
        self.start.setEnabled(ready and not self.running)
        for widget in (self.sessions, self.new_session, self.rename_session):
            widget.setEnabled(ready and not self.running)
        self.delete_session.setEnabled(ready and not self.running and len(self.store.sessions) > 1)
        self.chat_send.setEnabled(ready and self.running)
        self.chat_entry.setEnabled(ready and self.running)
        for item in (self.stop, self.trust, self.region, self.code, self.join, self.leave):
            item.setEnabled(ready and self.running)
        self.count.setMaximum(len(self.profiles) if self.running else MAX_BOTS)
        self.count.setEnabled(ready)
        self.add.setEnabled(ready and not self.running and len(self.profiles) < MAX_BOTS)
        self.remove.setEnabled(ready and not self.running and len(self.profiles) > 1)
        self.name.setEnabled(ready and not self.running)
        self.save.setEnabled(ready)
        self.status.setText("Starting / working…" if not ready else ("Online · 127.0.0.1" if self.running else "Offline"))

    def commit_memory(self):
        brain = self.lobby.brain
        if brain is not None and self.running:
            changes = False
            for profile in self.profiles:
                memory, _ = brain.snapshot(profile.name)
                if memory != profile.clipboard:
                    profile.clipboard = memory
                    changes = True
            current_hints = brain.pending_hints()
            if changes or current_hints != self.session.hints:
                self.session.hints = current_hints
                self.persist()

    def poll(self):
        if self.pending is not None:
            future, done = self.pending
            if future.done():
                self.pending = None
                try:
                    done(future.result())
                except HTTPError as error:
                    try:
                        reason = json.loads(error.read()).get("message", str(error))
                    except (ValueError, AttributeError):
                        reason = str(error)
                    self.message.setText(reason)
                except (OSError, ValueError, RuntimeError, SubprocessError) as error:
                    self.message.setText(str(error))
                self.update_actions()
            return
        brain = self.lobby.brain
        row = self.crew.currentRow()
        if self.running and brain is not None and row >= 0:
            memory, latest = brain.snapshot(self.profiles[row].name)
            self.activity.setText(f"{brain.calls} AI decisions" + (f" · {brain.failures} failed" if brain.failures else ""))
            self.decision.setText(latest[:68] or "Waiting for a decision")
            if not self.memory_dirty and self.clipboard.toPlainText() != memory:
                self.set_memory(memory)
            self.commit_memory()

    def closeEvent(self, event):
        if self.pending is not None:
            self.message.setText("Wait for the current operation to finish before closing.")
            event.ignore()
            return
        self.commit_memory()
        self.persist()
        self.worker.shutdown()
        self.lobby.stop()
        super().closeEvent(event)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    window = Window()
    window.show()
    if len(sys.argv) == 3 and sys.argv[1] == "--snapshot":
        def snapshot():
            if not window.grab().save(sys.argv[2]):
                app.exit(1)
            else:
                app.quit()
        QTimer.singleShot(200, snapshot)
    sys.exit(app.exec())
