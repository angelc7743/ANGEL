# PokéDrop Sentinel

![Python](https://img.shields.io/badge/python-3.11%2B-blue)
![discord.py](https://img.shields.io/badge/discord.py-2.x-5865F2)
![License: MIT](https://img.shields.io/badge/license-MIT-green)
![Status](https://img.shields.io/badge/status-self--hosted-orange)

A self-hosted **Discord bot for Pokémon TCG drop alerts**.

It watches product pages, search results, and category pages, then posts Discord alerts when products come back in stock, tracked keywords appear, or new matching items show up.

## Why this project exists

Most alert servers are closed setups. This project gives you your **own** bot, your **own** watch list, and your **own** Discord server workflow.

Use it for things like:
- Pokémon Center restocks
- Amazon and Target search pages
- TCG product listing pages
- Role-based pings for specific stores or product types

## Highlights

- Slash-command Discord bot built with `discord.py`
- SQLite database with watch persistence
- Background monitoring loop
- Duplicate-alert protection
- Optional **Playwright** rendering for JavaScript-heavy pages
- Discord channel targeting and role mentions per watch
- MSRP/good-deal labeling in alerts for common Pokémon product types
- Docker support
- Windows launch scripts
- Repo-ready GitHub structure

## Watch modes

### `stock_status`
Best for direct product pages.

The bot checks page content for in-stock and out-of-stock signals and alerts when the product flips into an available state.

### `keyword_presence`
Best for keyword detection on a page.

The bot alerts when one or more configured keywords appears in the fetched page content.

### `keyword_new_items`
Best for category, collection, and search pages.

The bot extracts links and nearby text, filters them by your keywords, and alerts when the matching set changes.

For matched products, alerts also attempt to classify each price as **Good deal**, **At MSRP**, or **Above MSRP** when an MSRP reference can be inferred from the product name.

## Example use cases

### Pokémon Center product page
```text
/watch_add name:PC ETB url:https://www.pokemoncenter.com/... store:pokemoncenter watch_mode:stock_status render_js:true interval_seconds:120 role:@PokemonCenter
```

### Target search page for new listings
```text
/watch_add name:Target new listings url:https://www.target.com/s?searchTerm=pokemon store:target watch_mode:keyword_new_items match_keywords:pokemon|elite trainer box|booster bundle render_js:true interval_seconds:60 role:@Retail
```

### Amazon Pokémon search watch
```text
/watch_add name:Amazon Pokemon url:https://www.amazon.com/s?k=pokemon+cards store:amazon watch_mode:keyword_new_items match_keywords:pokemon|elite trainer box|booster bundle render_js:true interval_seconds:60 role:@Retail
```

### Keyword search watch
```text
/watch_add name:Pokemon keyword watch url:https://www.pokemoncenter.com/search?query=pokemon store:generic watch_mode:keyword_presence match_keywords:destined rivals|prismatic render_js:true interval_seconds:180
```

## Project structure

```text
main.py
Dockerfile
docker-compose.yml
scripts/
  run_bot.bat
  run_bot.ps1
src/
  bot.py
  config.py
  database.py
  models.py
  cogs/
    admin.py
    roles.py
    status.py
  services/
    alerter.py
    monitor.py
    page_fetcher.py
  utils/
    text.py
```

## Quick start

### 1) Create your Discord application

Create a bot in the Discord Developer Portal and invite it to your server with:
- `bot`
- `applications.commands`

### 2) Set up Python

Use **Python 3.11+**.

Install dependencies:

```bash
pip install -r requirements.txt
```

### 3) Configure environment variables

Copy the example file:

```bash
cp .env.example .env
```

Fill in at least:

```env
DISCORD_TOKEN=
DISCORD_GUILD_ID=
DEFAULT_ALERT_CHANNEL_ID=
```

### 4) Optional: install Playwright browser

If you want JavaScript rendering for harder pages:

```bash
playwright install chromium
```

### 5) Run the bot

```bash
python main.py
```

## Windows helpers

Batch:

```bat
scripts\run_bot.bat
```

PowerShell:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\run_bot.ps1
```

## Docker

Build and run:

```bash
docker compose up --build
```

## Slash commands

### Admin
- `/set_alert_channel channel:#pokemon-center`
- `/watch_add ...`
- `/watch_remove watch_id:<id>`
- `/watch_pause watch_id:<id>`
- `/watch_resume watch_id:<id>`
- `/watch_check watch_id:<id>`
- `/test_alert message:"manual test"`

### User self-service
- `/role_optin role:@PokemonCenter`
- `/role_optout role:@PokemonCenter`

### General
- `/watch_list`
- `/bot_status`

## Recommended setup pattern

Start small:
1. Make one alerts channel
2. Add one Pokémon Center watch
3. Test it with `/watch_check`
4. Add store-specific roles
5. Expand to search/category pages after the first watch works

Good starter intervals:
- **60–120 seconds** for high-priority product drops
- slower for category pages if you have a lot running

Turn on `render_js:true` only when plain HTTP checks miss the content you need.

## Environment variables

Main settings are documented in `.env.example`.

Common ones:
- `DISCORD_TOKEN`
- `DISCORD_GUILD_ID`
- `DEFAULT_ALERT_CHANNEL_ID`
- `DISCORD_WEBHOOK_URL`
- `ENABLE_PLAYWRIGHT`
- `PLAYWRIGHT_TIMEOUT_SECONDS`
- `PLAYWRIGHT_BROWSER`
- `PLAYWRIGHT_HEADLESS`
- `SQLITE_PATH`

## Limitations

- Retailer layouts change often.
- Some sites use heavy JavaScript or anti-bot protections.
- `keyword_new_items` is heuristic-based, not a store-native API parser.
- JavaScript rendering is slower and uses more resources.

## Safe use

This project is for **alerting only**.

It does **not** auto-cart, auto-checkout, bypass queues, or defeat store protections.

## Publishing on GitHub

A clean repo name for this project would be one of these:
- `pokedrop-sentinel`
- `pokemon-discord-drop-bot`
- `pokemon-tcg-alert-bot`

Suggested first GitHub release tag:
- `v1.0.0`

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

This project is licensed under the [MIT License](LICENSE).
