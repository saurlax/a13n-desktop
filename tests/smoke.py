"""Exercise HUI's authenticated plugin loader and the native pin state on macOS and Windows."""

import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, sleep

from a13n_desktop.cli import run


def native_pinned(window):
    if sys.platform == "win32":
        return bool(window.native.TopMost)
    return bool(window.native.level())


def check(window):
    try:
        if not window.events.loaded.wait(30):
            raise TimeoutError("WebView did not load")
        assert window.run_js("window.a13nDesktop?.platform") == sys.platform
        layout = "standalone" if sys.platform == "win32" else "integrated"
        assert window.run_js("window.a13nDesktop?.titlebar?.layout") == layout
        wait_for(
            lambda: window.run_js("""
              document.querySelector('[data-harness-region="shell"]')?.dataset.titlebarLayout
            """) == layout
        )
        # run_js executes the script directly. evaluate_js requires unsafe-eval.
        wait_for(
            lambda: window.run_js("""
          window.pluginUrl = performance.getEntriesByType("resource").find(({name}) =>
            name.includes("/a13n-desktop/assets/") && name.endsWith("/index.js"))?.name
        """)
        )
        window.run_js("""
          import(window.pluginUrl).then(({default: app}) => {
            window.testToggle = app.exports.find(e => e.capability === "window.togglePin").handler;
          })
        """)
        wait_for(lambda: window.run_js("typeof window.testToggle === 'function'"))
        for pinned in (True, False):
            window.run_js(
                "window.result = null; window.testToggle().then(v => window.result = v)"
            )
            wait_for(
                lambda expected=pinned: (
                    window.run_js("window.result") is expected
                    and native_pinned(window) is expected
                )
            )
        results.append(True)
    finally:
        window.destroy()


def wait_for(predicate):
    deadline = monotonic() + 15
    while not predicate():
        if monotonic() > deadline:
            raise TimeoutError(
                "Desktop plugin or native window did not reach the expected state"
            )
        sleep(0.1)


results = []
with TemporaryDirectory() as profile:
    root = Path(profile)
    (root / "a13n-harness-ui.yaml").write_text(
        "browser:\n  mode: disabled\n", encoding="utf-8"
    )
    run(root, on_start=check)
if not results:
    raise SystemExit("Window test failed")
print("HUI rendered the desktop titlebar, loaded the plugin and the native window pinned and unpinned.")
