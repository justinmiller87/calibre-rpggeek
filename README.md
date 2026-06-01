# RPGGeek Metadata Source for Calibre

A [Calibre](https://calibre-ebook.com/) metadata source plugin that downloads book metadata and cover art from [RPGGeek](https://rpggeek.com) and [BoardGameGeek](https://boardgamegeek.com) using the BGG XML API v2.

## Features

- Searches by title or looks up directly by RPGGeek item ID
- Covers both **RPG items** (rulebooks, supplements, adventures) and **board games**
- Downloads: title, authors (with roles), publisher, year, description, tags/categories, and cover art
- Author credits include role annotations: `Gary Gygax (Designer)`, `Dave Trampier (Artist)`, etc.
- Caches session tokens — only logs in once per Calibre session

## Metadata fields populated

| Calibre field | Source |
|---|---|
| Title | Primary name |
| Authors | Designers, artists, editors (with role tags) |
| Publisher | First listed publisher |
| Published date | Year published |
| Tags | Categories, genres, mechanics, settings |
| Comments | Item description |
| Cover | Full cover image |
| Identifier `rpggeek` | BGG item ID (from URL, e.g. `44860`) |

## Requirements

- Calibre 5.0 or later
- A [BoardGameGeek](https://boardgamegeek.com) / RPGGeek account
- A **BGG XML API application key** — apply at [boardgamegeek.com/using_the_xml_api](https://boardgamegeek.com/using_the_xml_api)

> The BGG XML API now requires an application key for all access. The application is free but requires manual approval by BGG staff.

## Installation

1. Download `RPGGeek.zip` from the [Releases](../../releases) page
2. In Calibre: **Preferences → Plugins → Load plugin from file**
3. Select the downloaded zip

## Configuration

After installing, go to **Preferences → Plugins → Metadata Sources → RPGGeek → Customize**:

| Field | Description |
|---|---|
| Username | Your BGG or RPGGeek username |
| Password | Your BGG or RPGGeek password |
| Application Key | Your BGG XML API application key (leave blank to use the built-in key) |

## Usage

**By RPGGeek ID** (most reliable): In the book editor, add an identifier `rpggeek:44860` where `44860` is the number from the RPGGeek URL:
```
https://rpggeek.com/rpgitem/44860/blood-enemies-abominations-of-cerilia
                             ^^^^^
```

**By title search**: Use Calibre's normal "Download metadata" — the plugin searches BGG and returns up to 5 matches.

## Building from source

```bash
git clone https://github.com/jemiller-iwcc/calibre-rpggeek.git
cd calibre-rpggeek
bash build.sh
# produces RPGGeek.zip
```

## License

GPL v3 — see [LICENSE](LICENSE)

---

[![Powered by BGG](https://cf.geekdo-static.com/images/powered-by-bgg-color.svg)](https://boardgamegeek.com)
