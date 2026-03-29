# tempmail-skill

Disposable email skill for AI agents. Generate temp emails on demand, check inboxes, and read messages using free public APIs (GuerrillaMail + tempmail.lol). No API keys required.

## Install

```bash
npx skills add AbhiShake1/tempmail-skill
```

## Features

- Generate 1-20+ throwaway email addresses instantly
- Two backends: GuerrillaMail (default) and tempmail.lol
- Check inboxes and read messages (JSON output)
- Local tracking of all generated addresses with session tokens
- Custom username prefixes supported

## Usage (via AI agent)

Once installed, ask your AI agent:
- "Give me 5 throwaway emails"
- "Create a temp email and check its inbox"
- "Generate a disposable email for signup"

## Manual CLI

```bash
python3 ~/.claude/skills/tempmail/scripts/tempmail.py generate -n 5
python3 ~/.claude/skills/tempmail/scripts/tempmail.py inbox user@guerrillamailblock.com
python3 ~/.claude/skills/tempmail/scripts/tempmail.py list
python3 ~/.claude/skills/tempmail/scripts/tempmail.py check-all
```

## License

MIT
