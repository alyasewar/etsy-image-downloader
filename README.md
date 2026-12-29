# Etsy Image Downloader

Paste an Etsy listing link, pick the photos you want, and download them as a ZIP in full size. It runs on your own computer and needs only Python.

## Run it

1. Get a free key from [Etsy's developer page](https://www.etsy.com/developers/your-apps).
2. Copy `.env.example` to `.env` and put the key after `ETSY_API_KEY=`.
3. Run `python3 server.py` (Python 3.9 or newer, nothing to install) and open <http://127.0.0.1:3000>.

To use another port, set `PORT` in `.env`.

## How it works

1. The listing number is read from the link and sent to Etsy's [Open API](https://developers.etsy.com/documentation/), which returns every photo in its largest size.
2. Without a key, the app tries to read the listing page itself. Etsy often blocks that, so you can also paste the page's source into a box.
3. From a page, each photo turns up in several sizes. The app strips the size from each address, keeps one of each, and asks for the full-size version.
4. The photos you ticked are zipped by the local server. It only downloads from Etsy's image host, `i.etsystatic.com`.

Listings that are private or no longer active may not work. Only download photos you own or have permission to use.
