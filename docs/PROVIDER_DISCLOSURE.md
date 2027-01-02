# Provider disclosure

Where the models come from, what they are, and what data leaves this machine.
Keys are never listed here; they are operator-held in
`~/.config/peerforge/secrets.env` (see [`KEY_SECURITY.md`](KEY_SECURITY.md)).

| provider id | channel | data flow | notes |
|---|---|---|---|
| `deepseek` | hosted API (service channel) | prompt, context and attached material leave this machine to the provider endpoint | provider terms and its safety/retention policy |
| `openrouter` | hosted API (service channel) | prompt, context and attached material leave this machine to the provider endpoint | provider terms and its safety/retention policy |
| `nvidia` | hosted API (service channel) | prompt, context and attached material leave this machine to the provider endpoint | provider terms and its safety/retention policy |
| `amd` | hosted API (service channel) | prompt, context and attached material leave this machine to the provider endpoint | provider terms and its safety/retention policy |
| `token-habour` | hosted API (service channel) | prompt, context and attached material leave this machine to the provider endpoint | provider terms and its safety/retention policy |

- **Hosted API** = the service channel: prompt/context leave the machine to the
  provider, under its terms, safety filters and retention policy.
- **Local open-weight model** = the weights run on this machine; no provider
  service guardrails are present, so behaviour (including refusal behaviour) can
  differ from the hosted version.
- **Harness CLI** = a subprocess with its own model configuration; the product
  passes a prompt and reads the output, and the CLI's provider terms apply.

Provider model cards, technical reports and risk material for DeepSeek models are
published at <https://www.deepseek.com/en/transparency/>. Our own disclosure of
intended use and limits is [`AI_USE_AND_LIMITATIONS.md`](AI_USE_AND_LIMITATIONS.md).
