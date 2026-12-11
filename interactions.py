def apply_interactions(server, edit):
    ship = "Net/Inner/Objects/ShipStatus/InnerShipStatus.cs"
    edit(ship,
         """        internal override ValueTask OnSpawnAsync()
        {
            for (var i = 0; i < Doors.Count; i++)
            {
                Doors.Add(i, false);
            }

            AddSystems(_systems);
            _systems.Add(SystemTypes.Sabotage, new SabotageSystemType(_systems.Values.OfType<IActivatable>().ToArray()));

            return base.OnSpawnAsync();
        }""",
         """        private void EnsureSystems()
        {
            if (_systems.Count != 0)
            {
                return;
            }

            foreach (var id in Data.Doors.Keys)
            {
                Doors.Add(id, true);
            }

            AddSystems(_systems);
            _systems.Add(SystemTypes.Sabotage, new SabotageSystemType(_systems.Values.OfType<IActivatable>().ToArray()));
        }

        internal override ValueTask OnSpawnAsync()
        {
            EnsureSystems();
            return base.OnSpawnAsync();
        }""")
    edit(ship, """            while (reader.Position < reader.Length)""",
         """            EnsureSystems();
            while (reader.Position < reader.Length)""")
    gameplay = "LlmBots/BotAgent.Gameplay.cs"
    edit(gameplay, """                    if (distance <= budget)
                    {
                        _pos = target;""",
         """                    var step = distance <= budget ? target : _pos + (Vector2.Normalize(target - _pos) * budget);
                    if (await WaitAtDoorAsync(step, now))
                    {
                        break;
                    }

                    if (distance <= budget)
                    {
                        _pos = target;""")
    edit(gameplay, """            _path.Clear();
            _path.AddRange""",
         """            _waitingDoor = null;
            _path.Clear();
            _path.AddRange""")
    edit(gameplay, """                await MeetingTickAsync(game, me, info, options, meeting, now);""",
         """                await StopCameraAsync(game);
                await MeetingTickAsync(game, me, info, options, meeting, now);""")
    edit(gameplay, """            if (info.IsDead && _duty != null)""",
         """            if (info.IsDead)
            {
                await StopCameraAsync(game);
            }

            if (info.IsDead && _duty != null)""")
    edit(gameplay, """                if (!info.IsImpostor && await TrySabotageDutyAsync(game, now))
                {
                    await AdvanceAsync""",
         """                if (!info.IsImpostor && await TrySabotageDutyAsync(game, now))
                {
                    await StopCameraAsync(game);
                    await AdvanceAsync""")
    edit(gameplay, """                if (!info.IsImpostor && await TryEmergencyAsync(game, info, options, now))""",
         """                if (await TickCameraAsync(game, info, now))
                {
                    return;
                }

                if (!info.IsImpostor && await TryEmergencyAsync(game, info, options, now))""")
    edit(gameplay, """            var pending = info.Tasks.Where""",
         """            var canCheckCameras = CanPlanCameraVisit(game, info, now);
            if (canCheckCameras && Brain is not global::Impostor.Server.LlmBots.Brain.LlmBrain &&
                _rng.NextDouble() < 0.4)
            {
                StartCameraVisit(game, info, now);
                return;
            }

            var pending = info.Tasks.Where""")
    edit(gameplay, """                PlanGoal(info, labels, now, choice => StartTask(candidates[choice], info));""",
         """                if (canCheckCameras)
                {
                    labels.Add("Walk to Security and check the cameras");
                }

                PlanGoal(info, labels, now, choice =>
                {
                    if (choice == candidates.Count)
                        StartCameraVisit(game, info, DateTime.UtcNow);
                    else
                        StartTask(candidates[choice], info);
                });""")
    edit(gameplay, """            PlanGoal(info, rooms.Select(r => "Walk to " + BotMap.DisplayName(r)).ToList(), now, choice =>
            {
                var room = rooms[choice];""",
         """            var goals = rooms.Select(r => "Walk to " + BotMap.DisplayName(r)).ToList();
            if (canCheckCameras)
            {
                goals.Add("Walk to Security and check the cameras");
            }

            PlanGoal(info, goals, now, choice =>
            {
                if (choice == rooms.Count)
                {
                    StartCameraVisit(game, info, DateTime.UtcNow);
                    return;
                }

                var room = rooms[choice];""")
    edit(gameplay, """            _sabotageReadyAt = now + Scaled(45);""",
         """            _sabotageReadyAt = now + Scaled(45);
            _cameraUntil = null;
            _waitingDoor = null;
            _nextCameraVisit = now.AddSeconds(35 + (_rng.NextDouble() * 30));""")
    meeting = "LlmBots/BotAgent.Meeting.cs"
    edit(meeting, """            if (!run.OpeningStarted && now >= run.OpeningAt)
            {
                run.OpeningStarted = true;
                StartThinking(run, game, me, info, options, MeetingStage.Opening, now);
            }""",
         """            if (!run.OpeningStarted && !run.FinalStarted && now >= run.OpeningAt && now < run.FinalThinkAt)
            {
                run.OpeningStarted = true;
                if (run.VolunteerOpening || ReplyRelevance(info, run) == 2)
                {
                    StartThinking(run, game, me, info, options, MeetingStage.Opening, now);
                }
            }""")
    edit(meeting, """                OpeningAt = opening,""",
         """                OpeningAt = opening,
                VolunteerOpening = rank % 4 == 0 || _pendingMeetingEvent?.ReporterId == info.PlayerId,""")
    edit(meeting, """            public DateTime OpeningAt { get; init; }""",
         """            public DateTime OpeningAt { get; init; }

            public bool VolunteerOpening { get; init; }""")
    edit(meeting, "TimeSpan.FromSeconds(2.5 * _env.Config.ChatPace)", "TimeSpan.FromSeconds(3.2 * _env.Config.ChatPace)")
