"""Basic OpenAI SDK examples for an OpenAI-compatible gateway (FIT-AI, 9Router, or OpenAI).

Install required packages:
    pip install openai

Run (set your API key first):
    export OPENAI_API_KEY="<your-api-key>"
    python3 test/openai_demo.py
    python3 test/openai_demo.py --image path/to/chart.png
"""

import argparse
import base64
import mimetypes
import os
from pathlib import Path

from openai import OpenAI

DEFAULT_BASE_URL = "https://api-fit.hcmus.edu.vn/v1"
DEFAULT_MODEL = "Qwen-27B"


def create_client() -> OpenAI:
    """Create an OpenAI-compatible client from environment variables."""
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        raise ValueError(
            "Environment variable OPENAI_API_KEY is not set.\n"
            'Run: export OPENAI_API_KEY="<your-api-key>"'
        )

    return OpenAI(
        # Switch to "http://localhost:20128/v1" if using a local 9Router proxy
        base_url=os.environ.get("OPENAI_BASE_URL") or DEFAULT_BASE_URL,
        api_key=api_key,
    )


def get_model() -> str:
    """Return the configured model name (use 'Qwen-27B-Long' for long documents)."""
    return os.environ.get("OPENAI_MODEL") or DEFAULT_MODEL


def demo_chat_completion(client: OpenAI, model: str) -> None:
    """Example 1: Standard chat completion."""
    print("=== 1. Standard Chat Completion ===")

    response = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": "You are an expert Python programmer."},
            {
                "role": "user",
                "content": "Write a concise Python function to compute Fibonacci numbers using dynamic programming.",
            },
        ],
        temperature=0.6,
        max_tokens=1500,
    )
    print(response.choices[0].message.content)
    print()


def demo_streaming_chat(client: OpenAI, model: str) -> None:
    """Example 2: Real-time streaming chat completion."""
    print("=== 2. Streaming Chat Completion ===")

    stream = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": "Summarize Newton's three laws of motion in 3 bullet points."}],
        stream=True,
    )
    for chunk in stream:
        if chunk.choices and chunk.choices[0].delta.content is not None:
            print(chunk.choices[0].delta.content, end="", flush=True)
    print("\n")


def demo_vision_chat(client: OpenAI, model: str, image_path: Path | None) -> None:
    """Example 3: Vision request with a local base64-encoded image."""
    print("=== 3. Vision (Base64 Image Input) ===")

    if image_path is None:
        print("Skipped: pass --image path/to/image.png to run the vision example.\n")
        return

    if not image_path.is_file():
        print(f"Skipped: image file not found at '{image_path}'.\n")
        return

    mime_type, _ = mimetypes.guess_type(image_path.name)
    mime_type = mime_type or "image/png"
    img_b64 = base64.b64encode(image_path.read_bytes()).decode("ascii")

    response = client.chat.completions.create(
        model=model,
        messages=[
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": "Describe and analyze this image."},
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:{mime_type};base64,{img_b64}"},
                    },
                ],
            }
        ],
        max_tokens=800,
    )
    print(response.choices[0].message.content)
    print()


def parse_args() -> argparse.Namespace:
    """Parse CLI arguments."""
    parser = argparse.ArgumentParser(description="OpenAI SDK quick-test demos.")
    parser.add_argument(
        "--image",
        type=Path,
        default=None,
        help="Optional path to a local image for the vision example.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    client = create_client()
    model = get_model()

    demo_chat_completion(client, model)
    demo_streaming_chat(client, model)
    demo_vision_chat(client, model, args.image)


if __name__ == "__main__":
    main()
