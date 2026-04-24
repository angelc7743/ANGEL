# Contributing

## Local setup

1. Copy `.env.example` to `.env`
2. Install dependencies:

```bash
pip install -r requirements.txt
```

3. Optional for JS-heavy sites:

```bash
playwright install chromium
```

4. Run the bot:

```bash
python main.py
```

## Guidelines

- Keep retailer polling respectful.
- Do not add auto-cart or auto-checkout features.
- Prefer store-specific parsing only when the generic parser is not enough.
- Test new commands in a private Discord server first.
