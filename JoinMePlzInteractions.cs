using System;
using System.Collections.Generic;
using System.Linq;
using System.Numerics;
using System.Threading.Tasks;
using Impostor.Api.Innersloth;
using Impostor.Api.Innersloth.Maps;
using Impostor.Server.LlmBots.Maps;
using Impostor.Server.Net.Inner.Objects;
using Impostor.Server.Net.Inner.Objects.Systems.ShipStatus;
using Impostor.Server.Net.State;

namespace Impostor.Server.LlmBots
{
    internal sealed partial class BotAgent
    {
        private const float DoorReach = 1.25f;
        private const float DoorWidth = 0.62f;
        private const int CameraClaim = 0;

        // Small observation areas around the four Skeld hallway feeds.
        private static readonly string[] CameraWaypoints = { "VC_SEC", "WH_MED", "D_CAF_S", "NAV_1" };

        private int? _waitingDoor;
        private DateTime _nextDoorAttempt;
        private string? _activityBeforeDoor;
        private DateTime _nextCameraVisit;
        private DateTime? _cameraUntil;
        private DateTime _nextCameraSample;
        private readonly HashSet<byte> _cameraSeen = new();

        private async ValueTask<bool> WaitAtDoorAsync(Vector2 next, DateTime now)
        {
            var ship = Client.Game?.GameNet.ShipStatus;
            if (ship == null || Client.MyInfo is not { IsDead: false })
            {
                return false;
            }

            var door = ship.Data.Doors.Values
                .Where(d => ship.Doors.TryGetValue(d.Id, out var open) && !open &&
                            Vector2.DistanceSquared(_pos, d.Position) <= DoorReach * DoorReach &&
                            CrossesDoor(_pos, next, d.Position))
                .OrderBy(d => Vector2.DistanceSquared(_pos, d.Position))
                .FirstOrDefault();

            if (door == null)
            {
                if (_waitingDoor != null)
                {
                    _activity = _activityBeforeDoor ?? "walking";
                    _waitingDoor = null;
                }

                return false;
            }

            var manual = ship.MapType is MapTypes.Polus or MapTypes.Airship && door.Id is >= 0 and < 32 &&
                         ship.Systems.GetValueOrDefault(SystemTypes.Doors) is DoorsSystemType;
            if (_waitingDoor != door.Id)
            {
                _activityBeforeDoor = _activity;
                _activity = manual ? "opening a closed door" : "waiting for a door";
                _waitingDoor = door.Id;
                _nextDoorAttempt = now.AddSeconds(2.1 + (_rng.NextDouble() * 1.2));
            }
            else if (manual && now >= _nextDoorAttempt)
            {
                _nextDoorAttempt = now.AddSeconds(5);
                await Client.SendUpdateSystemAsync(SystemTypes.Doors, (byte)(0x40 | door.Id));
            }

            return true;
        }

        internal static bool CrossesDoor(Vector2 from, Vector2 toward, Vector2 door)
        {
            var step = toward - from;
            if (step.LengthSquared() < 0.00001f)
            {
                return false;
            }

            var along = Vector2.Dot(door - from, Vector2.Normalize(step));
            if (along < -0.02f || along > step.Length() + DoorWidth)
            {
                return false;
            }

            var side = door - (from + (along * Vector2.Normalize(step)));
            return side.LengthSquared() <= DoorWidth * DoorWidth;
        }

        private bool CanPlanCameraVisit(Game game, InnerPlayerInfo info, DateTime now) =>
            _map is { Type: MapTypes.Skeld, HasHandmadeGraph: true } map &&
            !info.IsDead && !info.IsImpostor && _duty == null && now >= _nextCameraVisit &&
            CamerasAvailable(game) && Vector2.Distance(_pos, map.Nav["SEC_C"].Position) <= 16;

        private void StartCameraVisit(Game game, InnerPlayerInfo info, DateTime now)
        {
            if (!CanPlanCameraVisit(game, info, now) || _map is not { } map)
            {
                return;
            }

            _nextCameraVisit = now.AddSeconds(36 + (_rng.NextDouble() * 22));
            GoTo(map.Nav["SEC_C"].Position, "walking to Security to check cameras", async () =>
            {
                if (game.GameState != GameStates.Started || game.ActiveMeeting != null ||
                    info.IsDead || !CamerasAvailable(game) || Hub == null ||
                    !Hub.TryClaimConsole(game.Code, (int)SystemTypes.Security, CameraClaim, this))
                {
                    return;
                }

                _cameraSeen.Clear();
                _cameraUntil = DateTime.UtcNow.AddSeconds(6 + (_rng.NextDouble() * 4));
                _nextCameraSample = DateTime.UtcNow;
                _activity = "watching Security cameras";
                await Client.SendUpdateSystemAsync(SystemTypes.Security, 1);
            });
        }

        private static bool CamerasAvailable(Game game)
        {
            var systems = game.GameNet.ShipStatus?.Systems;
            return systems?.GetValueOrDefault(SystemTypes.Security) is SecurityCameraSystemType { InUse: 0 } &&
                   systems.GetValueOrDefault(SystemTypes.Comms) is not HudOverrideSystemType { IsActive: true };
        }

        private async ValueTask<bool> TickCameraAsync(Game game, InnerPlayerInfo info, DateTime now)
        {
            if (_cameraUntil == null)
            {
                return false;
            }

            if (_cameraUntil <= now || info.IsDead || _mode != Mode.Idle ||
                game.GameNet.ShipStatus?.Systems.GetValueOrDefault(SystemTypes.Comms) is HudOverrideSystemType { IsActive: true })
            {
                await StopCameraAsync(game);
                return false;
            }

            if (_map is { } map && now >= _nextCameraSample)
            {
                _nextCameraSample = now.AddSeconds(1.2);
                foreach (var target in game.Players)
                {
                    if (target.Character is not InnerPlayerControl control ||
                        control.PlayerInfo is not { IsDead: false, Disconnected: false } other ||
                        other.PlayerId == info.PlayerId || _cameraSeen.Contains(other.PlayerId))
                    {
                        continue;
                    }

                    var position = control.NetworkTransform.Position;
                    if (CameraWaypoints.Any(waypoint => CanSee(map.Nav[waypoint].Position, position, 1.6f)))
                    {
                        _cameraSeen.Add(other.PlayerId);
                        Memory.Note(now, $"Saw {other.PlayerName} on cameras near {map.RoomAt(position)}", other.PlayerId, 2);
                    }
                }
            }

            return true;
        }

        private async ValueTask StopCameraAsync(Game game)
        {
            if (_cameraUntil == null)
            {
                return;
            }

            _cameraUntil = null;
            Hub?.ReleaseConsole(game.Code, (int)SystemTypes.Security, CameraClaim, this);
            await Client.SendUpdateSystemAsync(SystemTypes.Security, 2);
        }
    }
}
