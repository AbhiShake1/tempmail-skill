#!/usr/bin/env python3
"""
tempmail - Disposable email CLI for AI agents.
Primary: GuerrillaMail API (no auth required).
Fallback: tempmail.lol API (no auth required).
"""

import argparse
import json
import os
import random
import string
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

try:
    import requests
except ImportError:
    print("ERROR: 'requests' module required. Install: pip3 install requests", file=sys.stderr)
    sys.exit(1)

GUERRILLA_API = "https://api.guerrillamail.com/ajax.php"
TEMPMAIL_LOL_API = "https://api.tempmail.lol/v2"
STORE_PATH = Path.home() / ".claude" / "tempmail_store.json"

# GuerrillaMail domains (all resolve to same mailbox system)
GUERRILLA_DOMAINS = [
    "guerrillamailblock.com", "guerrillamail.com", "grr.la",
    "sharklasers.com", "guerrillamail.info", "guerrillamail.de",
    "guerrillamail.net", "guerrillamail.org"
]


def load_store():
    if STORE_PATH.exists():
        try:
            return json.loads(STORE_PATH.read_text())
        except (json.JSONDecodeError, IOError):
            return {"emails": []}
    return {"emails": []}


def save_store(store):
    STORE_PATH.parent.mkdir(parents=True, exist_ok=True)
    STORE_PATH.write_text(json.dumps(store, indent=2))


def _random_string(length=10):
    return ''.join(random.choices(string.ascii_lowercase + string.digits, k=length))


def _guerrilla_get_address(custom_user=None):
    """Get a new email address from GuerrillaMail. Returns (address, sid_token)."""
    try:
        # Step 1: Get a session (random address assigned)
        resp = requests.get(GUERRILLA_API, params={"f": "get_email_address"}, timeout=15)
        resp.raise_for_status()
        data = resp.json()
        sid = data["sid_token"]

        # Step 2: Optionally set a custom username
        if custom_user:
            resp2 = requests.get(GUERRILLA_API, params={
                "f": "set_email_user",
                "email_user": custom_user,
                "sid_token": sid
            }, timeout=15)
            resp2.raise_for_status()
            data = resp2.json()

        return data["email_addr"], sid
    except Exception as e:
        return None, str(e)


def _guerrilla_check_inbox(sid_token, seq=0):
    """Check inbox using GuerrillaMail session."""
    try:
        resp = requests.get(GUERRILLA_API, params={
            "f": "check_email",
            "seq": seq,
            "sid_token": sid_token
        }, timeout=15)
        resp.raise_for_status()
        return resp.json()
    except Exception as e:
        return {"error": str(e)}


def _guerrilla_fetch_email(sid_token, email_id):
    """Fetch a specific email by ID."""
    try:
        resp = requests.get(GUERRILLA_API, params={
            "f": "fetch_email",
            "email_id": email_id,
            "sid_token": sid_token
        }, timeout=15)
        resp.raise_for_status()
        return resp.json()
    except Exception as e:
        return {"error": str(e)}


def _tempmail_lol_create():
    """Create inbox via tempmail.lol. Returns (address, token)."""
    try:
        resp = requests.post(f"{TEMPMAIL_LOL_API}/inbox/create", timeout=15)
        resp.raise_for_status()
        data = resp.json()
        return data.get("address"), data.get("token")
    except Exception as e:
        return None, str(e)


def _tempmail_lol_check(token):
    """Check inbox via tempmail.lol."""
    try:
        resp = requests.get(f"{TEMPMAIL_LOL_API}/inbox", params={"token": token}, timeout=15)
        resp.raise_for_status()
        return resp.json()
    except Exception as e:
        return {"error": str(e)}


def generate_emails(count=1, custom_prefix=None, backend="guerrilla"):
    """Generate disposable email addresses."""
    store = load_store()
    created = []

    for i in range(count):
        if backend == "tempmail.lol":
            addr, token = _tempmail_lol_create()
            if addr:
                entry = {
                    "address": addr,
                    "token": token,
                    "backend": "tempmail.lol",
                    "created_at": datetime.utcnow().isoformat()
                }
                store["emails"].append(entry)
                created.append(entry)
            else:
                created.append({"error": f"tempmail.lol failed: {token}"})
        else:
            # GuerrillaMail (default)
            user = f"{custom_prefix}{i}" if custom_prefix and count > 1 else (custom_prefix or _random_string())
            addr, sid = _guerrilla_get_address(custom_user=user)
            if addr:
                entry = {
                    "address": addr,
                    "sid_token": sid,
                    "backend": "guerrilla",
                    "created_at": datetime.utcnow().isoformat()
                }
                store["emails"].append(entry)
                created.append(entry)
            else:
                created.append({"error": f"GuerrillaMail failed: {sid}"})

    save_store(store)
    print(json.dumps({"generated": len([c for c in created if "error" not in c]), "emails": created}, indent=2))


def check_inbox(address):
    """Check inbox for a specific email address."""
    store = load_store()
    # Find the entry in store
    entry = None
    for e in store.get("emails", []):
        if e["address"] == address:
            entry = e
            break

    if not entry:
        print(json.dumps({"error": f"Address {address} not found in store. Use 'list' to see tracked addresses."}))
        sys.exit(1)

    if entry.get("backend") == "tempmail.lol":
        token = entry.get("token")
        if not token:
            print(json.dumps({"error": "No token found for this tempmail.lol address"}))
            sys.exit(1)
        result = _tempmail_lol_check(token)
        emails = result.get("emails", [])
        print(json.dumps({
            "address": address,
            "backend": "tempmail.lol",
            "expired": result.get("expired", False),
            "message_count": len(emails),
            "messages": emails
        }, indent=2))
    else:
        # GuerrillaMail
        sid = entry.get("sid_token")
        if not sid:
            print(json.dumps({"error": "No session token found for this GuerrillaMail address"}))
            sys.exit(1)
        result = _guerrilla_check_inbox(sid)
        messages = result.get("list", [])
        print(json.dumps({
            "address": address,
            "backend": "guerrilla",
            "message_count": len(messages),
            "messages": [{
                "id": m.get("mail_id"),
                "from": m.get("mail_from"),
                "subject": m.get("mail_subject"),
                "excerpt": m.get("mail_excerpt", ""),
                "date": m.get("mail_date"),
                "read": bool(m.get("mail_read"))
            } for m in messages]
        }, indent=2))


def read_message(address, msg_id):
    """Read a specific message."""
    store = load_store()
    entry = None
    for e in store.get("emails", []):
        if e["address"] == address:
            entry = e
            break

    if not entry:
        print(json.dumps({"error": f"Address {address} not found in store"}))
        sys.exit(1)

    if entry.get("backend") == "tempmail.lol":
        # tempmail.lol returns full messages in inbox check; re-fetch
        token = entry.get("token")
        result = _tempmail_lol_check(token)
        emails = result.get("emails", [])
        for em in emails:
            if str(em.get("id", "")) == str(msg_id):
                print(json.dumps({"address": address, "message": em}, indent=2))
                return
        print(json.dumps({"error": f"Message {msg_id} not found"}))
    else:
        sid = entry.get("sid_token")
        result = _guerrilla_fetch_email(sid, msg_id)
        if "error" in result:
            print(json.dumps(result))
            sys.exit(1)
        print(json.dumps({
            "address": address,
            "message": {
                "id": result.get("mail_id"),
                "from": result.get("mail_from"),
                "subject": result.get("mail_subject"),
                "body": result.get("mail_body"),
                "date": result.get("mail_date"),
                "size": result.get("size")
            }
        }, indent=2))


def list_emails(active_only=False):
    """List all tracked email addresses."""
    store = load_store()
    emails = store.get("emails", [])

    if active_only:
        cutoff = (datetime.utcnow() - timedelta(hours=1)).isoformat()
        emails = [e for e in emails if e.get("created_at", "") > cutoff]

    print(json.dumps({
        "total": len(emails),
        "emails": [{
            "address": e["address"],
            "backend": e.get("backend", "unknown"),
            "created_at": e.get("created_at", "")
        } for e in emails]
    }, indent=2))


def check_all():
    """Check inbox for all tracked emails."""
    store = load_store()
    results = []

    for entry in store.get("emails", []):
        addr = entry["address"]
        try:
            if entry.get("backend") == "tempmail.lol":
                token = entry.get("token")
                result = _tempmail_lol_check(token)
                emails = result.get("emails", [])
                results.append({
                    "address": addr,
                    "backend": "tempmail.lol",
                    "message_count": len(emails),
                    "expired": result.get("expired", False)
                })
            else:
                sid = entry.get("sid_token")
                result = _guerrilla_check_inbox(sid)
                messages = result.get("list", [])
                results.append({
                    "address": addr,
                    "backend": "guerrilla",
                    "message_count": len(messages)
                })
        except Exception:
            results.append({
                "address": addr,
                "message_count": -1,
                "error": "failed to check"
            })

    print(json.dumps({"checked": len(results), "inboxes": results}, indent=2))


def purge():
    """Clear all tracked emails from local store."""
    save_store({"emails": []})
    print(json.dumps({"purged": True}))


def main():
    parser = argparse.ArgumentParser(description="Disposable email CLI for AI agents")
    sub = parser.add_subparsers(dest="command", required=True)

    # generate
    gen = sub.add_parser("generate", aliases=["gen"], help="Generate temp email(s)")
    gen.add_argument("-n", "--count", type=int, default=1, help="Number of emails (default: 1)")
    gen.add_argument("-p", "--prefix", type=str, help="Custom username prefix")
    gen.add_argument("-b", "--backend", type=str, default="guerrilla",
                     choices=["guerrilla", "tempmail.lol"],
                     help="Backend API to use (default: guerrilla)")

    # inbox
    inbox = sub.add_parser("inbox", help="Check inbox for an address")
    inbox.add_argument("address", help="Email address to check")

    # read
    read = sub.add_parser("read", help="Read a specific message")
    read.add_argument("address", help="Email address")
    read.add_argument("msg_id", help="Message ID")

    # list
    ls = sub.add_parser("list", aliases=["ls"], help="List tracked emails")
    ls.add_argument("--active", action="store_true", help="Only show recently created (< 1hr)")

    # check-all
    sub.add_parser("check-all", help="Check inbox for ALL tracked emails")

    # purge
    sub.add_parser("purge", help="Clear all tracked emails")

    # domains
    sub.add_parser("domains", help="List available domains")

    args = parser.parse_args()

    if args.command in ("generate", "gen"):
        generate_emails(count=args.count, custom_prefix=args.prefix, backend=args.backend)
    elif args.command == "inbox":
        check_inbox(args.address)
    elif args.command == "read":
        read_message(args.address, args.msg_id)
    elif args.command in ("list", "ls"):
        list_emails(active_only=args.active)
    elif args.command == "check-all":
        check_all()
    elif args.command == "purge":
        purge()
    elif args.command == "domains":
        print(json.dumps({"guerrilla_domains": GUERRILLA_DOMAINS}, indent=2))


if __name__ == "__main__":
    main()
