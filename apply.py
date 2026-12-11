from pathlib import Path
import sys

server = Path(sys.argv[1]) / "impostor/src/Impostor.Server"
overlay = Path(__file__).resolve().parent

def edit(relative, old, new):
    file = server / relative
    text = file.read_text(encoding="utf-8-sig")
    if new in text:
        return
    if text.count(old) != 1:
        raise RuntimeError(f"Pinned backend did not match {relative}")
    file.write_text(text.replace(old, new, 1), encoding="utf-8")

for source, target in (
    ("JoinMePlzPolicy.cs", "LlmBots/Brain/JoinMePlzPolicy.cs"),
    ("JoinMePlzCertificate.cs", "JoinMePlzCertificate.cs"),
):
    (server / target).write_bytes((overlay / source).read_bytes())

edit("LlmBots/Brain/LlmBrain.cs", "internal sealed class LlmBrain", "internal sealed partial class LlmBrain")
edit("LlmBots/BotManager.cs", "return pool[_rng.Next(pool.Count)];", "return pool[0];")
edit("LlmBots/Brain/PromptBuilder.cs",
     " Players marked [HUMAN] are real people typing slowly: take what they say seriously and answer them first.",
     " Respond to recent chat directly.")
edit("LlmBots/Brain/PromptBuilder.cs",
     '{(p.IsHuman ? " [HUMAN]" : string.Empty)}',
     '{string.Empty /* omit server-only participant types */}')
edit("LlmBots/BotAgent.Gameplay.cs",
     "        private async ValueTask ChooseNextActivityAsync",
     """        private DateTime _nextJoinMePlzChoice;

        private async ValueTask<int> ChooseJoinMePlzGoalAsync(InnerPlayerInfo info, IReadOnlyList<string> choices, DateTime now)
        {
            if (_env.Config.StrategyIntervalSeconds <= 0 || Brain is not global::Impostor.Server.LlmBots.Brain.LlmBrain brain || choices.Count < 2 || now < _nextJoinMePlzChoice)
                return 0;
            _nextJoinMePlzChoice = now.AddSeconds(_env.Config.StrategyIntervalSeconds);
            return await brain.ChooseGameplayAsync(Client.Name, _map!.RoomAt(_pos), info.IsImpostor ? "Impostor" : "Crewmate", choices);
        }

        private async ValueTask ChooseNextActivityAsync""")
edit("LlmBots/BotAgent.Gameplay.cs",
     """                var chosen = pending
                    .Select(t => (Task: t, Cost: TaskCost(t) * (0.7 + (_rng.NextDouble() * 0.6))))
                    .OrderBy(x => x.Cost)
                    .First().Task;
                StartTask(chosen, info);""",
     """                var candidates = pending.OrderBy(TaskCost).Take(4).ToList();
                var labels = candidates.Select(t => $"Work on assigned {(info.IsImpostor ? "cover" : "crew")} task {t.Task!.Id}, distance {TaskCost(t):0.#}").ToList();
                var choice = await ChooseJoinMePlzGoalAsync(info, labels, now);
                if (game.GameState == GameStates.Started && game.ActiveMeeting == null)
                    StartTask(candidates[choice], info);""")
edit("LlmBots/BotAgent.Gameplay.cs",
     """            // Nothing left to do: hang around somewhere.
            var rooms = _map.Rooms.ToList();
            var room = rooms[_rng.Next(rooms.Count)];""",
     """            // Offer known map destinations, without hidden player positions.
            var rooms = _map.Rooms.OrderBy(_ => _rng.Next()).Take(4).ToList();
            if (rooms.Count == 0) return;
            var destination = await ChooseJoinMePlzGoalAsync(info, rooms.Select(r => "Walk to " + BotMap.DisplayName(r)).ToList(), now);
            if (game.GameState != GameStates.Started || game.ActiveMeeting != null) return;
            var room = rooms[destination];""")
edit("LlmBots/BotAgent.Gameplay.cs",
     " && game.GameNet.GameData.GetPlayerById(s.PlayerId) is { IsDead: false }",
     " /* pursue only what this bot knows */")
edit("LlmBots/LlmBotsEndpoints.cs",
     'endpoints.MapMethods("/llmbots/join", new[] { "GET", "POST" },',
     'endpoints.MapPost("/llmbots/join",')
edit("LlmBots/LlmBotsEndpoints.cs",
     'endpoints.MapMethods("/llmbots/leave", new[] { "GET", "POST" },',
     'endpoints.MapPost("/llmbots/leave",')
edit("LlmBots/LlmBotsEndpoints.cs",
     """                return true;
            }

            token ??= http.Request.Query["token"].ToString();
            return !string.IsNullOrEmpty(config.ControlToken) && string.Equals(token, config.ControlToken, StringComparison.Ordinal);""",
     """                return !string.IsNullOrEmpty(config.ControlToken) &&
                    string.Equals(http.Request.Headers["X-JoinMePlz-Token"].ToString(), config.ControlToken, StringComparison.Ordinal);
            }

            return false;""")
edit("Net/Manager/CompatibilityManager.cs",
     "            new GameVersion(2026, 7, 16), // 18.0   (2026-08-18, build 7238, mobile only)",
     """            new GameVersion(2026, 7, 16), // 18.0   (2026-08-18, build 7238, mobile only)
            // Published version IDs from Impostor 19.x compatibility table.
            new GameVersion(2026, 7, 20), // 19.0 (PC)
            new GameVersion(2026, 7, 21), // 19.0 (mobile)
            new GameVersion(2026, 8, 17), // 19.1 (PC)
            new GameVersion(2026, 9, 11), // 19.0.1/19.1 (mobile)""")
edit("Program.cs", """        private static int Main(string[] args)
        {
            Log.Logger""",
     """        private static int Main(string[] args)
        {
            if (args.Length == 2 && args[0] == "--joinmeplz-make-tls")
            {
                try { JoinMePlzCertificate.Create(args[1]); return 0; }
                catch (Exception error) { Console.Error.WriteLine(error.Message); return 1; }
            }

            Log.Logger""")
edit("Program.cs",
     "                        serverOptions.Listen(IPAddress.Parse(httpConfig.ListenIp), httpConfig.ListenPort);",
     """                        serverOptions.Listen(IPAddress.Parse(httpConfig.ListenIp), httpConfig.ListenPort);
                        var pfx = Environment.GetEnvironmentVariable("JOINMEPLZ_TLS_PFX");
                        if (!string.IsNullOrEmpty(pfx))
                        {
                            var password = File.ReadAllText(Path.Combine(Path.GetDirectoryName(pfx)!, "certificate-password.txt")).Trim();
                            serverOptions.Listen(IPAddress.Loopback, 22024, listener => listener.UseHttps(pfx, password));
                        }""")

edit("LlmBots/LlmBotsConfig.cs",
     '''        public string[] BotNames { get; set; } =
        {
            "Ada", "Bolt", "Cleo", "Dax", "Echo", "Fable", "Gizmo", "Hex", "Iris", "Juno", "Kilo", "Luna",
        };''',
     "        public string[] BotNames { get; set; } = Array.Empty<string>();")

import importlib.util

spec = importlib.util.spec_from_file_location("joinmeplz_revision", overlay / "revise.py")
revision = importlib.util.module_from_spec(spec)
spec.loader.exec_module(revision)
revision.apply_revision(server, edit)

(server / "LlmBots" / "JoinMePlzInteractions.cs").write_bytes((overlay / "JoinMePlzInteractions.cs").read_bytes())
spec = importlib.util.spec_from_file_location("joinmeplz_interactions", overlay / "interactions.py")
interactions = importlib.util.module_from_spec(spec)
spec.loader.exec_module(interactions)
interactions.apply_interactions(server, edit)
