# Israel News and Daily Brief

Daily Brief is a read-only news reader for Home Assistant. It groups up to eight stories into two pages and refreshes public sources every 30 minutes. The sensor keeps its original identity when you change modes.

## Get started

1. Install **Israel News** from Marketplace or add this repository to HACS as an integration. Use Home Assistant 2025.1 or newer. Restart Core and refresh your browser.
2. Open **Settings → Devices & services → Israel News**. Add the integration for a new setup or open the existing entry's settings. Choose **Use Daily Brief without a key**. The optional second checkbox removes the saved Grok key from this entry. It does not revoke the provider key or remove it from backups.
3. Paste [the card example](daily_brief_card.yaml) into a manual dashboard card. Use your actual news sensor entity ID. Set the height to 220–320 pixels. The integration registers its own JavaScript. No external frontend libraries are required.

## Sources and behavior

- [The Jerusalem Post](https://www.jpost.com/rss/rssfeedsisraelnews.aspx) supplies Israel headlines and feed summaries. [Yeshiva World News](https://www.theyeshivaworld.com/news/category/headlines-breaking-stories/feed) supplies featured coverage.
- [Boca city notices](https://myboca.us/Rss.aspx), [road projects](https://myboca.us/1398/Road-Closures), [city collection changes](https://myboca.us/1552/Holiday-Sanitation-Schedule) and [Palm Beach County SWA](https://www.swa.org/) cover different service areas. Check which authority serves you. Project windows can change and do not mean a road is closed continuously.
- [Boca Raton Synagogue](https://www.brsonline.org/event-list), [Boca Raton Jewish News](https://bocaratonjewishnews.com/feed/), [CrownHeights.info](https://crownheights.info/category/crown-heights-news/feed/), [Boro Park 24](https://www.boropark24.com/news/category/breaking) and [YWN NYC](https://www.theyeshivaworld.com/news/category/nyc/feed) supply regional announcements. Times use Eastern time.
- Local rules check dates, topics, locations and duplicates. Filters can miss stories or promotions. This is not an emergency notification service. Summaries are limited publisher excerpts or calendar details.
- The sensor exposes `stories`, `status`, `last_updated`, `cached_groups`, `missing_groups` and `failed_hosts`. An unavailable topic can retain still-valid items in memory for up to two hours, with partial or stale status. A restart clears the cache. The reader hides expired stories. It sends no device commands and contains no article links or embedded websites. Photos load directly from selected publisher hosts without a referrer. Publishers can see the requesting client's IP. Failed photos fall back to icons.

## Legacy mode and rollback

Existing Grok entries stay in their original mode until changed. For entries that have never selected a mode, the first scheduled paid request is delayed 15 minutes after startup to allow switching. Daily Brief does not call xAI. To return to Grok, uncheck Daily Brief and confirm legacy settings. Supply a valid key if previously removed. Validation and subsequent requests use xAI credits. Use [the legacy card](dashboard_card.yaml) in this mode. If downgrading, restore legacy settings and card first, reinstall the earlier version and restart Core. Older code requires a valid key.

## Tests

Run `python3 -B -m unittest discover -s tests` with Python 3.11+ and `node --check custom_components/israel_news/daily-brief.js`. These checks require no keys or network access.

## License

The integration code is available under the [MIT License](LICENSE). News articles, publisher images and other third-party content remain subject to their respective terms.
