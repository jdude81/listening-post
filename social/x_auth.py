#!/usr/bin/env python3
"""One-time X sign-in for UAPdate's poster. Run it on your own computer, not in GitHub.

    python3 x_auth.py

X apps created on or after Dec 1, 2026 can't use the old OAuth 1.0a keys, so the poster signs
in with OAuth 2.0. This script does the sign-in once:
  1. asks for the app's Client ID (X Developer Console > your app > Keys and tokens);
  2. opens X in your browser so you can allow the app to post for the UAPdate account;
  3. catches X's answer on http://127.0.0.1:8765/callback (the app's callback URL must be exactly
     that, and its type "Native app");
  4. prints the three values to save as repository secrets in jdude81/listening-post:
     X_CLIENT_ID, X_REFRESH_TOKEN and X_TOKEN_KEY (a random key the poster uses to keep the
     renewed sign-in encrypted in the repo; X issues a new refresh token on every use).
Nothing is sent anywhere except to X. Standard library only.
"""
import base64, hashlib, http.server, json, secrets, sys, threading, urllib.error, urllib.parse, urllib.request, webbrowser

REDIRECT = "http://127.0.0.1:8765/callback"
SCOPES = "tweet.read tweet.write users.read media.write offline.access"
AUTHORIZE, TOKEN = "https://x.com/i/oauth2/authorize", "https://api.x.com/2/oauth2/token"


def main():
    client_id = (sys.argv[1] if len(sys.argv) > 1 else input("Paste the app's Client ID: ")).strip()
    if not client_id:
        sys.exit("No Client ID given.")
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    state = secrets.token_urlsafe(16)
    url = AUTHORIZE + "?" + urllib.parse.urlencode({
        "response_type": "code", "client_id": client_id, "redirect_uri": REDIRECT, "scope": SCOPES,
        "state": state, "code_challenge": challenge, "code_challenge_method": "S256"})
    got = {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            if not urllib.parse.urlparse(self.path).path.startswith("/callback"):
                self.send_response(404); self.end_headers(); return
            got.update({k: v[0] for k, v in q.items()})
            self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8"); self.end_headers()
            ok = "code" in got and got.get("state") == state
            self.wfile.write(("<h2>Done. You can close this tab and go back to Terminal.</h2>" if ok else
                              "<h2>Sign-in did not finish. Go back to Terminal.</h2>").encode())
            threading.Thread(target=self.server.shutdown, daemon=True).start()

        def log_message(self, *a):
            pass

    server = http.server.HTTPServer(("127.0.0.1", 8765), Handler)
    print("\nOpening X in your browser. Sign in as the UAPdate account if asked, then click Authorize app.")
    print(f"If no browser opens, paste this address into one:\n\n{url}\n")
    webbrowser.open(url)
    server.serve_forever()
    if got.get("state") != state or "code" not in got:
        sys.exit(f"Sign-in did not finish: {got.get('error_description') or got.get('error') or 'no code came back'}")
    body = urllib.parse.urlencode({"code": got["code"], "grant_type": "authorization_code", "client_id": client_id,
                                   "redirect_uri": REDIRECT, "code_verifier": verifier}).encode()
    req = urllib.request.Request(TOKEN, data=body, method="POST")
    req.add_header("Content-Type", "application/x-www-form-urlencoded")
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            tok = json.loads(r.read())
    except urllib.error.HTTPError as err:
        sys.exit(f"X refused the sign-in: {err.code} {err.read().decode(errors='replace')[:300]}")
    if "refresh_token" not in tok:
        sys.exit("X gave no refresh token; check that the app type is Native app.")
    print("Signed in. Save these three repository secrets at")
    print("https://github.com/jdude81/listening-post/settings/secrets/actions (New repository secret):\n")
    print(f"  X_CLIENT_ID      {client_id}")
    print(f"  X_REFRESH_TOKEN  {tok['refresh_token']}")
    print(f"  X_TOKEN_KEY      {secrets.token_urlsafe(32)}\n")
    print("Don't share them anywhere else. Then tell Claude it's done.")


if __name__ == "__main__":
    main()
