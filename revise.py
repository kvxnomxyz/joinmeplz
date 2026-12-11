from pathlib import Path


def apply_revision(server: Path, edit):
    def section(path, first, last, replacement):
        file = server / path
        content = file.read_text(encoding="utf-8-sig")
        if replacement in content:
            return
        start = content.index(first)
        stop = content.index(last, start)
        edit(path, content[start:stop], replacement)

    game = "Net/State/Game.cs"
    edit(game,
         "        public bool IsHostAuthoritive => Host != null && Host.Client.GameVersion.HasDisableServerAuthorityFlag;",
         """        public bool IsHostAuthoritive => Host != null &&
            (Host.Client.GameVersion.HasDisableServerAuthorityFlag ||
             (System.Environment.GetEnvironmentVariable("JOINMEPLZ_RETAIL_HOST") == "1" &&
              Host.Client is Impostor.Server.Net.Client { Connection: not Impostor.Server.LlmBots.BotConnection }));""")

    game_data = "Net/State/Game.Data.cs"
    edit(game_data,
         """                case InnerPlayerInfo playerInfo:
                {
                    if (!GameNet.GameData.AddPlayer(playerInfo))""",
         """                case InnerPlayerInfo playerInfo:
                {
                    if (GameNet.GameData.AddPlayer(playerInfo))
                    {
                        if (TryGetPlayer(playerInfo.ClientId, out var owner) &&
                            owner.Character is InnerPlayerControl control && control.PlayerId == playerInfo.PlayerId)
                        {
                            playerInfo.Controller = control;
                            control.PlayerInfo = playerInfo;
                        }
                    }
                    else""")
    edit(game_data,
         """                    if (GameState != GameStates.Started && GameState != GameStates.Starting)
                    {
                        GameNet.GameData.RemovePlayer(playerInfo.PlayerId);
                    }""",
         """                    if (GameState != GameStates.Started && GameState != GameStates.Starting &&
                        GameNet.GameData.GetPlayerById(playerInfo.PlayerId) == playerInfo)
                    {
                        GameNet.GameData.RemovePlayer(playerInfo.PlayerId);
                    }""")

    manager = "LlmBots/BotManager.cs"
    edit(manager, "            var added = 0;\n            var models", 
         "            var added = 0;\n            var spawnDeadline = DateTime.UtcNow.AddSeconds(24);\n            var models")
    edit(manager, """                var name = models != null ? models.Value.Names[i] : PickName(game);""",
         """                if (game.GameState != GameStates.NotStarted || DateTime.UtcNow >= spawnDeadline)
                {
                    break;
                }

                var name = models != null ? models.Value.Names[i] : PickName(game);""")
    section(manager, "                await client.JoinAsync(game.Code);", "            _logger.LogInformation(\"{Message}\", message);",
            """                var seated = false;
                try
                {
                    await client.JoinAsync(game.Code);
                    var expires = DateTime.UtcNow.AddSeconds(5);
                    while (game.GameState == GameStates.NotStarted && !agent.Finished &&
                           DateTime.UtcNow < expires && DateTime.UtcNow < spawnDeadline)
                    {
                        if (client.Game == game && client.MyInfo is { Disconnected: false } info &&
                            info.ClientId == client.ClientId && game.GameNet.GameData.GetPlayerById(info.PlayerId) == info)
                        {
                            seated = true;
                            added++;
                            break;
                        }

                        await Task.Delay(70, _cts.Token);
                    }
                }
                finally
                {
                    if (!seated)
                    {
                        lock (botList)
                        {
                            botList.Remove(bot);
                        }

                        bot.Cts.Cancel();
                        await client.LeaveAsync("Bot did not finish spawning");
                    }
                }

                if (!seated)
                {
                    break;
                }
            }

            var partial = added < count ? $" Requested {count}; lobby had {room} free seats." : string.Empty;
            var message = added == 0
                ? "No bot finished joining. Check that the host is still in the lobby." + partial
                : $"{added} bot{(added == 1 ? string.Empty : "s")} ready in {game.Code.Code}.{partial}";
""")

    gameplay = "LlmBots/BotAgent.Gameplay.cs"
    section(gameplay, "        private DateTime _nextJoinMePlzChoice;", "            if (_map == null)\n", """        private DateTime _nextJoinMePlzChoice;
        private Task<int>? _goalDecision;
        private Action<int>? _applyGoal;

        private void PlanGoal(InnerPlayerInfo info, IReadOnlyList<string> choices, DateTime now, Action<int> apply)
        {
            if (_env.Config.StrategyIntervalSeconds <= 0 ||
                Brain is not global::Impostor.Server.LlmBots.Brain.LlmBrain brain ||
                choices.Count < 2 || now < _nextJoinMePlzChoice)
            {
                apply(0);
                return;
            }

            _nextJoinMePlzChoice = now.AddSeconds(_env.Config.StrategyIntervalSeconds);
            _applyGoal = apply;
            _goalDecision = brain.ChooseGameplayAsync(Client.Name, _map!.RoomAt(_pos), info.IsImpostor ? "Impostor" : "Crewmate", choices).AsTask();
        }

        private async ValueTask ChooseNextActivityAsync(Game game, InnerPlayerControl me, InnerPlayerInfo info, NormalGameOptions options, DateTime now)
        {
            if (_goalDecision is { } pendingDecision)
            {
                if (!pendingDecision.IsCompleted)
                {
                    return;
                }

                var apply = _applyGoal;
                _goalDecision = null;
                _applyGoal = null;
                var choice = await pendingDecision;
                if (game.GameState == GameStates.Started && game.ActiveMeeting == null)
                {
                    apply?.Invoke(choice);
                }

                return;
            }

""")
    edit(gameplay, """                var choice = await ChooseJoinMePlzGoalAsync(info, labels, now);
                if (game.GameState == GameStates.Started && game.ActiveMeeting == null)
                    StartTask(candidates[choice], info);""",
         """                PlanGoal(info, labels, now, choice => StartTask(candidates[choice], info));""")
    section(gameplay, "            var destination = await ChooseJoinMePlzGoalAsync", "\n        }\n",
            """            PlanGoal(info, rooms.Select(r => "Walk to " + BotMap.DisplayName(r)).ToList(), now, choice =>
            {
                var room = rooms[choice];
                var destination = _map.RoomHub(room);
                GoTo(destination, $"walking to {BotMap.DisplayName(room)}", () =>
                {
                    _idleUntil = DateTime.UtcNow + Scaled(2 + (_rng.NextDouble() * 4));
                    return ValueTask.CompletedTask;
                });
            });""")
    edit(gameplay, """        private void StopMoving()
        {
            _mode = Mode.Idle;""",
         """        private void StopMoving()
        {
            _goalDecision = null;
            _applyGoal = null;
            _mode = Mode.Idle;""")
    edit(gameplay, """            _meeting = null;
            _emergenciesUsed = 0;""",
         """            _meeting = null;
            _duty = null;
            _goalDecision = null;
            _applyGoal = null;
            _emergenciesUsed = 0;""")

    repair = "LlmBots/BotAgent.Sabotage.cs"
    edit(gameplay, """            if (info.IsDead && info.IsImpostor)""",
         """            if (info.IsDead && _duty != null)
            {
                await FinishDutyAsync(game, now, "died");
            }

            if (info.IsDead && info.IsImpostor)""")
    section(gameplay, "                if (await TryReportBodyAsync(game, info, now))", "                if (!info.IsImpostor && await TryEmergencyAsync",
            """                if (!info.IsImpostor && await TrySabotageDutyAsync(game, now))
                {
                    await AdvanceAsync(dt, now, options);
                    return;
                }

                if (await TryReportBodyAsync(game, info, now))
                {
                    await AdvanceAsync(dt, now, options);
                    return;
                }

""")
    edit(repair, '                _log.LogInformation("Rushing to fix the {What} (console {Console})",', 
         """                StopMoving();
                _task = null;
                await EndVisualAsync();
                Memory.Note(now, sabotage.IsO2 ? "Heard the oxygen alarm" : "Heard the reactor alarm", null, 2);
                _log.LogInformation("Heard the {What} alarm, heading to console {Console}", """)
    section(repair, "            var candidates = Hub.AgentsOf(game.Code)", "            return null;\n        }",
            """            foreach (var (id, position) in SabotageConsoles(sabotage)
                         .OrderBy(console => _map.Nav.PathLength(_pos, console.Position)))
            {
                if (Hub.TryClaimConsole(game.Code, (int)sabotage.System, id, this))
                {
                    return new RepairDuty(sabotage.System, sabotage.IsO2, id, position, now);
                }
            }

""")

    ship = "Net/Inner/Objects/ShipStatus/InnerShipStatus.cs"
    edit(ship, """        public MapData Data { get; }""",
         """        private (SystemTypes System, DateTime SeenAt)? _alarm;

        internal (SystemTypes System, DateTime SeenAt)? RecentAlarm => _alarm;

        public MapData Data { get; }""")
    edit(ship, """                    value.Deserialize(messageReader, initialState);""",
         """                    value.Deserialize(messageReader, initialState);
                    if (_alarm?.System == type)
                    {
                        _alarm = null;
                    }""")
    section(ship, "                    // TODO: properly deserialize this RPC", "                    break;",
            """                    Rpc35UpdateSystem.Deserialize(reader, Game, out var system, out var caller, out _, out var action, out _);
                    // The activated system is public once the host relays its state. A validated activation
                    // also gives bots a short reaction window while that state is in transit.
                    if (system == SystemTypes.Sabotage && caller == sender.Character &&
                        sender.Character?.PlayerInfo is { IsImpostor: true, IsDead: false } &&
                        _systems.TryGetValue((SystemTypes)action, out var alarm) &&
                        alarm is ReactorSystemType or LifeSuppSystemType)
                    {
                        _alarm = ((SystemTypes)action, DateTime.UtcNow);
                    }

""")
    edit(repair, """            return null;
        }

        private async ValueTask<bool> TrySabotageDutyAsync""",
         """            if (ship.RecentAlarm is { } alarm && (DateTime.UtcNow - alarm.SeenAt).TotalSeconds < 3)
            {
                return new ActiveSabotage(alarm.System, alarm.System == SystemTypes.LifeSupp, 3);
            }

            return null;
        }

        private async ValueTask<bool> TrySabotageDutyAsync""")

    meeting = "LlmBots/BotAgent.Meeting.cs"
    perception = "LlmBots/BotAgent.Perception.cs"
    edit(perception, """                    case ChatWorldEvent chat:
                        Memory.Chat.Add""",
         """                    case ChatWorldEvent chat:
                        _chatRevision++;
                        if (chat.SenderId != me.PlayerId)
                        {
                            _peerChatRevision = _chatRevision;
                        }

                        Memory.Chat.Add""")
    edit(meeting, "        private MeetingRun? _meeting;", "        private long _chatRevision;\n        private long _peerChatRevision;\n        private MeetingRun? _meeting;")
    edit(meeting, """                var relevance = ReplyRelevance(game, info, run);
                run.ChatConsidered = Memory.Chat.Count;
                if (relevance == 2 || (relevance == 1 && _rng.NextDouble() < 0.5))""",
         """                var relevance = ReplyRelevance(info, run);
                run.ChatConsidered = _chatRevision;
                if (relevance == 2 || (relevance == 1 && (run.Spoken == 0 || _rng.NextDouble() < 0.65)))""")
    edit(meeting, """if (run.Vote != null && Memory.Chat.Count <= run.ChatSeenAtDecision)""",
         """if (run.Vote != null && _peerChatRevision <= run.ChatSeenAtDecision)""")
    edit(meeting, """if (run.Say.Count > 0 && !run.VoteCast && now >= run.NextSayAt && now < run.Deadline && run.Spoken < _env.Config.MaxLinesPerMeeting)""",
         """if (run.Say.Count > 0 && !run.FinalStarted && now >= run.NextSayAt && run.Spoken < _env.Config.MaxLinesPerMeeting &&
                (Hub == null || Hub.TryReserveMeetingChat(game.Code, meeting.NetId, now, TimeSpan.FromSeconds(2.5 * _env.Config.ChatPace))))""")
    edit(meeting, """                var ready = run.FinalDone || now >= run.VoteAt + TimeSpan.FromSeconds(4) || now >= run.Deadline - TimeSpan.FromSeconds(1);""",
         """                var ready = run.FinalDone || now >= run.Deadline - TimeSpan.FromSeconds(1);""")
    section(meeting, "            var opening = start", "            _meeting = new MeetingRun",
            """            var pace = Math.Max(0.1, _env.Config.ChatPace);
            var debateStarts = start + TimeSpan.FromSeconds(anim);
            var deadline = debateStarts + TimeSpan.FromSeconds(Math.Max(2, discussion + voting - 2));
            var rank = Hub?.AgentsOf(game.Code).Count(bot => bot.Client.ClientId < Client.ClientId) ?? 0;
            var openingDelay = Math.Min((2 + (_rng.NextDouble() * 1.5) + (rank * 1.4)) * pace, (discussion + voting) * 0.35);
            var opening = debateStarts + TimeSpan.FromSeconds(openingDelay);
            var voteAt = debateStarts + TimeSpan.FromSeconds(discussion + (voting * (0.72 + (_rng.NextDouble() * 0.16))));
            if (voteAt > deadline - TimeSpan.FromSeconds(1))
            {
                voteAt = deadline - TimeSpan.FromSeconds(1);
            }

            // Leave time for the shared local model to process the newest statements.
            var finalThink = voteAt - TimeSpan.FromSeconds(Math.Min(11, (discussion + voting) * 0.2));
            var reply = opening + TimeSpan.FromSeconds(2.5 * pace);

""")
    edit(meeting, """                Deadline = deadline,
                Cts =""",
         """                Deadline = deadline,
                ChatConsidered = _chatRevision - Memory.Chat.Count,
                Cts =""")
    edit(meeting, """            run.PendingStage = stage;""",
         """            run.PendingStage = stage;
            run.PendingChatRevision = _peerChatRevision;""")
    edit(meeting, """            foreach (var line in decision.Say)""",
         """            foreach (var line in stage == MeetingStage.FinalVote ? Array.Empty<string>() : decision.Say.Take(1))""")
    edit(meeting, """            run.ChatSeenAtDecision = Memory.Chat.Count;""",
         """            run.ChatSeenAtDecision = run.PendingChatRevision;""")
    edit(meeting, """                run.NextSayAt = now + TimeSpan.FromMilliseconds(400 + _rng.Next(1500));""",
         """                run.NextSayAt = now + TimeSpan.FromSeconds((1.1 + (_rng.NextDouble() * 1.3)) * _env.Config.ChatPace);""")
    edit(meeting, """            if (run.Vote == null && game.Options is NormalGameOptions voteOptions)""",
         """            if ((run.Vote == null || _peerChatRevision > run.ChatSeenAtDecision) && game.Options is NormalGameOptions voteOptions)""")
    section(meeting, "        /// <summary>\n        ///     Rates the chat lines", "        private static string CleanLine",
            """        private int ReplyRelevance(InnerPlayerInfo info, MeetingRun run)
        {
            var unseen = (int)Math.Min(_chatRevision - run.ChatConsidered, Memory.Chat.Count);
            var fresh = Memory.Chat.TakeLast(unseen).Where(line => line.SenderId != info.PlayerId).ToList();
            var name = System.Text.RegularExpressions.Regex.Escape(info.PlayerName);
            var color = System.Text.RegularExpressions.Regex.Escape(info.CurrentOutfit.Color.ToString());
            var addressed = fresh.Any(line => System.Text.RegularExpressions.Regex.IsMatch(
                line.Text, $@"\\b(?:{name}|{color})\\b", System.Text.RegularExpressions.RegexOptions.IgnoreCase));
            return addressed ? 2 : fresh.Count > 0 ? 1 : 0;
        }

""".replace(r"\\b", r"\b"))
    edit(meeting, """            public int ChatSeenAtDecision { get; set; }
    
            public int ChatConsidered { get; set; }""".replace("    \n","\n"),
         """            public long ChatSeenAtDecision { get; set; }

            public long ChatConsidered { get; set; }

            public long PendingChatRevision { get; set; }""")

    hub_path = "LlmBots/GameEventHub.cs"
    edit(hub_path, """        private readonly ILogger<GameEventHub> _logger;""",
         """        private readonly ILogger<GameEventHub> _logger;
        private readonly ConcurrentDictionary<int, (uint Meeting, DateTime Next)> _meetingChat = new();

        public bool TryReserveMeetingChat(GameCode code, uint meeting, DateTime now, TimeSpan gap)
        {
            var next = (meeting, now + gap);
            while (_meetingChat.TryGetValue(code.Value, out var previous))
            {
                if (previous.Meeting == meeting && now < previous.Next)
                {
                    return false;
                }

                if (_meetingChat.TryUpdate(code.Value, next, previous))
                {
                    return true;
                }
            }

            return _meetingChat.TryAdd(code.Value, next);
        }""")
    edit(hub_path, """                Dispatch(e.Game, snap => new ChatWorldEvent(DateTime.UtcNow, snap, info.PlayerId, e.Message));""",
         """                if (!info.IsDead)
                {
                    Dispatch(e.Game, snap => new ChatWorldEvent(DateTime.UtcNow, snap, info.PlayerId, e.Message));
                }""")

    prompt = "LlmBots/Brain/PromptBuilder.cs"
    edit(prompt, """Respond to recent chat directly. If the meeting reason""",
         """Read messages from every living player. When you reply, address the latest speaker or answer someone who mentioned you. Let others finish before voting. If the meeting reason""")
    edit(prompt, """_ => "YOUR TURN: voting closes soon. You may add one last short line. Give your FINAL vote.",""",
         """_ => "YOUR TURN: use the latest chat to give your FINAL vote. Set say to an empty list.",""")

    player_control = "Net/Inner/Objects/InnerPlayerControl.cs"
    edit(player_control, """                case RpcCalls.SetLevel:
                {
                    if (!await ValidateOwnership(call, sender) ||""",
         """                case RpcCalls.SetLevel:
                {
                    if ((!(Game.IsHostAuthoritive && sender.IsHost) && !await ValidateOwnership(call, sender)) ||""")
    edit(player_control, """            if (Game.GameState == GameStates.Started &&
                await sender.Client.ReportCheatAsync(RpcCalls.SetLevel,""",
         """            if (Game.GameState == GameStates.Started && !(Game.IsHostAuthoritive && sender.IsHost) &&
                await sender.Client.ReportCheatAsync(RpcCalls.SetLevel,""")

    edit("Net/State/Game.State.cs",
         """                    await DespawnPlayerInfoAsync(playerInfo);
                }
            }

            return true;""",
         """                    if (playerInfo.OwnerId == ServerOwned)
                    {
                        await DespawnPlayerInfoAsync(playerInfo);
                    }
                    else
                    {
                        GameNet.GameData.RemovePlayer(playerInfo.PlayerId);
                    }
                }
            }

            return true;""")
