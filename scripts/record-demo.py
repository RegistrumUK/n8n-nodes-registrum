"""Record the n8n verification demo video: one continuous take, real n8n, real APIs.

Starts a CLEAN n8n (own data folder, own ports, so it never touches an instance you use),
installs n8n-nodes-registrum from npm through the UI, and walks the five steps n8n's
reviewers ask for. Playwright records the page; there is no voiceover, so on-screen captions
carry the narration and a cursor overlay makes the mouse visible.

    pip install playwright && python -m playwright install chromium
    $env:REGISTRUM_API_KEY = "..."          # PowerShell; Anthropic key falls back to secret.py
    python scripts/record-demo.py [--out DIR] [--keep] [--no-agent]

Nothing is mocked. Keys are typed into masked fields and never printed. See docs/03-DEMO-SCRIPT.md.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

PORT, BROKER_PORT = 5690, 5691
BASE = f"http://localhost:{PORT}"
N8N_VERSION = "2.40.7"
PACKAGE = "n8n-nodes-registrum@0.1.1"
OWNER = {"email": "demo@registrum.co.uk", "firstName": "Registrum", "lastName": "Demo",
         "password": "DemoOnly2026x"}
VIEWPORT = {"width": 1600, "height": 900}

INIT_JS = """
(() => {
  if (window.__demoInit) return; window.__demoInit = true;
  const boot = () => {
    const root = document.documentElement;
    const cur = document.createElement('div');
    cur.style.cssText = 'position:fixed;left:0;top:0;z-index:2147483647;pointer-events:none;';
    cur.innerHTML = '<svg width="26" height="26" viewBox="0 0 24 24"><path d="M3 2l7 19 3-8 8-3z" fill="#111" stroke="#fff" stroke-width="1.6" stroke-linejoin="round"/></svg>';
    root.appendChild(cur);
    const cap = document.createElement('div');
    cap.style.cssText = 'position:fixed;left:50%;top:5px;transform:translateX(-50%);z-index:2147483647;pointer-events:none;background:rgba(17,24,39,.94);color:#fff;font:600 16px/1.3 system-ui,Segoe UI,sans-serif;padding:7px 18px;border-radius:999px;box-shadow:0 2px 10px rgba(0,0,0,.35);white-space:nowrap;display:none;';
    root.appendChild(cap);
    addEventListener('mousemove', e => { cur.style.transform = 'translate(' + e.clientX + 'px,' + e.clientY + 'px)'; }, true);
    addEventListener('mousedown', e => {
      const r = document.createElement('div');
      r.style.cssText = 'position:fixed;z-index:2147483646;pointer-events:none;width:34px;height:34px;border-radius:50%;border:3px solid #ff6d5a;left:' + (e.clientX - 17) + 'px;top:' + (e.clientY - 17) + 'px;transition:all .45s ease-out;opacity:.9;';
      root.appendChild(r);
      requestAnimationFrame(() => { r.style.transform = 'scale(1.9)'; r.style.opacity = '0'; });
      setTimeout(() => r.remove(), 600);
    }, true);
    window.__caption = t => { cap.textContent = t || ''; cap.style.display = t ? 'block' : 'none'; };
  };
  if (document.documentElement) boot(); else addEventListener('DOMContentLoaded', boot);
})();
"""


def secret(env_name, vault_name):
    if os.environ.get(env_name):
        return os.environ[env_name]
    out = subprocess.run([sys.executable, str(Path.home() / ".claude" / "secret.py"), "get", vault_name],
                         capture_output=True, text=True)
    if out.returncode != 0 or not out.stdout.strip():
        sys.exit(f"{env_name} is not set and secret.py could not supply {vault_name!r}")
    return out.stdout.strip()


def http(path, payload=None):
    req = urllib.request.Request(BASE + path, data=json.dumps(payload).encode() if payload else None,
                                 headers={"Content-Type": "application/json"})
    return urllib.request.urlopen(req, timeout=10).read()


def start_n8n(data_dir):
    """Clean n8n on its own ports. Windows' tar.exe must win over Git Bash's GNU tar, which
    reads 'C:\\...' as host:path and makes the community-node install fail."""
    env = dict(os.environ)
    env["PATH"] = r"C:\WINDOWS\System32" + os.pathsep + env["PATH"]
    env.update({"N8N_USER_FOLDER": str(data_dir), "N8N_PORT": str(PORT),
                "N8N_RUNNERS_BROKER_PORT": str(BROKER_PORT), "N8N_DIAGNOSTICS_ENABLED": "false",
                "N8N_VERSION_NOTIFICATIONS_ENABLED": "false", "N8N_PERSONALIZATION_ENABLED": "false",
                "N8N_TEMPLATES_ENABLED": "false", "N8N_SECURE_COOKIE": "false",
                # Skips n8n's fetch of its own verified-package catalogue after an install: ~35 s of
                # dead air on the recording, unrelated to how our (unverified) package installs.
                "N8N_VERIFIED_PACKAGES_ENABLED": "false"})
    log = open(Path(data_dir).parent / "n8n.log", "w")
    proc = subprocess.Popen(["npx", "-y", f"n8n@{N8N_VERSION}", "start"], env=env, stdout=log,
                            stderr=subprocess.STDOUT, shell=True)
    # /healthz answers before the editor is initialised; /rest/settings only once it really is.
    for _ in range(120):
        try:
            if "showSetupOnFirstLoad" in http("/rest/settings").decode():
                break
        except Exception:
            pass
        time.sleep(3)
    else:
        stop_n8n(proc)
        sys.exit("n8n did not come up; see n8n.log")
    http("/rest/owner/setup", OWNER)
    return proc


def stop_n8n(proc):
    subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True)


def login_state(p, path):
    b = p.chromium.launch()
    ctx = b.new_context(viewport=VIEWPORT)
    pg = ctx.new_page()
    pg.goto(BASE + "/signin")
    pg.locator("input[type=email], input[name=emailOrLdapLoginId]").first.fill(OWNER["email"])
    pg.locator("input[type=password]").fill(OWNER["password"])
    pg.keyboard.press("Enter")
    pg.wait_for_url("**/home/**", timeout=20000)
    ctx.storage_state(path=str(path))
    b.close()


class Take:
    """One continuous page recording plus a human-paced action vocabulary."""

    def __init__(self, pg):
        self.pg, self.t0, self.marks = pg, time.time(), []

    def mark(self, label):
        s = round(time.time() - self.t0, 1)
        self.marks.append((s, label))
        print(f"[{int(s // 60)}:{s % 60:04.1f}] {label}", flush=True)

    def caption(self, text):
        self.pg.evaluate("t => window.__caption && window.__caption(t)", text)

    def wait(self, sec):
        self.pg.wait_for_timeout(int(sec * 1000))

    def click(self, loc, after=0.5):
        loc.wait_for(state="visible", timeout=30000)
        box = loc.bounding_box()
        x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
        self.pg.mouse.move(x, y, steps=14)
        self.wait(0.15)
        self.pg.mouse.click(x, y)
        self.wait(after)

    def type(self, text, delay=45):
        self.pg.keyboard.type(text, delay=delay)

    def fill_masked(self, text):
        """Paste into the (masked) key field: a 40-char key typed key by key would waste 2s."""
        field = self.pg.locator("input[type=password]").first
        field.wait_for(state="visible")
        self.click(field, after=0.3)
        field.fill(text)

    def set_field(self, test_id, text):
        box = self.pg.locator(f"[data-test-id={test_id}] input")
        self.click(box, after=0.2)
        self.pg.keyboard.press("Control+A")
        self.type(text)
        self.wait(1.3)  # n8n debounces parameter edits; executing sooner sends a partial value

    def pick_operation(self, name):
        self.click(self.pg.locator("[data-test-id=parameter-input-operation]"))
        self.click(self.pg.get_by_role("option", name=name, exact=True), after=0.6)

    def execute_step(self, hold):
        toasts = self.pg.locator("text=Node executed successfully")
        before = toasts.count()
        self.click(self.pg.locator("[data-test-id=node-execute-button]").first, after=0.2)
        deadline = time.time() + 45
        while toasts.count() <= before and time.time() < deadline:
            self.wait(0.3)
        self.wait(hold)

    def scroll_output(self, px, seconds):
        self.pg.mouse.move(1290, 480, steps=8)
        steps = max(1, int(seconds / 0.25))
        for _ in range(steps):
            self.pg.mouse.wheel(0, px / steps)
            self.wait(0.25)

    def rename_node(self, name):
        self.click(self.pg.locator("[data-test-id=node-title-container]"), after=0.3)
        self.pg.keyboard.press("Control+A")
        self.type(name, delay=35)
        self.pg.keyboard.press("Enter")
        self.wait(0.5)

    def let_model_define(self, param):
        self.pg.locator(f"[data-test-id=parameter-input-{param}]").hover()
        self.wait(0.4)
        self.click(self.pg.locator("[data-test-id=from-ai-override-button]"), after=0.6)

    def close_ndv(self):
        for _ in range(3):
            if not self.pg.locator("[data-test-id=ndv-close-button]").count():
                return
            self.click(self.pg.locator("[data-test-id=ndv-close-button]"), after=0.6)


def step_install(t):
    pg = t.pg
    t.caption("1/5  Install n8n-nodes-registrum@0.1.1 from npm (Settings > Community nodes)")
    t.wait(2.0)
    t.click(pg.locator("[data-test-id=main-sidebar-settings]"))
    t.click(pg.get_by_text("Community nodes", exact=True).last, after=1.0)
    t.click(pg.get_by_role("button", name="Install a community node"), after=0.6)
    t.click(pg.get_by_placeholder("e.g. n8n-nodes-chatwork"), after=0.2)
    t.type(PACKAGE)
    t.wait(0.5)
    t.click(pg.get_by_text("I understand the risks", exact=False), after=0.8)
    t.click(pg.locator("[data-test-id=install-community-package-button]"), after=0.3)
    t.caption("1/5  Installing: n8n downloads the package from npm and loads the node")
    # The POST returns after ~15 s; with the verified catalogue enabled n8n then spends ~30 s more before the dialog closes.
    pg.get_by_text("Install community nodes").wait_for(state="hidden", timeout=240000)
    pg.get_by_text("v0.1.1").first.wait_for(state="visible", timeout=30000)
    t.caption("1/5  Installed: n8n-nodes-registrum v0.1.1")
    t.wait(2.5)
    t.mark("installed, list shows v0.1.1")
    t.click(pg.get_by_text("Settings", exact=True).first, after=1.2)  # back to the main sidebar


def step_workflow(t):
    pg = t.pg
    t.caption("2/5  Create a workflow and insert the Registrum node")
    t.click(pg.locator("[data-test-id=universal-add]"), after=0.5)
    t.click(pg.get_by_text("New workflow", exact=True), after=1.2)
    t.click(pg.locator("[data-test-id=canvas-plus-button]"), after=0.6)
    t.type("manual")
    t.wait(0.7)
    pg.keyboard.press("Enter")
    t.wait(1.2)
    t.click(pg.locator("[data-test-id=canvas-handle-plus]").first, after=0.6)
    t.type("Registrum")
    t.wait(1.0)
    pg.keyboard.press("Enter")
    t.wait(3.5)  # the panel lists all nine actions and "Package version 0.1.1"
    t.mark("node panel: actions + package version")
    t.click(pg.get_by_text("Search for a company by name").first, after=1.2)
    t.mark("node inserted")


def step_credential(t):
    pg = t.pg
    t.caption("3/5  Credential: the API key field is masked, and n8n runs the credential test")
    t.click(pg.get_by_text("Connect to Registrum"), after=1.0)
    t.fill_masked(secret("REGISTRUM_API_KEY", "registrum"))
    t.wait(2.0)
    t.click(pg.get_by_role("button", name="Save"), after=2.0)
    t.click(pg.locator("[data-test-id=credential-edit-button]"), after=1.0)
    pg.locator("[data-test-id=credentials-config-container-test-success]").wait_for(timeout=20000)
    t.wait(2.5)
    t.mark("credential test passed")
    t.click(pg.get_by_role("button", name="Retry"), after=2.5)
    t.click(pg.locator('button[aria-label="Close this dialog"]'), after=0.8)


def step_actions(t):
    pg = t.pg
    t.caption("4/5  Common actions - Search: 'rebellion developments'")
    t.click(pg.get_by_placeholder("rebellion developments"), after=0.2)
    t.type("rebellion developments")
    t.wait(1.3)
    t.execute_step(hold=3.5)
    t.mark("search done")

    t.caption("4/5  Get Everything (profile, directors, PSC, financials, ECCTA in one call) - Rebellion Developments")
    t.pick_operation("Get Everything")
    t.set_field("parameter-input-companyNumber", "02770940")
    t.execute_step(hold=3.0)
    t.scroll_output(700, 2.0)
    t.mark("get everything done")

    t.caption("4/5  Get Ownership Chain - Nando's (02580031): four companies deep, ends at a named person")
    t.pick_operation("Get Ownership Chain")
    t.set_field("parameter-input-companyNumber", "02580031")
    t.execute_step(hold=0.5)
    t.click(pg.get_by_text("JSON", exact=True).last, after=0.8)
    t.scroll_output(4200, 6.0)
    t.mark("ownership chain done")

    t.caption("4/5  Get Identity Verification Status - 03127254: seven directors, all due 2026-12-01")
    t.pick_operation("Get Identity Verification Status")
    t.set_field("parameter-input-companyNumber", "03127254")
    t.execute_step(hold=3.5)
    t.mark("identity verification done")

    t.caption("4/5  Get Financials - 00034603: parsed accounts, turnover GBP 13,438,261")
    t.pick_operation("Get Financials")
    t.set_field("parameter-input-companyNumber", "00034603")
    t.execute_step(hold=4.0)
    t.mark("financials done")
    t.close_ndv()
    pg.keyboard.press("Control+s")
    t.wait(1.0)


def add_tool(t, operation, param, name):
    pg = t.pg
    agent = pg.locator("[data-test-id=canvas-node]").filter(has_text="AI Agent").first
    box = agent.bounding_box()
    pg.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2, steps=14)
    pg.mouse.dblclick(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    t.wait(1.2)
    t.click(pg.locator("[data-test-id=add-subnode-ai_tool-0]"), after=0.8)
    t.type("Registrum")
    t.wait(1.0)
    pg.keyboard.press("Enter")
    t.wait(1.8)
    t.pick_operation(operation)
    t.let_model_define(param)
    t.rename_node(name)
    t.wait(1.0)
    pg.keyboard.press("Escape")
    t.wait(1.0)


def step_agent(t):
    pg = t.pg
    t.caption("5/5  Registrum as an AI Agent tool: chat trigger + AI Agent + Anthropic model")
    t.click(pg.locator("[data-test-id=universal-add]"), after=0.5)
    t.click(pg.get_by_text("New workflow", exact=True), after=1.2)
    t.click(pg.locator("[data-test-id=canvas-plus-button]"), after=0.6)
    t.type("chat")
    t.wait(0.8)
    pg.keyboard.press("Enter")
    t.wait(0.8)
    t.click(pg.get_by_text("On new Chat event"), after=1.2)
    pg.keyboard.press("Escape")
    t.wait(0.6)
    t.click(pg.locator("[data-test-id=canvas-handle-plus]").first, after=0.6)
    t.type("AI Agent")
    t.wait(0.8)
    pg.keyboard.press("Enter")
    t.wait(1.8)
    t.click(pg.locator("[data-test-id=add-subnode-ai_languageModel-0]"), after=0.8)
    t.type("Anthropic")
    t.wait(0.8)
    pg.keyboard.press("Enter")
    t.wait(1.8)
    t.click(pg.get_by_text("Connect to Anthropic"), after=1.0)
    t.fill_masked(secret("ANTHROPIC_API_KEY", "anthropic"))
    t.wait(1.0)
    t.click(pg.get_by_role("button", name="Save"), after=2.0)
    t.close_ndv()
    t.mark("agent + model ready")

    t.caption("5/5  Add the Registrum tool twice: Search, and Get Ownership Chain (model fills the inputs)")
    add_tool(t, "Search", "query", "Search companies")
    add_tool(t, "Get Ownership Chain", "companyNumber", "Ownership chain")
    t.mark("both tools attached")

    t.caption("5/5  Ask the agent: Who owns Nando's?")
    t.click(pg.locator("[data-test-id=workflow-chat-button]"), after=1.2)
    t.click(pg.get_by_placeholder("Type message"), after=0.3)
    t.type("Who owns Nando's?", delay=60)
    t.wait(0.6)
    pg.keyboard.press("Enter")
    pg.locator("text=/Success in/").first.wait_for(timeout=120000)
    t.wait(9.0)
    t.mark("agent answered")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(Path.home() / "Videos" / "registrum-n8n-demo"))
    ap.add_argument("--keep", action="store_true", help="leave n8n running afterwards")
    ap.add_argument("--no-agent", action="store_true")
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="registrum-demo-"))
    proc = start_n8n(work / "n8n-home")
    marks = []
    try:
        with sync_playwright() as p:
            state = work / "state.json"
            login_state(p, state)
            b = p.chromium.launch()
            ctx = b.new_context(viewport=VIEWPORT, storage_state=str(state), record_video_dir=str(work / "video"),
                                record_video_size=VIEWPORT)
            ctx.add_init_script(INIT_JS)
            pg = ctx.new_page()
            t = Take(pg)
            pg.goto(BASE + "/home/workflows")
            pg.wait_for_selector("[data-test-id=main-sidebar-settings]")
            try:
                step_install(t)
                step_workflow(t)
                step_credential(t)
                step_actions(t)
                if not args.no_agent:
                    step_agent(t)
                t.caption("")
                t.wait(1.5)
            finally:
                marks = t.marks
                total = round(time.time() - t.t0, 1)
                video = pg.video
                ctx.close()
                b.close()
                stamp = time.strftime("%Y%m%d-%H%M%S")
                dest = out / f"registrum-n8n-demo-{stamp}.webm"
                shutil.copy(video.path(), dest)
                (out / f"registrum-n8n-demo-{stamp}.marks.json").write_text(
                    json.dumps({"total_seconds": total, "marks": marks}, indent=1))
                print(f"TOTAL {int(total // 60)}:{total % 60:04.1f}")
                print("VIDEO", dest)
    finally:
        if not args.keep:
            stop_n8n(proc)


if __name__ == "__main__":
    main()
