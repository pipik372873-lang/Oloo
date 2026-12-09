import re
import json
from pathlib import Path
from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.textinput import TextInput
from kivy.uix.popup import Popup
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView
from kivy.utils import platform

Window.clearcolor = (0.07, 0.07, 0.09, 1)

DEFAULT_DARK_PLUGIN = """<!DOCTYPE html>
<html>
<head>
<title>DarkWeb Mobile</title>
<style>
  html { filter: invert(90%) hue-rotate(180deg) !important; background: #111 !important; }
  img, video { filter: invert(100%) hue-rotate(180deg) !important; }
</style>
</head>
<body style="background:#18181b;color:#fff;font-family:sans-serif;padding:20px;">
  <h2>DarkWeb активен</h2>
  <p>Однофайловый HTML-плагин работает на Android!</p>
</body>
</html>"""


class JustBrowserAndroid(App):
    def build(self):
        self.base_dir = Path(self.user_data_dir)
        self.plugins_dir = self.base_dir / "plugins"
        self.plugins_dir.mkdir(parents=True, exist_ok=True)
        self.data_file = self.base_dir / "jb_mobile.json"

        if not any(self.plugins_dir.glob("*.html")):
            (self.plugins_dir / "DarkWeb.html").write_text(DEFAULT_DARK_PLUGIN, encoding="utf-8")

        if not self.data_file.exists():
            self.data_file.write_text(json.dumps({"bookmarks": [], "disabled": []}), encoding="utf-8")

        self.state = json.loads(self.data_file.read_text(encoding="utf-8"))
        self.webview = None

        root = BoxLayout(orientation="vertical")

        top_bar = BoxLayout(size_hint_y=None, height="48dp", padding="4dp", spacing="4dp")
        btn_back = Button(text="<", size_hint_x=None, width="40dp", background_color=(0.18, 0.18, 0.24, 1))
        btn_back.bind(on_release=lambda _: self.go_back())

        self.url_input = TextInput(
            hint_text="Google или адрес сайта...",
            multiline=False,
            background_color=(0.14, 0.14, 0.18, 1),
            foreground_color=(1, 1, 1, 1),
            padding=[10, 10]
        )
        self.url_input.bind(on_text_validate=lambda _: self.load_input())

        btn_go = Button(text="Go", size_hint_x=None, width="46dp", background_color=(0.39, 0.4, 0.95, 1))
        btn_go.bind(on_release=lambda _: self.load_input())

        btn_plugins = Button(text="HTML", size_hint_x=None, width="56dp", background_color=(0.18, 0.18, 0.24, 1))
        btn_plugins.bind(on_release=lambda _: self.open_plugins_popup())

        top_bar.add_widget(btn_back)
        top_bar.add_widget(self.url_input)
        top_bar.add_widget(btn_go)
        top_bar.add_widget(btn_plugins)
        root.add_widget(top_bar)

        self.web_placeholder = BoxLayout()
        root.add_widget(self.web_placeholder)

        if platform == "android":
            Clock.schedule_once(self.init_android_webview, 0.5)
        else:
            self.web_placeholder.add_widget(Label(text="Android WebView запустится на смартфоне (.apk)"))

        return root

    def init_android_webview(self, dt):
        from jnius import autoclass
        from android.runnable import run_on_ui_thread

        WebView = autoclass("android.webkit.WebView")
        WebViewClient = autoclass("android.webkit.WebViewClient")
        PythonActivity = autoclass("org.kivy.android.PythonActivity")
        ViewGroupLayoutParams = autoclass("android.view.ViewGroup$LayoutParams")

        @run_on_ui_thread
        def setup():
            activity = PythonActivity.mActivity
            self.webview = WebView(activity)
            settings = self.webview.getSettings()
            settings.setJavaScriptEnabled(True)
            settings.setDomStorageEnabled(True)
            self.webview.setWebViewClient(WebViewClient())
            params = ViewGroupLayoutParams(-1, -1)
            activity.addContentView(self.webview, params)
            self.webview.setY(140)
            self.webview.loadUrl("https://www.google.com")

        setup()

    def load_input(self):
        text = self.url_input.text.strip()
        if not text:
            return
        if "." in text and " " not in text:
            url = text if text.startswith(("http://", "https://")) else "https://" + text
        else:
            url = f"https://www.google.com/search?q={text}"

        if platform == "android" and self.webview:
            from android.runnable import run_on_ui_thread

            @run_on_ui_thread
            def go():
                self.webview.loadUrl(url)
                Clock.schedule_once(lambda _: self.inject_active_plugins(), 1.5)

            go()

    def go_back(self):
        if platform == "android" and self.webview:
            from android.runnable import run_on_ui_thread

            @run_on_ui_thread
            def back():
                if self.webview.canGoBack():
                    self.webview.goBack()

            back()

    def inject_active_plugins(self):
        if platform != "android" or not self.webview:
            return
        from android.runnable import run_on_ui_thread

        disabled = self.state.get("disabled", [])
        js_bundle = ""
        for f in sorted(self.plugins_dir.glob("*.html")):
            if f.name in disabled:
                continue
            raw = f.read_text(encoding="utf-8", errors="ignore")
            styles = "\n".join(re.findall(r"<style[^>]*>(.*?)</style>", raw, re.IGNORECASE | re.DOTALL))
            scripts = "\n".join(re.findall(r"<script[^>]*>(.*?)</script>", raw, re.IGNORECASE | re.DOTALL))
            if styles.strip():
                js_bundle += f"var s=document.createElement('style');s.textContent={json.dumps(styles)};document.documentElement.appendChild(s);"
            if scripts.strip():
                js_bundle += f"(function(){{{scripts}}})();"

        if js_bundle:
            @run_on_ui_thread
            def run_js():
                self.webview.evaluateJavascript(js_bundle, None)

            run_js()

    def open_plugins_popup(self):
        box = BoxLayout(orientation="vertical", spacing="8dp", padding="10dp")
        scroll = ScrollView()
        lst = BoxLayout(orientation="vertical", size_hint_y=None, spacing="6dp")
        lst.bind(minimum_height=lst.setter("height"))

        disabled = self.state.setdefault("disabled", [])
        for f in sorted(self.plugins_dir.glob("*.html")):
            enabled = f.name not in disabled
            btn = Button(
                text=f"{'ON' if enabled else 'OFF'} | {f.name}",
                size_hint_y=None,
                height="44dp"
            )
            btn.bind(on_release=lambda inst, fn=f.name: self.toggle_plugin(fn, popup))
            lst.add_widget(btn)

        scroll.add_widget(lst)
        box.add_widget(scroll)

        close_btn = Button(text="Закрыть и применить", size_hint_y=None, height="44dp")
        box.add_widget(close_btn)

        popup = Popup(title="HTML-плагины JustBrowser", content=box, size_hint=(0.9, 0.7))
        close_btn.bind(on_release=lambda _: (popup.dismiss(), self.inject_active_plugins()))
        popup.open()

    def toggle_plugin(self, filename, popup):
        disabled = self.state.setdefault("disabled", [])
        if filename in disabled:
            disabled.remove(filename)
        else:
            disabled.append(filename)
        self.data_file.write_text(json.dumps(self.state), encoding="utf-8")
        popup.dismiss()
        self.open_plugins_popup()


if __name__ == "__main__":
    JustBrowserAndroid().run()
