# Etsy Image Puller

A desktop web app for extracting, previewing, selecting, and downloading images from Etsy listing URLs.

The app uses Etsy's official Open API when `ETSY_API_KEY` is configured. It also includes a page-source fallback for local recovery when API access is unavailable.

## Features

- Paste an Etsy listing URL
- Extract listing images through Etsy Open API v3
- Preview images in a 3-column desktop grid
- Select individual images, select all, or clear selection
- Download selected images as a ZIP
- Download all extracted images as a ZIP

## Requirements

- Python 3.9+
- Etsy API key

No Python package installation is required.

## Etsy API Key

Create an Etsy developer app and copy its API key. Then create a local `.env` file:

```bash
cp .env.example .env
```

Edit `.env`:

```env
ETSY_API_KEY=your_real_etsy_api_key
PORT=3000
```

Do not commit `.env`.

## Run

```bash
python3 server.py
```

Open:

```text
http://127.0.0.1:3000
```

Use another port when needed:

```bash
PORT=3001 python3 server.py
```

## How It Works

1. The server parses the listing ID from URLs like:

   ```text
   https://www.etsy.com/listing/4447901546/bangkok-thailand-sticker-thai-temple
   ```

2. If `ETSY_API_KEY` is set, it requests listing images from Etsy Open API v3.
3. If API access is not configured and Etsy blocks direct page fetching, the app shows a backup source extraction box.
4. Downloads are created server-side as ZIP files from `i.etsystatic.com` image URLs.

## Notes

- Only download images you own or have permission to use.
- Some Etsy listing data requires valid API access or may be unavailable for inactive/private listings.
- The source fallback is for local use only and is not a replacement for a proper Etsy API key.
