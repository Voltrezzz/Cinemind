"""Publish only the browser-safe Supabase project URL and publishable key."""
import argparse
import json
from pathlib import Path
import re


def validate_config(config):
    if not isinstance(config, dict) or set(config) != {"url", "publishableKey"}:
        raise ValueError("Expected only the public URL and publishable key")
    if not isinstance(config["url"], str) or not re.fullmatch(r"https://[a-z0-9-]+\.supabase\.co", config["url"]):
        raise ValueError("Expected a Supabase HTTPS project URL")
    key = config["publishableKey"]
    if not isinstance(key, str) or not re.fullmatch(r"sb_publishable_[A-Za-z0-9_-]+", key):
        raise ValueError("Only a Supabase publishable key is allowed; never a secret or service role")
    return config


def publish(root, config_file):
    if not config_file.exists():
        print("Supabase not connected: guest catalog will remain read-only.")
        return False
    config = validate_config(json.loads(config_file.read_text(encoding="utf-8")))
    (root / "supabase-config.json").write_text(json.dumps(config), encoding="utf-8")
    print("Public Supabase configuration included (no private credentials).")
    return True


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release", type=Path, required=True)
    parser.add_argument("--config", type=Path, default=Path("supabase/public-config.json"))
    args = parser.parse_args()
    publish(args.release, args.config)
