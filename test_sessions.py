from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import sys
import json

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "source"))
from brain import BotProfile, Brain
from sessions import Session, SessionStore


class SessionsTest(unittest.TestCase):
    def test_existing_roster_and_two_sessions_round_trip(self):
        with tempfile.TemporaryDirectory() as test_dir:
            path = Path(test_dir) / "sessions.json"
            store = SessionStore(path, lambda: [BotProfile("Pip", clipboard="private A")])
            alpha = store.current
            alpha.count = 10
            alpha.add_chat("Pip", "session A")
            alpha.hints["pip"] = ["check on Clover"]
            beta = Session("Second crew", [BotProfile("Pip", clipboard="private B")])
            store.sessions.append(beta)
            store.selected = beta.id
            store.presets["Night shift"] = {"level": "Skilled", "persona": "Patient"}
            store.save()
            reloaded = SessionStore(path, lambda: self.fail("existing sessions should load"))
            self.assertEqual(reloaded.current.profiles[0].clipboard, "private B")
            self.assertEqual(reloaded.current.chat, [])
            self.assertEqual(reloaded.presets["Night shift"]["level"], "Skilled")
            reloaded.selected = alpha.id
            self.assertEqual(reloaded.current.chat[0]["message"], "session A")
            self.assertEqual(reloaded.current.hints, {"pip": ["check on Clover"]})
            self.assertEqual(reloaded.current.count, 10)

    def test_chat_does_not_consume_a_game_thought(self):
        brain = Brain("http://127.0.0.1:18271", "local", [BotProfile("Pip"), BotProfile("Clover")])
        brain.queue_hint("Pip", "check Security after tasks")
        observations = []
        def model(url, payload, **_):
            if url.endswith("/tokenize"):
                return {"tokens": payload["content"].split()}
            system, user = payload["messages"]
            observations.append(user["content"])
            decision = {"reply": "ready"} if "private JoinMePlz session chat" in system["content"] else {"choice": 1}
            return {"choices": [{"message": {"content": json.dumps(decision)}}]}
        def game(bot):
            return {"messages": [{"role": "user", "content": f"YOU ARE: {bot} (player)"}]}
        with patch("brain.local_json", side_effect=model):
            self.assertEqual(brain.chat("Pip", [{"speaker": "You", "message": "Ready?"}]), "ready")
            brain.generate(game("Clover"))
            brain.generate(game("Pip"))
            brain.generate(game("Pip"))
        self.assertNotIn("check Security", observations[0])
        self.assertNotIn("check Security", observations[1])
        self.assertIn("check Security", observations[2])
        self.assertNotIn("check Security", observations[3])
        self.assertEqual(brain.pending_hints(), {})


if __name__ == "__main__":
    unittest.main()
