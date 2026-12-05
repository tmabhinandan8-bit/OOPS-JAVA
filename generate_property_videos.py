"""
Automated Property Video Generation Script (Google GenAI SDK + Veo)
--------------------------------------------------------------------
Queries properties from the DreamHome Java backend (/api/properties/list),
generates photorealistic MP4 walkthrough / drone videos using Google Veo
(veo-2.0-generate-001 or veo-3.1-generate-preview), saves them into
src/main/webapp/uploads/videos/, and updates each property's videoUrl
via POST /api/properties/video.

Requirements:
    pip install google-genai requests

Usage:
    # Set GEMINI_API_KEY in environment or .env
    python generate_property_videos.py             # Batch generate for missing/default videos
    python generate_property_videos.py --id 133    # Generate for a single property ID
    python generate_property_videos.py --force     # Regenerate all properties
"""

import argparse
import os
import sys
import time
import urllib.request
import json
from pathlib import Path

try:
    from google import genai
    from google.genai import types
except ImportError:
    genai = None
    types = None

BACKEND_URL = os.environ.get("DREAMHOME_BACKEND_URL", "http://localhost:8080")
VIDEO_DIR = Path(__file__).resolve().parent / "src" / "main" / "webapp" / "uploads" / "videos"
VEO_MODEL = os.environ.get("VEO_MODEL", "veo-2.0-generate-001")
RATE_LIMIT_DELAY_SEC = 10


def load_api_key() -> str:
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if key:
        return key
    env_file = Path(__file__).resolve().parent / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = line.strip()
            if line.startswith("GEMINI_API_KEY="):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    return ""


def build_prompt(prop: dict) -> str:
    cat = (prop.get("categoryCode") or "RESIDENTIAL").upper()
    title = prop.get("title") or "Modern Property"
    city = prop.get("city") or "Mysuru"
    state = prop.get("state") or "Karnataka"
    locality = prop.get("locality") or city
    location = f"{locality}, {city}, {state}"
    area = f"{prop.get('propertyArea', '')} {prop.get('areaUnit', 'Sq. Ft.')}".strip()
    desc = (prop.get("description") or "")[:180]

    if cat == "PLOT":
        dims = prop.get("plotDimensions") or area
        return (
            f"Realistic aerial drone shot flying smoothly over a clearly demarcated {dims} "
            f"residential plot in {location} showing road access and neighborhood surroundings, bright daylight."
        )
    if cat == "AGRICULTURAL":
        soil = prop.get("soilType") or "fertile"
        return (
            f"Cinematic sweeping aerial drone shot over {area} lush green agricultural farmland "
            f"with {soil} soil in {location} with crops, trees, and water irrigation, golden hour sunlight."
        )
    if cat in ("BUILDING", "COMMERCIAL"):
        return (
            f"Photorealistic architectural drone flyover of a multi-story {title} ({area}) "
            f"in {location}, glass facade, landscaped plaza, natural daylight, 4K."
        )
    return (
        f"Photorealistic architectural drone flyover and smooth exterior-to-interior walkthrough "
        f"of a {title} ({area}, {desc}) in {location}, natural daylight, realistic textures, 4K."
    )


def fetch_properties(prop_id: int = None) -> list:
    if prop_id is not None:
        url = f"{BACKEND_URL}/api/properties/details?id={prop_id}"
        with urllib.request.urlopen(url, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return [data["data"]] if data.get("data") else []

    url = f"{BACKEND_URL}/api/properties/list"
    with urllib.request.urlopen(url, timeout=10) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return data.get("data", {}).get("items", [])


def update_backend_video_url(prop_id: int, public_video_url: str) -> None:
    payload = json.dumps({"propertyId": prop_id, "videoUrl": public_video_url}).encode("utf-8")
    req = urllib.request.Request(
        f"{BACKEND_URL}/api/properties/video",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        res = json.loads(resp.read().decode("utf-8"))
        if res.get("status") != "success":
            raise RuntimeError(f"Backend update failed: {res}")


def download_image_bytes(image_url: str):
    if not image_url:
        return None, None
    try:
        if image_url.startswith("/"):
            local_path = Path(__file__).resolve().parent / "src" / "main" / "webapp" / image_url.lstrip("/")
            if local_path.exists():
                mime = "image/png" if local_path.suffix.lower() == ".png" else "image/jpeg"
                return local_path.read_bytes(), mime
        elif image_url.startswith("http"):
            req = urllib.request.Request(image_url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=10) as resp:
                return resp.read(), resp.headers.get("Content-Type", "image/jpeg").split(";")[0]
    except Exception as ex:
        print(f"[VideoGen] Could not load starting image ({ex}), using text-to-video.")
    return None, None


def generate_video_for_property(client, prop: dict, force: bool = False) -> bool:
    pid = int(prop["propertyId"])
    existing = prop.get("videoUrl") or ""
    if not force and existing.startswith("/uploads/videos/"):
        print(f"[Skip] Property #{pid} already has local video: {existing}")
        return False

    VIDEO_DIR.mkdir(parents=True, exist_ok=True)
    out_file = VIDEO_DIR / f"prop_{pid}.mp4"
    prompt = build_prompt(prop)
    print(f"\n[Veo] Generating video for Property #{pid}: {prop.get('title')}")
    print(f"      Prompt: {prompt}")

    img_bytes, img_mime = download_image_bytes(prop.get("primaryImageUrl"))
    kwargs = {
        "model": VEO_MODEL,
        "prompt": prompt,
        "config": types.GenerateVideosConfig(
            aspect_ratio="16:9",
            person_generation="dont_allow",
        ),
    }
    if img_bytes and types is not None:
        kwargs["image"] = types.Image(image_bytes=img_bytes, mime_type=img_mime or "image/jpeg")
        print("      Mode: Image-to-Video (using primary property photo)")
    else:
        print("      Mode: Text-to-Video")

    operation = client.models.generate_videos(**kwargs)
    while not operation.done:
        print("      Polling Veo generation status...")
        time.sleep(10)
        operation = client.operations.get(operation)

    if not operation.response or not operation.response.generated_videos:
        raise RuntimeError("Veo returned no generated videos.")

    video_obj = operation.response.generated_videos[0]
    client.files.download(file=video_obj.video)
    video_obj.video.save(str(out_file))

    public_url = f"/uploads/videos/prop_{pid}.mp4"
    update_backend_video_url(pid, public_url)
    print(f"[Done] Saved {out_file} and updated backend -> {public_url}")
    return True


def main():
    parser = argparse.ArgumentParser(description="DreamHome Automated Property Video Generator")
    parser.add_argument("--id", type=int, default=None, help="Generate video for a single propertyId")
    parser.add_argument("--force", action="store_true", help="Regenerate even if local video exists")
    args = parser.parse_args()

    api_key = load_api_key()
    if not api_key:
        print("[Notice] GEMINI_API_KEY not found in environment or .env. Skipping Veo API call.")
        sys.exit(0)
    if genai is None:
        print("[Notice] google-genai package not installed. Run: pip install google-genai")
        sys.exit(1)

    client = genai.Client(api_key=api_key)
    props = fetch_properties(args.id)
    print(f"Found {len(props)} property(ies) to inspect.")

    for idx, prop in enumerate(props):
        try:
            did_gen = generate_video_for_property(client, prop, force=args.force)
            if did_gen and idx < len(props) - 1:
                time.sleep(RATE_LIMIT_DELAY_SEC)
        except Exception as err:
            print(f"[Error] Property #{prop.get('propertyId')}: {err}")


if __name__ == "__main__":
    main()
