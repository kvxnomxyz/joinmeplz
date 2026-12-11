from dataclasses import asdict, dataclass, field
import json
from pathlib import Path
from uuid import uuid4

from brain import BotProfile

BUILTINS = {
    "Quiet observer": {"level": "Skilled", "persona": "Listen first. Speak only to share a concrete sighting or answer a question."},
    "Steady technician": {"level": "Rookie", "persona": "Focus on tasks and alarms. Keep updates short and calm."},
    "Patient detective": {"level": "Expert", "persona": "Compare routes and ask one question at a time. Avoid voting on guesses."},
    "Friendly crewmate": {"level": "Newbie", "persona": "Be kind, help with emergencies, and admit uncertainty."},
}


@dataclass
class Session:
    name: str
    profiles: list[BotProfile]
    id: str = field(default_factory=lambda: uuid4().hex)
    count: int = 10
    chat: list[dict] = field(default_factory=list)
    hints: dict[str, list[str]] = field(default_factory=dict)
    code: str = ""

    def add_chat(self, speaker, message):
        self.chat.append({"speaker": speaker, "message": message})
        del self.chat[:-100]


class SessionStore:
    def __init__(self, path: Path, legacy_profiles):
        self.path = path
        if not path.exists():
            self.sessions = [Session("My crew", legacy_profiles())]
            self.selected = self.sessions[0].id
            self.presets = {}
            return

        data = json.loads(path.read_text(encoding="utf-8"))
        self.sessions = [
            Session(**{**row, "profiles": [BotProfile(**bot) for bot in row["profiles"]]})
            for row in data["sessions"]
        ]
        self.selected = data["selected"]
        self.presets = data.get("presets", {})

    @property
    def current(self):
        return next((session for session in self.sessions if session.id == self.selected), self.sessions[0])

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".tmp")
        data = {"sessions": [asdict(session) for session in self.sessions],
                "selected": self.selected, "presets": self.presets}
        temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        temporary.replace(self.path)
