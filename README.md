# Israel News — Home Assistant Integration

[![HACS](https://img.shields.io/badge/HACS-Custom-orange.svg)](https://github.com/hacs/integration)

A Home Assistant custom integration that fetches the latest Israel-related news every hour using the **xAI Grok API** and exposes it as a sensor for use on your dashboard.

## Features

- Polls the Grok API on a configurable interval (default: every hour)
- Produces a single, concise markdown news article with cited sources
- Unconfirmed stories are clearly labeled `Unconfirmed:`
- Article length is configurable (100–2000 characters)
- News topic is configurable (default: `Israel`)
- No credentials are stored in code — your API key is entered only in the HA UI

---

## Installation via HACS

1. Open **HACS → Integrations → ⋮ → Custom repositories**
2. Add `https://github.com/Daniellamm/ha-israel-news` as an **Integration**
3. Find "Israel News" in HACS and click **Download**
4. Restart Home Assistant

## Manual Installation

Copy `custom_components/israel_news/` into your HA `config/custom_components/` folder and restart.

---

## Setup

1. Go to **Settings → Devices & Services → Add Integration**
2. Search for **Israel News**
3. Enter your [xAI Grok API key](https://console.x.ai/) and optionally choose a model
4. Click **Submit** — HA will validate the key and create the integration

### Options (editable after setup)

Go to the integration card → **Configure** to change:

| Setting | Default | Range |
|---|---|---|
| News topic | `Israel` | Any text |
| Article length | `500` chars | 100–2000 |
| Update interval | `1` hour | 1–24 hours |

---

## Dashboard Card

Add a **Markdown** card with this content:

```yaml
type: markdown
title: "Israel News"
content: "{{ state_attr('sensor.israel_news_news_article', 'article') }}"
```

### Example output

> **Israel News Update — April 7, 2026**
>
> IDF forces conducted targeted operations overnight in northern Gaza, with the military confirming the elimination of a senior Hamas commander. Ceasefire negotiations resumed in Cairo with Qatari and Egyptian mediators present, though no agreement was reached. The Knesset passed a supplementary budget bill by a narrow 61–59 margin amid coalition tensions.
>
> *Sources: Times of Israel, Reuters, Ynet*

---

## Sensor Attributes

The sensor `sensor.israel_news_news_article` exposes these attributes for use in templates and dashboards:

| Attribute | Description |
|---|---|
| `article` | Full markdown news article |
| `sources` | List of cited news outlets |
| `topic` | Configured news topic |
| `status` | `ready` / `processing` / `error` / `idle` |
| `last_updated` | UTC timestamp of last successful fetch |
| `last_error` | Error message if last fetch failed |
| `article_length_target` | Configured article length in characters |

---

## Obtaining a Grok API Key

1. Sign in at [console.x.ai](https://console.x.ai/)
2. Navigate to **API Keys** and create a new key
3. Copy the key — you will only see it once

---

## Supported Models

| Model | Notes |
|---|---|
| `grok-3` | Recommended — fast, accurate, good at news summarization |
| `grok-3-mini` | Faster / cheaper, slightly less detail |
| `grok-4` | Most capable, slower and costlier |

---

## License

MIT
