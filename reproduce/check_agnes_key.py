"""Quick probe script to verify an Agnes API key against MODEL_BASE_URL."""
import json
import sys
import urllib.error
import urllib.request

BASE_URL = "https://apihub.agnes-ai.com/v1"
MODEL = "agnes-2.5-flash"


def test_key(api_key: str) -> int:
    body = json.dumps({
        "model": MODEL,
        "messages": [{"role": "user", "content": "Reply with OK."}],
        "max_tokens": 16,
    }).encode("utf-8")
    req = urllib.request.Request(
        f"{BASE_URL}/chat/completions",
        data=body,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key.strip()}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            text = resp.read().decode("utf-8", errors="replace")
            print(f"OK HTTP {resp.status}: {text[:300]}")
            return 0
    except urllib.error.HTTPError as e:
        err = e.read().decode("utf-8", errors="replace")
        print(f"FAIL HTTP {e.code}: {err[:300]}")
        return 1
    except Exception as e:
        print(f"FAIL {type(e).__name__}: {e}")
        return 2


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python check_agnes_key.py <API_KEY>")
        sys.exit(2)
    sys.exit(test_key(sys.argv[1]))
