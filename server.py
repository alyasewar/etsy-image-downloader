#!/usr/bin/env python3
from __future__ import annotations

import io
import json
import mimetypes
import os
import re
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STATIC = ROOT / "static"
DEFAULT_PORT = 3000
ETSY_API_BASE = "https://openapi.etsy.com/v3/application"
USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"
)
IMAGE_RE = re.compile(r"https://i\.etsystatic\.com/[^\s\"'<>\\]+", re.IGNORECASE)
LISTING_ID_RE = re.compile(r"/listing/(\d+)")


def load_dotenv() -> None:
    env_path = ROOT / ".env"
    if not env_path.exists():
        return

    for line in env_path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


load_dotenv()


def fetch_url(url: str) -> tuple[bytes, str]:
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/*,*/*;q=0.8",
        },
    )
    with urllib.request.urlopen(request, timeout=18) as response:
        return response.read(), response.headers.get("content-type", "")


def fetch_json(url: str, headers: dict[str, str] | None = None) -> dict | list:
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/json",
            **(headers or {}),
        },
    )
    with urllib.request.urlopen(request, timeout=18) as response:
        return json.loads(response.read().decode("utf-8"))


def is_etsy_listing(url: str) -> bool:
    parsed = urllib.parse.urlparse(url)
    hostname = (parsed.hostname or "").lower()
    return hostname.endswith("etsy.com") and "/listing/" in parsed.path


def listing_id_from_url(url: str) -> str | None:
    match = LISTING_ID_RE.search(urllib.parse.urlparse(url).path)
    return match.group(1) if match else None


def clean_image_url(url: str) -> str:
    decoded = (
        url.replace("\\u002F", "/")
        .replace("\\u0026", "&")
        .replace("\\/", "/")
        .replace("&amp;", "&")
    )
    decoded = urllib.parse.unquote(decoded)
    decoded = decoded.split("?")[0]
    return decoded


def upgrade_image_size(url: str) -> str:
    return re.sub(r"/il_[^/.]+(\.)", r"/il_fullxfull\1", url, count=1)


def image_score(url: str) -> int:
    score = 0
    if "il_fullxfull" in url:
        score += 40
    if "il_794xN" in url or "il_1140xN" in url:
        score += 25
    if "/listing/" in url:
        score += 10
    if re.search(r"\.(jpg|jpeg|png|webp)$", url, re.IGNORECASE):
        score += 8
    return score + min(len(url) // 80, 6)


def extract_images(html: str) -> list[dict[str, str]]:
    search_space = (
        html.replace("\\u002F", "/")
        .replace("\\u0026", "&")
        .replace("\\/", "/")
        .replace("&amp;", "&")
    )
    matches = [
        clean_image_url(match.group(0)) for match in IMAGE_RE.finditer(search_space)
    ]
    seen: set[str] = set()
    images: list[str] = []

    for url in sorted(matches, key=image_score, reverse=True):
        if not re.search(r"\.(jpg|jpeg|png|webp)$", url, re.IGNORECASE):
            continue

        normalized = upgrade_image_size(url)
        key = re.sub(r"/il_[^/]+/", "/SIZE/", normalized)
        if key in seen:
            continue
        seen.add(key)
        images.append(normalized)

    return [
        {"url": url, "filename": filename_from_url(url, index)}
        for index, url in enumerate(images[:24], 1)
    ]


def extract_images_from_etsy_api(listing_id: str) -> list[dict[str, str]]:
    api_key = os.environ.get("ETSY_API_KEY", "").strip()
    if not api_key:
        return []

    endpoint = f"{ETSY_API_BASE}/listings/{listing_id}/images"
    data = fetch_json(endpoint, {"x-api-key": api_key})
    results = data if isinstance(data, list) else data.get("results", [])
    images: list[dict[str, str]] = []
    seen: set[str] = set()

    for index, image in enumerate(results, 1):
        if not isinstance(image, dict):
            continue

        url = (
            image.get("url_fullxfull")
            or image.get("url_300x300")
            or image.get("url_570xN")
            or image.get("url_170x135")
            or image.get("url_75x75")
        )
        if not isinstance(url, str) or not url.startswith("https://i.etsystatic.com/"):
            continue

        normalized = clean_image_url(url)
        if normalized in seen:
            continue
        seen.add(normalized)

        width = image.get("full_width") or image.get("width")
        height = image.get("full_height") or image.get("height")
        dimensions = f"{width} × {height}" if width and height else ""
        images.append(
            {
                "url": normalized,
                "filename": filename_from_url(normalized, index),
                "dimensions": dimensions,
            }
        )

    return images


def filename_from_url(url: str, index: int = 1) -> str:
    path = urllib.parse.urlparse(url).path
    name = Path(path).name or f"etsy-image-{index}.jpg"
    if "." not in name:
        name = f"{name}.jpg"
    return name


class AppHandler(BaseHTTPRequestHandler):
    def do_HEAD(self) -> None:
        parsed = urllib.parse.urlparse(self.path)

        if parsed.path == "/":
            self.write_static_headers("index.html")
            return

        if parsed.path.startswith("/static/"):
            self.write_static_headers(parsed.path.removeprefix("/static/"))
            return

        self.send_error(404, "Not found")

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)

        if parsed.path == "/":
            self.serve_static("index.html")
            return

        if parsed.path == "/api/extract":
            self.handle_extract(parsed)
            return

        if parsed.path == "/api/download":
            self.handle_download(parsed)
            return

        if parsed.path.startswith("/static/"):
            self.serve_static(parsed.path.removeprefix("/static/"))
            return

        self.send_error(404, "Not found")

    def do_POST(self) -> None:
        parsed = urllib.parse.urlparse(self.path)

        if parsed.path == "/api/extract-source":
            self.handle_extract_source()
            return

        if parsed.path == "/api/download-zip":
            self.handle_download_zip()
            return

        self.send_error(404, "Not found")

    def handle_extract(self, parsed: urllib.parse.ParseResult) -> None:
        query = urllib.parse.parse_qs(parsed.query)
        url = (query.get("url") or [""])[0].strip()

        if not url:
            self.write_json({"error": "Paste an Etsy listing URL first."}, 400)
            return

        if not is_etsy_listing(url):
            self.write_json(
                {
                    "error": "Use a full Etsy listing URL, like https://www.etsy.com/listing/..."
                },
                400,
            )
            return

        listing_id = listing_id_from_url(url)
        if not listing_id:
            self.write_json(
                {"error": "Could not find a listing ID in that Etsy URL."}, 400
            )
            return

        if not os.environ.get("ETSY_API_KEY", "").strip():
            self.write_json(
                {
                    "error": "Etsy API key is not configured. Add ETSY_API_KEY to .env, restart the server, or use backup source extraction.",
                    "blocked": True,
                    "apiKeyMissing": True,
                },
                428,
            )
            return

        if os.environ.get("ETSY_API_KEY", "").strip():
            try:
                images = extract_images_from_etsy_api(listing_id)
            except urllib.error.HTTPError as error:
                self.write_json(
                    {
                        "error": f"Etsy API returned HTTP {error.code}. Check ETSY_API_KEY and that the listing is public.",
                        "api": True,
                    },
                    502,
                )
                return
            except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as error:
                self.write_json({"error": f"Could not reach Etsy API: {error}"}, 502)
                return

            if images:
                self.write_json({"images": images, "source": "etsy-api"})
                return

        try:
            body, _ = fetch_url(url)
        except urllib.error.HTTPError as error:
            self.write_json(
                {
                    "error": f"Etsy API did not return images, and page backup is blocked for this listing (HTTP {error.code}).",
                    "blocked": True,
                    "apiKeyMissing": False,
                },
                502,
            )
            return
        except (urllib.error.URLError, TimeoutError) as error:
            self.write_json({"error": f"Could not reach Etsy: {error}"}, 502)
            return

        html = body.decode("utf-8", errors="ignore")
        images = extract_images(html)
        if not images:
            self.write_json(
                {
                    "error": "No listing images found. Etsy may have changed the page or blocked this request."
                },
                404,
            )
            return

        self.write_json({"images": images})

    def handle_extract_source(self) -> None:
        length = int(self.headers.get("content-length", "0"))
        if length <= 0:
            self.write_json({"error": "Paste the Etsy page source first."}, 400)
            return

        try:
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
        except json.JSONDecodeError:
            self.write_json({"error": "The source payload could not be read."}, 400)
            return

        source = str(payload.get("source", ""))
        images = extract_images(source)
        if not images:
            self.write_json(
                {"error": "No Etsy image URLs were found in that source."}, 404
            )
            return

        self.write_json({"images": images})

    def handle_download(self, parsed: urllib.parse.ParseResult) -> None:
        query = urllib.parse.parse_qs(parsed.query)
        url = (query.get("url") or [""])[0].strip()

        if not url.startswith("https://i.etsystatic.com/"):
            self.write_json(
                {"error": "Only Etsy image URLs can be downloaded here."}, 400
            )
            return

        try:
            body, content_type = fetch_url(url)
        except (urllib.error.URLError, TimeoutError, urllib.error.HTTPError) as error:
            self.write_json({"error": f"Download failed: {error}"}, 502)
            return

        filename = filename_from_url(url)
        self.send_response(200)
        self.send_header("Content-Type", content_type or "application/octet-stream")
        self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def handle_download_zip(self) -> None:
        payload = self.read_json_body()
        if payload is None:
            self.write_json({"error": "The download request could not be read."}, 400)
            return

        urls = payload.get("urls", [])
        if not isinstance(urls, list) or not urls:
            self.write_json({"error": "No image URLs were provided."}, 400)
            return

        clean_urls = [
            str(url).strip()
            for url in urls
            if str(url).startswith("https://i.etsystatic.com/")
        ]
        if not clean_urls:
            self.write_json(
                {"error": "Only Etsy image URLs can be downloaded here."}, 400
            )
            return

        archive = io.BytesIO()
        files_written = 0
        with zipfile.ZipFile(
            archive, "w", compression=zipfile.ZIP_DEFLATED
        ) as zip_file:
            for index, url in enumerate(clean_urls, 1):
                try:
                    body, _ = fetch_url(url)
                except (urllib.error.URLError, TimeoutError, urllib.error.HTTPError):
                    continue

                suffix = Path(urllib.parse.urlparse(url).path).suffix or ".jpg"
                zip_file.writestr(f"etsy-image-{index:02d}{suffix}", body)
                files_written += 1

        if files_written == 0:
            self.write_json(
                {
                    "error": "No images could be downloaded from the provided Etsy image URLs."
                },
                502,
            )
            return

        data = archive.getvalue()
        self.send_response(200)
        self.send_header("Content-Type", "application/zip")
        self.send_header(
            "Content-Disposition", 'attachment; filename="etsy-images.zip"'
        )
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def serve_static(self, relative_path: str) -> None:
        path = self.static_path(relative_path)
        if path is None:
            self.send_error(404, "Not found")
            return

        content_type, _ = mimetypes.guess_type(path.name)
        data = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_type or "application/octet-stream")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def write_static_headers(self, relative_path: str) -> None:
        path = self.static_path(relative_path)
        if path is None:
            self.send_error(404, "Not found")
            return

        content_type, _ = mimetypes.guess_type(path.name)
        self.send_response(200)
        self.send_header("Content-Type", content_type or "application/octet-stream")
        self.send_header("Content-Length", str(path.stat().st_size))
        self.end_headers()

    def static_path(self, relative_path: str) -> Path | None:
        path = (STATIC / relative_path).resolve()
        if (
            not str(path).startswith(str(STATIC.resolve()))
            or not path.exists()
            or not path.is_file()
        ):
            return None
        return path

    def write_json(self, data: dict, status: int = 200) -> None:
        payload = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def read_json_body(self) -> dict | None:
        length = int(self.headers.get("content-length", "0"))
        if length <= 0:
            return None

        try:
            return json.loads(self.rfile.read(length).decode("utf-8"))
        except json.JSONDecodeError:
            return None

    def log_message(self, format: str, *args: object) -> None:
        print(f"{self.address_string()} - {format % args}")


def main() -> None:
    port = int(os.environ.get("PORT", DEFAULT_PORT))
    server = ThreadingHTTPServer(("127.0.0.1", port), AppHandler)
    print(f"Etsy image downloader running at http://127.0.0.1:{port}")
    server.serve_forever()


if __name__ == "__main__":
    main()
