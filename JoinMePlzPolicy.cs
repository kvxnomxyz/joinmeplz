using System;
using System.Collections.Generic;
using System.Linq;
using System.Text.Json;
using System.Threading;
using System.Threading.Tasks;
using Impostor.Server.LlmBots.Llm;

namespace Impostor.Server.LlmBots.Brain
{
    internal sealed partial class LlmBrain
    {
        public async ValueTask<int> ChooseGameplayAsync(string botName, string room, string role, IReadOnlyList<string> options)
        {
            if (!_client.Available || options.Count < 2)
                return 0;

            using var timeout = new CancellationTokenSource(TimeSpan.FromSeconds(7));
            try
            {
                const string system = "Choose one allowed Among Us goal based on your current room, your role, and your own memory. Reply as JSON: {\"choice\":0,\"note\":\"an optional short private note\"}. Choice is a listed zero-based integer.";
                var prompt = $"YOU ARE: {botName} (player).\nRole: {role}\nRoom: {room}\nCHOICES:\n" +
                    string.Join("\n", options.Select((option, index) => $"{index}: {option}"));
                var reply = await _client.CompleteAsync(system, prompt, false, TimeSpan.FromSeconds(5), timeout.Token, maxTokens: 140);
                using var answer = JsonDocument.Parse(reply.Text);
                if (answer.RootElement.TryGetProperty("choice", out var choice) &&
                    choice.TryGetInt32(out int index) && index >= 0 && index < options.Count)
                    return index;
            }
            catch (Exception error) when (error is JsonException or InvalidOperationException or OperationCanceledException or LlmUnavailableException)
            {
                // Use the nearest valid goal if a decision arrives late or is invalid.
            }

            return 0;
        }
    }
}
