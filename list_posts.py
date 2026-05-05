"""Helper — list your recent IG posts with their numeric IDs.

Use this to find a post_id to put into flows.yaml.

Usage:
    python list_posts.py [limit]
"""
import sys

import ig

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def main():
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else 25
    try:
        posts = ig.list_media(limit=limit)
    except ig.IGError as e:
        print(f"ERROR: {e}")
        sys.exit(1)

    print(f"\nMost recent {len(posts)} post(s) on @{__import__('os').environ.get('IG_HANDLE', 'aashirathar')}:\n")
    for p in posts:
        cap = (p.get("caption") or "").replace("\n", " ")[:70]
        print(f"  post_id: {p.get('id')}")
        print(f"     url:  {p.get('permalink')}")
        print(f"    type:  {p.get('media_type')}")
        print(f"  caption: {cap}{'...' if len(cap) >= 70 else ''}")
        print()


if __name__ == "__main__":
    main()
