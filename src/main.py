import ctypes
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import psutil
from PySide6.QtCore import Qt, QTimer, QUrl, QObject, Signal
from PySide6.QtGui import QDesktopServices, QFont, QIcon
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QFileDialog, QFrame, QHBoxLayout, QLabel,
    QLineEdit, QListWidget, QMainWindow, QMessageBox, QPlainTextEdit,
    QProgressBar, QPushButton, QStackedWidget, QVBoxLayout, QWidget
)

import nexus_services as services

APP_NAME = "7TP Nexus Strap"

try:
    from pynput import keyboard
except Exception:
    keyboard = None


class HotkeyBridge(QObject):
    right_shift = Signal()


class CompanionOverlay(QWidget):
    """Separate desktop overlay; it does not inject into or modify Roblox."""
    def __init__(self, open_main):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self.setFixedWidth(330)
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(10)
        top = QHBoxLayout()
        brand = QLabel("NEXUS  /  COMPANION")
        brand.setStyleSheet("color:#B69AFF;font-size:10px;font-weight:900;letter-spacing:1px;")
        top.addWidget(brand)
        top.addStretch()
        close = QPushButton("×")
        close.setFixedSize(28, 28)
        close.clicked.connect(self.hide)
        top.addWidget(close)
        root.addLayout(top)
        title = QLabel("Your game. Your setup.")
        title.setStyleSheet("font-size:19px;font-weight:800;color:white;")
        root.addWidget(title)
        copy = QLabel("Quick access while Roblox is open. This is a separate desktop companion, not an injected Roblox menu.")
        copy.setWordWrap(True)
        copy.setStyleSheet("color:#B9B1CC;font-size:11px;")
        root.addWidget(copy)
        self.game_status = QLabel("Checking Roblox…")
        self.game_status.setStyleSheet("color:#D7C9FF;background:#211A35;border:1px solid #47346D;border-radius:8px;padding:9px;font-weight:700;")
        root.addWidget(self.game_status)
        launch = QPushButton("OPEN NEXUS STRAP")
        launch.setStyleSheet("color:white;background:#7046CB;border:1px solid #986FFF;border-radius:8px;padding:10px;font-weight:900;")
        launch.clicked.connect(open_main)
        root.addWidget(launch)
        hint = QLabel("RIGHT SHIFT  •  TOGGLE PANEL")
        hint.setStyleSheet("color:#82789C;font-size:9px;font-weight:800;letter-spacing:1px;")
        root.addWidget(hint)
        self.setStyleSheet("QWidget {background:#11101D;color:#F5F1FF;border:1px solid #7650C9;border-radius:14px;} QPushButton {background:#242035;color:#D8CCF7;border:0;border-radius:7px;padding:6px;}")

    def refresh_game_status(self):
        running = any((p.info.get("name") or "").lower() in {"robloxplayerbeta.exe", "robloxplayer.exe"} for p in psutil.process_iter(["name"]))
        self.game_status.setText("ROBLOX RUNNING" if running else "ROBLOX NOT DETECTED")

    def toggle(self):
        if self.isVisible():
            self.hide()
            return
        self.refresh_game_status()
        screen = QApplication.primaryScreen()
        if screen:
            area = screen.availableGeometry()
            self.move(area.right() - self.width() - 24, area.top() + 70)
        self.show()
        self.raise_()


def resource_path(relative_path):
    """Resolve bundled assets in development and PyInstaller builds."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))
    return base / relative_path


def find_ffmpeg():
    """Prefer the FFmpeg executable bundled into the packaged Windows app."""
    candidates = []
    if getattr(sys, "frozen", False):
        candidates.append(Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent)) / "ffmpeg" / "ffmpeg.exe")
    else:
        candidates.append(Path(__file__).resolve().parents[1] / "vendor" / "ffmpeg" / "ffmpeg.exe")
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    # Developer fallback; release builds are expected to include the bundled binary.
    return shutil.which("ffmpeg") or shutil.which("ffmpeg.exe")


def button(text, callback, primary=False):
    item = QPushButton(text)
    item.setObjectName("primaryButton" if primary else "actionButton")
    item.setCursor(Qt.CursorShape.PointingHandCursor)
    item.clicked.connect(callback)
    return item


def panel():
    item = QFrame()
    item.setObjectName("card")
    return item


class NexusWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        services.ensure_dirs()
        self.capture_process = None
        self.capture_log = None
        self.nav_buttons = []
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(QIcon(str(resource_path("assets/nexus-icon.svg"))))
        self.resize(1160, 760)
        self.setMinimumSize(900, 620)

        root = QWidget()
        outer = QHBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(238)
        side = QVBoxLayout(sidebar)
        side.setContentsMargins(18, 24, 18, 18)
        side.setSpacing(8)
        logo = QLabel()
        logo.setObjectName("logoImage")
        logo.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        logo.setPixmap(QIcon(str(resource_path("assets/nexus-logo.svg"))).pixmap(190, 64))
        brand = QLabel("NEXUS STRAP")
        brand.setObjectName("brand")
        tagline = QLabel("PLAY. CREATE. OPTIMIZE.")
        tagline.setObjectName("tagline")
        side.addWidget(logo)
        side.addWidget(brand)
        side.addWidget(tagline)
        side.addSpacing(22)

        self.pages = QStackedWidget()
        self.page_specs = [
            ("Dashboard", "Your gaming toolkit, in one place."),
            ("Nexus Boost", "Read-only system monitoring."),
            ("Nexus Capture", "Record the Roblox game window with FFmpeg."),
            ("Nexus Packs", "Import and organize local texture assets."),
            ("Nexus Skies", "Create local sky presets from images."),
            ("FastFlag Studio", "Edit and export a JSON settings file."),
            ("Nexus Profiles", "Save and reload your Nexus configuration."),
            ("Nexus Launcher", "Roblox Player, Studio and install status."),
            ("Nexus Mods", "Import and organize local customization assets."),
        ]
        for index, (name, _) in enumerate(self.page_specs):
            nav = QPushButton(("⌂   " if index == 0 else "✦   ") + name)
            nav.setObjectName("navButton")
            nav.setCheckable(True)
            nav.setCursor(Qt.CursorShape.PointingHandCursor)
            nav.clicked.connect(lambda checked=False, i=index: self.open_page(i))
            side.addWidget(nav)
            self.nav_buttons.append(nav)
        side.addStretch()
        footer = QLabel("BY 7TPCLAN\nDeveloper: ThunderPainYT")
        footer.setObjectName("footer")
        side.addWidget(footer)
        outer.addWidget(sidebar)

        content = QWidget()
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(30, 26, 30, 26)
        content_layout.setSpacing(18)
        header = QHBoxLayout()
        heading_stack = QVBoxLayout()
        self.page_title = QLabel("Dashboard")
        self.page_title.setObjectName("pageTitle")
        self.page_subtitle = QLabel(self.page_specs[0][1])
        self.page_subtitle.setObjectName("muted")
        heading_stack.addWidget(self.page_title)
        heading_stack.addWidget(self.page_subtitle)
        header.addLayout(heading_stack)
        header.addStretch()
        status = QLabel("WINDOWS • FOUNDATION")
        status.setObjectName("status")
        header.addWidget(status, alignment=Qt.AlignmentFlag.AlignVCenter)
        content_layout.addLayout(header)

        self.pages.addWidget(self.build_dashboard())
        self.pages.addWidget(self.build_boost())
        self.pages.addWidget(self.build_capture())
        self.pages.addWidget(self.build_packs())
        self.pages.addWidget(self.build_skies())
        self.pages.addWidget(self.build_flags())
        self.pages.addWidget(self.build_profiles())
        self.pages.addWidget(self.build_launcher())
        self.pages.addWidget(self.build_mods())
        content_layout.addWidget(self.pages, 1)
        outer.addWidget(content, 1)
        self.setCentralWidget(root)
        self.setStyleSheet(self.stylesheet())

        self.companion_overlay = CompanionOverlay(self.show_from_overlay)
        self.hotkey_bridge = HotkeyBridge()
        self.hotkey_bridge.right_shift.connect(self.companion_overlay.toggle)
        self.hotkey_listener = None
        self._right_shift_held = False
        if keyboard is not None and os.name == "nt":
            self.hotkey_listener = keyboard.Listener(
                on_press=self._global_key_press,
                on_release=self._global_key_release,
            )
            self.hotkey_listener.start()
        self.open_page(0)

        self.stats_timer = QTimer(self)
        self.stats_timer.timeout.connect(self.refresh_stats)
        self.stats_timer.start(2000)
        self.refresh_stats()
        self.refresh_packs()
        self.refresh_skies()
        self.refresh_profiles()
        self.refresh_launcher_options()

        self.capture_timer = QTimer(self)
        self.capture_timer.timeout.connect(self.check_capture)
        self.capture_timer.start(1000)
        self.refresh_audio_devices()

    def _global_key_press(self, key):
        if keyboard is not None and key == keyboard.Key.shift_r and not self._right_shift_held:
            self._right_shift_held = True
            self.hotkey_bridge.right_shift.emit()

    def _global_key_release(self, key):
        if keyboard is not None and key == keyboard.Key.shift_r:
            self._right_shift_held = False

    def show_from_overlay(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def build_dashboard(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)
        hero = panel()
        hero.setObjectName("hero")
        hl = QVBoxLayout(hero)
        hl.setContentsMargins(24, 22, 24, 22)
        eyebrow = QLabel("WELCOME TO YOUR NEXUS")
        eyebrow.setObjectName("eyebrow")
        title = QLabel("One toolkit. Your setup.")
        title.setObjectName("heroTitle")
        title.setWordWrap(True)
        copy = QLabel("A Windows-first desktop companion for system monitoring, recording, texture assets, sky presets and settings profiles.")
        copy.setObjectName("heroCopy")
        copy.setWordWrap(True)
        hl.addWidget(eyebrow)
        hl.addWidget(title)
        hl.addWidget(copy)
        launch_row = QHBoxLayout()
        launch_row.addWidget(button("▶  Launch Roblox", self.launch_roblox, True))
        launch_row.addStretch()
        hl.addLayout(launch_row)
        layout.addWidget(hero)

        section = QLabel("QUICK ACCESS")
        section.setObjectName("section")
        layout.addWidget(section)
        row = QHBoxLayout()
        for name, description, index in [
            ("Nexus Boost", "CPU and memory", 1),
            ("Nexus Capture", "Desktop recording", 2),
            ("Nexus Packs", "Import texture assets", 3),
        ]:
            card = panel()
            cl = QVBoxLayout(card)
            cl.setContentsMargins(16, 16, 16, 16)
            name_label = QLabel(name)
            name_label.setObjectName("cardTitle")
            desc = QLabel(description)
            desc.setObjectName("muted")
            desc.setWordWrap(True)
            go = button("Open module  →", lambda checked=False, i=index: self.open_page(i))
            cl.addWidget(name_label)
            cl.addWidget(desc)
            cl.addStretch()
            cl.addWidget(go)
            row.addWidget(card, 1)
        layout.addLayout(row)

        self.dashboard_status = QLabel("Loading local system status…")
        self.dashboard_status.setObjectName("muted")
        status_card = panel()
        sl = QVBoxLayout(status_card)
        sl.setContentsMargins(18, 16, 18, 16)
        sl.addWidget(self.dashboard_status)
        layout.addWidget(status_card)
        layout.addStretch()
        return page

    def launch_roblox(self):
        """Launch Roblox without applying unsupported client-file modifications."""
        try:
            rules = services.load_launcher_rules()
            opened = QDesktopServices.openUrl(QUrl(rules["launch_uri"]))
            if not opened and rules["fallback_to_player_exe"]:
                player, _ = self._roblox_install_paths()
                if player:
                    subprocess.Popen([str(player)], cwd=str(player.parent))
                    opened = True
            if not opened:
                raise ValueError("Windows could not open the Roblox app protocol. Install or repair Roblox Player, then try again.")
            message = "Launch request sent to Roblox. Nexus did not modify Roblox client files. Choose an experience inside Roblox if needed."
            self.dashboard_status.setText(message)
            if hasattr(self, "launcher_custom_status"):
                self.launcher_custom_status.setText(message)
            self.refresh_launcher_status()
        except Exception as exc:
            self.show_error(f"Could not launch Roblox: {exc}")

    def build_boost(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)
        intro = QLabel("Live read-only statistics. Nexus Boost does not alter Windows settings in this build.")
        intro.setObjectName("heroCopy")
        intro.setWordWrap(True)
        layout.addWidget(intro)
        self.cpu_value = QLabel("CPU: —")
        self.ram_value = QLabel("Memory: —")
        self.ram_detail = QLabel("")
        self.ram_detail.setObjectName("muted")
        self.cpu_bar = QProgressBar()
        self.ram_bar = QProgressBar()
        for bar in (self.cpu_bar, self.ram_bar):
            bar.setRange(0, 100)
            bar.setTextVisible(True)
        for title, value, bar in [
            ("PROCESSOR", self.cpu_value, self.cpu_bar),
            ("SYSTEM MEMORY", self.ram_value, self.ram_bar),
        ]:
            card = panel()
            cl = QVBoxLayout(card)
            cl.setContentsMargins(20, 18, 20, 18)
            label = QLabel(title)
            label.setObjectName("eyebrow")
            cl.addWidget(label)
            cl.addWidget(value)
            cl.addWidget(bar)
            if title == "SYSTEM MEMORY":
                cl.addWidget(self.ram_detail)
            layout.addWidget(card)
        layout.addWidget(button("Refresh now", self.refresh_stats, True))
        layout.addStretch()
        return page

    def build_capture(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        card = panel()
        cl = QVBoxLayout(card)
        cl.setContentsMargins(22, 22, 22, 22)
        title = QLabel("Roblox game recording")
        title.setObjectName("heroTitle")
        info = QLabel("Captures the visible Roblox game window and can include microphone audio. Choose a Windows microphone below; desktop/game audio is not captured.")
        info.setObjectName("heroCopy")
        info.setWordWrap(True)
        cl.addWidget(title)
        cl.addWidget(info)
        cl.addWidget(QLabel("Frame rate"))
        self.capture_fps = QComboBox()
        self.capture_fps.addItems(["30 FPS", "60 FPS"])
        cl.addWidget(self.capture_fps)
        cl.addWidget(QLabel("Quality (lower number = higher quality and larger files)"))
        self.capture_quality = QComboBox()
        self.capture_quality.addItems(["18 - High", "23 - Balanced", "28 - Smaller file"])
        self.capture_quality.setCurrentIndex(1)
        cl.addWidget(self.capture_quality)
        cl.addWidget(QLabel("Microphone input"))
        audio_row = QHBoxLayout()
        self.capture_audio_enabled = QCheckBox("Record microphone")
        self.capture_audio_enabled.setChecked(False)
        self.capture_audio_enabled.toggled.connect(self.toggle_capture_audio)
        audio_row.addWidget(self.capture_audio_enabled)
        self.capture_audio_device = QComboBox()
        self.capture_audio_device.setEnabled(False)
        audio_row.addWidget(self.capture_audio_device, 1)
        audio_row.addWidget(button("Refresh devices", self.refresh_audio_devices))
        cl.addLayout(audio_row)
        cl.addWidget(QLabel("Output folder"))
        outrow = QHBoxLayout()
        self.capture_folder = QLineEdit(str(Path.home() / "Videos" / "NexusStrap"))
        outrow.addWidget(self.capture_folder, 1)
        outrow.addWidget(button("Browse…", self.choose_capture_folder))
        cl.addLayout(outrow)
        controls = QHBoxLayout()
        self.record_button = button("●  Start recording", self.start_capture, True)
        self.stop_button = button("■  Stop recording", self.stop_capture)
        self.stop_button.setEnabled(False)
        controls.addWidget(self.record_button)
        controls.addWidget(self.stop_button)
        cl.addLayout(controls)
        self.capture_status = QLabel("Ready. FFmpeg is included in the Windows release; no separate install is needed.")
        self.capture_status.setObjectName("muted")
        self.capture_status.setWordWrap(True)
        cl.addWidget(self.capture_status)
        layout.addWidget(card)
        layout.addStretch()
        return page

    def build_packs(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        card = panel()
        cl = QVBoxLayout(card)
        cl.setContentsMargins(20, 20, 20, 20)
        heading = QLabel("Import a texture pack")
        heading.setObjectName("heroTitle")
        help_text = QLabel("Import a JSON texture pack containing replacement_rules. Nexus validates and stores its rules, including enabled and disabled states. ZIP, RAR, and folder imports are not supported. Applying in-game replacements requires a compatible asset-replacement engine.")
        help_text.setObjectName("heroCopy")
        help_text.setWordWrap(True)
        cl.addWidget(heading)
        cl.addWidget(help_text)
        cl.addWidget(QLabel("Pack name"))
        self.pack_name = QLineEdit()
        self.pack_name.setPlaceholderText("e.g. Purple Rivals Pack")
        cl.addWidget(self.pack_name)
        actions = QHBoxLayout()
        actions.addWidget(button("Import JSON pack…", self.import_pack_json, True))
        cl.addLayout(actions)
        cl.addWidget(QLabel("Imported packs"))
        self.pack_list = QListWidget()
        self.pack_list.currentItemChanged.connect(self.show_selected_pack_rules)
        cl.addWidget(self.pack_list, 1)
        cl.addWidget(QLabel("Replacement rules"))
        self.pack_rules = QPlainTextEdit()
        self.pack_rules.setReadOnly(True)
        self.pack_rules.setPlaceholderText("Select an imported JSON pack to inspect its rules.")
        cl.addWidget(self.pack_rules, 2)
        actions = QHBoxLayout()
        actions.addWidget(button("Inspect selected JSON pack", self.activate_selected_pack, True))
        actions.addWidget(button("Restore original textures", self.restore_texture_pack))
        cl.addLayout(actions)
        actions2 = QHBoxLayout()
        actions2.addWidget(button("Open packs folder", self.open_packs_folder))
        actions2.addWidget(button("Delete selected", self.delete_selected_pack))
        cl.addLayout(actions2)
        layout.addWidget(card, 1)
        return page

    def build_skies(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        card = panel()
        cl = QVBoxLayout(card)
        cl.setContentsMargins(20, 20, 20, 20)
        heading = QLabel("Local sky presets")
        heading.setObjectName("heroTitle")
        info = QLabel("Choose one image to use on all six faces, or select six images in this order: back, down, front, left, right, up. Images are converted to 512×512 PNGs and saved locally. Applying them to a Roblox client is not included.")
        info.setObjectName("heroCopy")
        info.setWordWrap(True)
        cl.addWidget(heading)
        cl.addWidget(info)
        cl.addWidget(QLabel("Preset name"))
        self.sky_name = QLineEdit()
        self.sky_name.setPlaceholderText("e.g. Violet Galaxy")
        cl.addWidget(self.sky_name)
        cl.addWidget(button("Choose image(s) and import…", self.import_sky_images, True))
        cl.addWidget(QLabel("Saved presets"))
        self.sky_list = QListWidget()
        cl.addWidget(self.sky_list, 1)
        actions = QHBoxLayout()
        actions.addWidget(button("Apply selected to Roblox…", self.apply_selected_sky, True))
        actions.addWidget(button("Open skies folder", self.open_skies_folder))
        actions.addWidget(button("Delete selected", self.delete_selected_sky))
        cl.addLayout(actions)
        layout.addWidget(card, 1)
        return page

    def build_flags(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        card = panel()
        cl = QVBoxLayout(card)
        cl.setContentsMargins(18, 18, 18, 18)
        heading = QLabel("Client settings JSON")
        heading.setObjectName("heroTitle")
        info = QLabel("Edit a FastFlags JSON object, save it locally, export it, or apply it to the detected Roblox installation. Nexus creates a backup before applying. Roblox may ignore unsupported or restricted flags.")
        info.setObjectName("heroCopy")
        info.setWordWrap(True)
        cl.addWidget(heading)
        cl.addWidget(info)
        self.flags_editor = QPlainTextEdit()
        self.flags_editor.setPlaceholderText('{\n  "ExampleFlag": true\n}')
        self.flags_editor.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        cl.addWidget(self.flags_editor, 1)
        try:
            self.flags_editor.setPlainText(json.dumps(services.load_flags(), indent=2))
        except ValueError as exc:
            self.flags_editor.setPlainText("{}")
            self.show_error(str(exc))
        actions = QHBoxLayout()
        actions.addWidget(button("Load saved JSON", self.load_flags_editor))
        actions.addWidget(button("Save in Nexus", self.save_flags_editor, True))
        actions.addWidget(button("Apply to Roblox…", self.apply_flags_to_roblox))
        actions.addWidget(button("Export JSON…", self.export_flags))
        cl.addLayout(actions)
        layout.addWidget(card, 1)
        return page

    def build_profiles(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        card = panel()
        cl = QVBoxLayout(card)
        cl.setContentsMargins(20, 20, 20, 20)
        heading = QLabel("Configuration profiles")
        heading.setObjectName("heroTitle")
        info = QLabel("Profiles store your Nexus settings JSON so you can switch between named configurations.")
        info.setObjectName("heroCopy")
        info.setWordWrap(True)
        cl.addWidget(heading)
        cl.addWidget(info)
        cl.addWidget(QLabel("New profile name"))
        self.profile_name = QLineEdit()
        self.profile_name.setPlaceholderText("e.g. Rivals Low Graphics")
        cl.addWidget(self.profile_name)
        cl.addWidget(button("Save current settings as profile", self.save_profile, True))
        cl.addWidget(QLabel("Saved profiles"))
        self.profile_list = QListWidget()
        cl.addWidget(self.profile_list, 1)
        actions = QHBoxLayout()
        actions.addWidget(button("Load selected profile", self.load_profile))
        actions.addWidget(button("Open profiles folder", self.open_profiles_folder))
        cl.addLayout(actions)
        layout.addWidget(card, 1)
        return page

    def build_mods(self):
        """Manage user-provided customization assets locally; never patch Roblox client files."""
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)
        hero = panel()
        hero_layout = QVBoxLayout(hero)
        hero_layout.setContentsMargins(20, 20, 20, 20)
        heading = QLabel("Nexus Mods Library")
        heading.setObjectName("heroTitle")
        info = QLabel(
            "Import and organize your own cursor images, fonts, and audio files. "
            "This first implementation stores assets locally; it does not replace Roblox files "
            "or inject content into a running game."
        )
        info.setObjectName("heroCopy")
        info.setWordWrap(True)
        hero_layout.addWidget(heading)
        hero_layout.addWidget(info)
        actions = QHBoxLayout()
        actions.addWidget(button("＋ Import asset…", self.import_mod_asset, True))
        actions.addWidget(button("Open asset folder", self.open_mod_assets_folder))
        actions.addWidget(button("Refresh", self.refresh_mod_assets))
        hero_layout.addLayout(actions)
        layout.addWidget(hero)
        layout.addWidget(QLabel("LOCAL ASSETS"))
        self.mod_asset_list = QListWidget()
        self.mod_asset_list.setMinimumHeight(180)
        layout.addWidget(self.mod_asset_list, 1)
        self.mod_asset_status = QLabel(
            "Supported imports: PNG cursor art, TTF/OTF fonts, and OGG/MP3/WAV audio. "
            "Importing does not apply these assets to Roblox."
        )
        self.mod_asset_status.setObjectName("muted")
        self.mod_asset_status.setWordWrap(True)
        layout.addWidget(self.mod_asset_status)
        self.refresh_mod_assets()
        return page

    def _mod_assets_dir(self):
        folder = services.APP_DIR / "mods" / "assets"
        folder.mkdir(parents=True, exist_ok=True)
        return folder

    def refresh_mod_assets(self):
        if not hasattr(self, "mod_asset_list"):
            return
        self.mod_asset_list.clear()
        folder = self._mod_assets_dir()
        for path in sorted(folder.iterdir(), key=lambda item: item.name.lower()):
            if path.is_file():
                self.mod_asset_list.addItem(f"{path.name}    •    {path.stat().st_size / 1024:.1f} KB")
        if self.mod_asset_list.count() == 0:
            self.mod_asset_list.addItem("No assets imported yet.")

    def import_mod_asset(self):
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Import a Nexus customization asset",
            str(Path.home()),
            "Supported assets (*.png *.ttf *.otf *.ogg *.mp3 *.wav);;Images (*.png);;Fonts (*.ttf *.otf);;Audio (*.ogg *.mp3 *.wav)"
        )
        if not path:
            return
        source = Path(path)
        if source.suffix.lower() not in {".png", ".ttf", ".otf", ".ogg", ".mp3", ".wav"}:
            self.show_error("This file type is not supported by the Nexus Mods Library.")
            return
        try:
            destination = self._mod_assets_dir() / source.name
            if destination.exists():
                stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                destination = destination.with_name(f"{destination.stem}_{stamp}{destination.suffix}")
            shutil.copy2(source, destination)
            self.refresh_mod_assets()
            self.mod_asset_status.setText(
                f"Imported {destination.name}. It is stored locally and has not been applied to Roblox."
            )
        except Exception as exc:
            self.show_error(f"Could not import this asset: {exc}")

    def open_mod_assets_folder(self):
        self.open_data_folder(self._mod_assets_dir())

    def build_launcher(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)
        hero = panel()
        hero_layout = QVBoxLayout(hero)
        hero_layout.setContentsMargins(22, 22, 22, 22)
        title = QLabel("Roblox Launcher")
        title.setObjectName("heroTitle")
        info = QLabel("Choose JSON-based FastFlags/profile rules and an optional texture pack, prepare local customizations with backups, then launch Roblox directly through its app protocol. Unsupported flags or texture formats may be ignored or fail.")
        info.setObjectName("heroCopy")
        info.setWordWrap(True)
        hero_layout.addWidget(title)
        hero_layout.addWidget(info)
        hero_layout.addWidget(QLabel("FastFlags profile"))
        self.launcher_profile_combo = QComboBox()
        hero_layout.addWidget(self.launcher_profile_combo)
        self.launcher_use_flags = QCheckBox("Apply FastFlags on launch (unchecked = leave current Roblox settings untouched)")
        try:
            self.launcher_use_flags.setChecked(bool(services.load_flags()))
        except Exception:
            self.launcher_use_flags.setChecked(False)
        hero_layout.addWidget(self.launcher_use_flags)
        hero_layout.addWidget(QLabel("Texture pack"))
        self.launcher_pack_combo = QComboBox()
        hero_layout.addWidget(self.launcher_pack_combo)
        hero_layout.addWidget(button("▶  Launch Roblox with selected setup", self.launch_roblox, True))
        self.launcher_custom_status = QLabel("Choose your JSON configuration, then launch Roblox directly. Nexus does not open the Roblox website.")
        self.launcher_custom_status.setObjectName("muted")
        self.launcher_custom_status.setWordWrap(True)
        hero_layout.addWidget(self.launcher_custom_status)
        layout.addWidget(hero)
        status_card = panel()
        status_layout = QVBoxLayout(status_card)
        status_layout.setContentsMargins(20, 18, 20, 18)
        status_heading = QLabel("INSTALLATION STATUS")
        status_heading.setObjectName("eyebrow")
        status_layout.addWidget(status_heading)
        self.launcher_player_status = QLabel("Roblox Player: checking…")
        self.launcher_studio_status = QLabel("Roblox Studio: checking…")
        self.launcher_running_status = QLabel("Running state: checking…")
        for label in (self.launcher_player_status, self.launcher_studio_status, self.launcher_running_status):
            label.setObjectName("muted")
            label.setWordWrap(True)
            status_layout.addWidget(label)
        actions = QHBoxLayout()
        actions.addWidget(button("Refresh status", self.refresh_launcher_status, True))
        actions.addWidget(button("Open Player folder", self.open_player_folder))
        actions.addWidget(button("Launch Studio", self.launch_studio))
        status_layout.addLayout(actions)
        layout.addWidget(status_card)
        note = QLabel("The launch URI is read from launcher_rules.json. The app-protocol launch may open Roblox without joining a specific experience; direct EXE fallback is used only if the protocol cannot be opened.")
        note.setObjectName("muted")
        note.setWordWrap(True)
        layout.addWidget(note)
        layout.addStretch()
        return page

    def _roblox_install_paths(self):
        local_app_data = os.environ.get("LOCALAPPDATA")
        if not local_app_data:
            return None, None
        root = Path(local_app_data) / "Roblox" / "Versions"
        if not root.is_dir():
            return None, None
        versions = [p for p in root.glob("version-*") if p.is_dir()]
        versions.sort(key=lambda p: p.stat().st_mtime if p.exists() else 0, reverse=True)
        player = next((p / "RobloxPlayerBeta.exe" for p in versions if (p / "RobloxPlayerBeta.exe").is_file()), None)
        studio = next((p / "RobloxStudioBeta.exe" for p in versions if (p / "RobloxStudioBeta.exe").is_file()), None)
        return player, studio

    def refresh_launcher_status(self):
        if not hasattr(self, "launcher_player_status"):
            return
        player, studio = self._roblox_install_paths()
        self.launcher_player_status.setText(f"Roblox Player: found — {player}" if player else "Roblox Player: not found in the standard Windows installation folder.")
        self.launcher_studio_status.setText(f"Roblox Studio: found — {studio}" if studio else "Roblox Studio: not found in the standard Windows installation folder.")
        player_running = False
        studio_running = False
        try:
            for proc in psutil.process_iter(["name"]):
                name = (proc.info.get("name") or "").lower()
                player_running = player_running or name == "robloxplayerbeta.exe"
                studio_running = studio_running or name == "robloxstudiobeta.exe"
        except (psutil.Error, OSError):
            pass
        self.launcher_running_status.setText(f"Running state: Player {'running' if player_running else 'not detected'} • Studio {'running' if studio_running else 'not detected'}")

    def open_player_folder(self):
        player, _ = self._roblox_install_paths()
        if not player:
            QMessageBox.information(self, "Roblox Player not found", "Install or launch Roblox Player first, then refresh status.")
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(player.parent)))

    def launch_studio(self):
        _, studio = self._roblox_install_paths()
        if not studio:
            QMessageBox.information(self, "Roblox Studio not found", "Roblox Studio was not found in the standard installation folder.")
            return
        try:
            subprocess.Popen([str(studio)], cwd=str(studio.parent))
            self.refresh_launcher_status()
        except OSError as exc:
            QMessageBox.warning(self, "Could not launch Studio", f"Windows could not start Roblox Studio:\n{exc}")

    def open_page(self, index):
        self.pages.setCurrentIndex(index)
        for i, nav in enumerate(self.nav_buttons):
            nav.setChecked(i == index)
        self.page_title.setText(self.page_specs[index][0])
        self.page_subtitle.setText(self.page_specs[index][1])
        if index == 5:
            self.load_flags_editor()
        if index == 6:
            self.refresh_profiles()
        if index == 7:
            self.refresh_launcher_status()
        if index == 8:
            self.refresh_mod_assets()

    def refresh_stats(self):
        try:
            cpu = max(0, min(100, int(psutil.cpu_percent(interval=None))))
            memory = psutil.virtual_memory()
            used = memory.percent
            self.cpu_value.setText(f"{cpu}% in use")
            self.cpu_bar.setValue(cpu)
            self.ram_value.setText(f"{used}% in use")
            self.ram_bar.setValue(int(used))
            self.ram_detail.setText(f"{memory.used / (1024 ** 3):.1f} GB used of {memory.total / (1024 ** 3):.1f} GB")
            self.dashboard_status.setText(
                f"CPU {cpu}%  •  Memory {used}%  •  {len(services.list_packs())} imported pack(s)  •  {len(services.list_skies())} sky preset(s)"
            )
        except Exception as exc:
            self.dashboard_status.setText(f"System statistics unavailable: {exc}")

    def import_pack_json(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Choose JSON texture pack", str(Path.home()), "JSON files (*.json)"
        )
        if not path:
            return
        name = self.pack_name.text().strip() or Path(path).stem
        try:
            result = services.import_json_pack(path, name)
            self.pack_name.clear()
            self.refresh_packs()
            QMessageBox.information(
                self, "JSON pack imported",
                f"{result['name']} imported successfully.\n"
                f"Rules: {result['rules']}\nEnabled: {result['enabled']}\n"
                f"Disabled: {result['disabled']}\n\nStored at:\n{result['path']}\n\n"
                "The JSON rules are stored locally; in-game replacement is not yet implemented."
            )
            self.refresh_stats()
        except Exception as exc:
            self.show_error(str(exc))

    def refresh_packs(self):
        if not hasattr(self, "pack_list"):
            return
        self.pack_list.clear()
        for pack in services.list_packs():
            from PySide6.QtWidgets import QListWidgetItem
            if pack.get("pack_type") == "json-config":
                label = f"{pack['name']}  •  {pack.get('rules', 0)} rules"
            else:
                label = f"{pack['name']}  •  {pack['assets']} files"
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, pack["path"])
            self.pack_list.addItem(item)
        if hasattr(self, "pack_rules"):
            self.pack_rules.clear()
        self.refresh_launcher_options()

    def refresh_launcher_options(self):
        if hasattr(self, "launcher_pack_combo"):
            selected = self.launcher_pack_combo.currentData()
            self.launcher_pack_combo.blockSignals(True)
            self.launcher_pack_combo.clear()
            self.launcher_pack_combo.addItem("No texture pack (restore active pack)", "")
            for pack in services.list_packs():
                if pack.get("pack_type") != "json-config":
                    self.launcher_pack_combo.addItem(f"{pack['name']} • {pack['assets']} files", pack["path"])
            index = self.launcher_pack_combo.findData(selected)
            self.launcher_pack_combo.setCurrentIndex(index if index >= 0 else 0)
            self.launcher_pack_combo.blockSignals(False)
        if hasattr(self, "launcher_profile_combo"):
            selected = self.launcher_profile_combo.currentData()
            self.launcher_profile_combo.blockSignals(True)
            self.launcher_profile_combo.clear()
            self.launcher_profile_combo.addItem("Current saved FastFlags", "")
            for profile_id in services.list_profiles():
                try:
                    self.launcher_profile_combo.addItem(services.load_profile(profile_id)["name"], profile_id)
                except Exception:
                    continue
            index = self.launcher_profile_combo.findData(selected)
            self.launcher_profile_combo.setCurrentIndex(index if index >= 0 else 0)
            self.launcher_profile_combo.blockSignals(False)
        if hasattr(self, "launcher_pack_status"):
            active = services.active_texture_pack()
            self.launcher_pack_status.setText(f"Active texture pack: {active.get('pack_name')}" if active else "Active texture pack: none")

    def activate_selected_pack(self):
        item = self.pack_list.currentItem()
        if not item:
            self.show_error("Select an imported JSON texture pack first.")
            return
        path = item.data(Qt.ItemDataRole.UserRole)
        try:
            manifest = json.loads((Path(path) / "nexus-pack.json").read_text(encoding="utf-8"))
            if manifest.get("pack_type") == "json-config":
                raise ValueError("Selected pack is a JSON replacement-rules configuration.")
        except Exception as exc:
            self.show_error(str(exc))
            return
        answer = QMessageBox.warning(
            self, "Activate texture pack",
            "Nexus will copy matching files into Roblox's content/textures folder and back up originals. "
            "File names and formats must match Roblox's expected assets; not every pack will work. "
            "This may conflict with Roblox updates or rules. Close Roblox before continuing. Activate?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            result = services.apply_texture_pack(path)
            self.refresh_launcher_options()
            QMessageBox.information(self, "Texture pack activated",
                f"Prepared {result['name']} ({result['files']} file(s)).\n\nBackup folder:\n{result['backup']}\n\nRestart Roblox to test. This confirms files were copied, not that Roblox will render them.")
        except Exception as exc:
            self.show_error(str(exc))

    def restore_texture_pack(self):
        try:
            message = services.restore_active_texture_pack()
            self.refresh_launcher_options()
            QMessageBox.information(self, "Texture pack restored", message)
        except Exception as exc:
            self.show_error(str(exc))

    def show_selected_pack_rules(self, current, previous=None):
        if not current or not hasattr(self, "pack_rules"):
            return
        try:
            pack = services.read_json_pack(current.data(Qt.ItemDataRole.UserRole))
            lines = [f"Pack: {pack['name']}", f"Total rules: {len(pack['rules'])}", ""]
            for index, rule in enumerate(pack["rules"], start=1):
                enabled = rule.get("enabled", True)
                state = "ENABLED" if enabled is True else "DISABLED" if enabled is False else "INVALID"
                lines.append(f"Rule #{index} — {state}")
                lines.append(json.dumps(rule, indent=2, ensure_ascii=False))
                lines.append("")
            self.pack_rules.setPlainText("\n".join(lines))
        except Exception:
            self.pack_rules.clear()

    def delete_selected_pack(self):
        item = self.pack_list.currentItem()
        if not item:
            return
        pack_path = item.data(Qt.ItemDataRole.UserRole)
        if QMessageBox.question(self, "Delete pack", f"Delete '{item.text()}' from Nexus storage?") != QMessageBox.StandardButton.Yes:
            return
        try:
            active = services.active_texture_pack()
            if active and Path(active.get("pack_path", "")).resolve() == Path(pack_path).resolve():
                services.restore_active_texture_pack()
            services.delete_pack(pack_path)
            self.refresh_packs()
            self.refresh_stats()
        except Exception as exc:
            self.show_error(str(exc))

    def import_sky_images(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Choose one image or six sky-face images", str(Path.home()),
            "Sky textures and images (*.tex *.png *.jpg *.jpeg *.webp *.bmp *.tif *.tiff)"
        )
        if not paths:
            return
        if len(paths) not in (1, 6):
            self.show_error("Choose either one image or exactly six images.")
            return
        name = self.sky_name.text().strip() or Path(paths[0]).stem
        try:
            result = services.import_sky(paths, name)
            self.sky_name.clear()
            self.refresh_skies()
            QMessageBox.information(self, "Sky preset saved", f"{result['name']} saved locally.\n\nNo Roblox files were changed.")
            self.refresh_stats()
        except Exception as exc:
            self.show_error(str(exc))

    def refresh_skies(self):
        if not hasattr(self, "sky_list"):
            return
        self.sky_list.clear()
        for sky in services.list_skies():
            from PySide6.QtWidgets import QListWidgetItem
            item = QListWidgetItem(sky["name"])
            item.setData(Qt.ItemDataRole.UserRole, sky["path"])
            self.sky_list.addItem(item)

    def apply_selected_sky(self):
        item = self.sky_list.currentItem()
        if not item:
            self.show_error("Select a saved sky preset first.")
            return
        answer = QMessageBox.warning(
            self, "Apply sky to Roblox",
            "This will replace the six sky texture files in your detected Roblox Player installation. "
            "Nexus will back up existing files first. Roblox updates may overwrite these changes, and unsupported client modifications may stop working. "
            "Close Roblox before continuing. Apply this preset?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            result = services.apply_sky_to_roblox(item.data(Qt.ItemDataRole.UserRole))
            QMessageBox.information(
                self, "Sky applied",
                f"Copied all six sky faces into the Roblox client and backed up any existing files.\n\nBackup folder:\n{result['backup']}\n\nRestart Roblox to test. Roblox updates can restore the original textures."
            )
        except Exception as exc:
            self.show_error(str(exc))

    def delete_selected_sky(self):
        item = self.sky_list.currentItem()
        if not item:
            return
        if QMessageBox.question(self, "Delete sky preset", f"Delete '{item.text()}' from Nexus storage?") != QMessageBox.StandardButton.Yes:
            return
        try:
            services.delete_sky(item.data(Qt.ItemDataRole.UserRole))
            self.refresh_skies()
            self.refresh_stats()
        except Exception as exc:
            self.show_error(str(exc))

    def load_flags_editor(self):
        try:
            self.flags_editor.setPlainText(json.dumps(services.load_flags(), indent=2, ensure_ascii=False))
        except Exception as exc:
            self.show_error(str(exc))

    def _validated_flags(self):
        try:
            data = json.loads(self.flags_editor.toPlainText() or "{}")
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON at line {exc.lineno}, column {exc.colno}: {exc.msg}") from exc
        if not isinstance(data, dict):
            raise ValueError("The top level of the JSON must be an object.")
        return data

    def save_flags_editor(self):
        try:
            services.save_flags(self._validated_flags())
            QMessageBox.information(self, "Settings saved", "Your JSON settings were saved inside Nexus Strap.")
        except Exception as exc:
            self.show_error(str(exc))

    def apply_flags_to_roblox(self):
        try:
            data = self._validated_flags()
            if not data:
                raise ValueError("The settings JSON is empty. Add the FastFlags you want to apply first.")
            answer = QMessageBox.question(
                self, "Apply FastFlags to Roblox",
                "Nexus Strap will back up the current ClientAppSettings.json (if present), then write your JSON into the detected Roblox installation.\n\n"
                "Only use flags you trust. Roblox may ignore unsupported or restricted flags. Close Roblox before continuing.\n\nApply these settings now?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
            target = services.apply_flags_to_roblox(data)
            QMessageBox.information(
                self, "FastFlags applied",
                f"Saved settings to:\n{target}\n\nA backup was made if a previous settings file existed. Restart Roblox for changes to be picked up; Roblox may ignore unsupported flags."
            )
        except Exception as exc:
            self.show_error(str(exc))

    def export_flags(self):
        try:
            data = self._validated_flags()
            path, _ = QFileDialog.getSaveFileName(self, "Export settings JSON", "ClientAppSettings.json", "JSON files (*.json)")
            if not path:
                return
            Path(path).write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
            QMessageBox.information(self, "Export complete", f"Exported JSON to:\n{path}")
        except Exception as exc:
            self.show_error(str(exc))

    def refresh_profiles(self):
        if not hasattr(self, "profile_list"):
            return
        self.profile_list.clear()
        from PySide6.QtWidgets import QListWidgetItem
        for profile in services.list_profiles():
            item = QListWidgetItem(profile)
            item.setData(Qt.ItemDataRole.UserRole, profile)
            self.profile_list.addItem(item)
        self.refresh_launcher_options()

    def save_profile(self):
        try:
            name = self.profile_name.text().strip()
            if not name:
                raise ValueError("Enter a profile name first.")
            flags = self._validated_flags()
            profile_id = services.save_profile(name, flags)
            services.save_flags(flags)
            self.profile_name.clear()
            self.refresh_profiles()
            QMessageBox.information(self, "Profile saved", f"Saved '{name}'.")
        except Exception as exc:
            self.show_error(str(exc))

    def load_profile(self):
        item = self.profile_list.currentItem()
        if not item:
            self.show_error("Choose a profile first.")
            return
        try:
            profile = services.load_profile(item.data(Qt.ItemDataRole.UserRole))
            services.save_flags(profile["client_flags"])
            self.flags_editor.setPlainText(json.dumps(profile["client_flags"], indent=2, ensure_ascii=False))
            QMessageBox.information(self, "Profile loaded", f"Loaded '{profile['name']}' into Nexus settings. Export separately if you want a JSON file.")
            self.open_page(5)
        except Exception as exc:
            self.show_error(str(exc))

    def choose_capture_folder(self):
        path = QFileDialog.getExistingDirectory(self, "Choose recording output folder", self.capture_folder.text())
        if path:
            self.capture_folder.setText(path)

    def toggle_capture_audio(self, enabled):
        self.capture_audio_device.setEnabled(enabled)
        if enabled and self.capture_audio_device.count() == 0:
            self.refresh_audio_devices()

    def refresh_audio_devices(self):
        if os.name != "nt":
            self.capture_audio_device.clear()
            self.capture_audio_device.addItem("Microphone capture requires Windows", "")
            self.capture_audio_device.setEnabled(False)
            return
        ffmpeg = find_ffmpeg()
        if not ffmpeg:
            self.capture_audio_device.clear()
            self.capture_audio_device.addItem("FFmpeg not found", "")
            return
        try:
            result = subprocess.run(
                [ffmpeg, "-hide_banner", "-list_devices", "true", "-f", "dshow", "-i", "dummy"],
                capture_output=True, text=True, timeout=8,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            diagnostic = (result.stderr or "") + "\\n" + (result.stdout or "")
            import re
            names = list(dict.fromkeys(re.findall(r'"([^"]+)"\\s+\\(audio\\)', diagnostic, flags=re.IGNORECASE)))
            selected = self.capture_audio_device.currentData() if hasattr(self, "capture_audio_device") else ""
            self.capture_audio_device.blockSignals(True)
            self.capture_audio_device.clear()
            for name in names:
                self.capture_audio_device.addItem(name, name)
            if not names:
                self.capture_audio_device.addItem("No microphone detected", "")
            index = self.capture_audio_device.findData(selected)
            if index >= 0:
                self.capture_audio_device.setCurrentIndex(index)
            self.capture_audio_device.blockSignals(False)
        except Exception as exc:
            self.capture_audio_device.clear()
            self.capture_audio_device.addItem(f"Could not list microphones: {exc}", "")

    @staticmethod
    def find_roblox_window_title():
        """Return the title of a visible Roblox window using the Windows API."""
        if os.name != "nt":
            return None
        user32 = ctypes.windll.user32
        titles = []

        @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
        def enum_callback(hwnd, _):
            if not user32.IsWindowVisible(hwnd):
                return True
            length = user32.GetWindowTextLengthW(hwnd)
            if length <= 0:
                return True
            buffer = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buffer, length + 1)
            title = buffer.value.strip()
            if title and "roblox" in title.lower():
                titles.append(title)
            return True

        user32.EnumWindows(enum_callback, 0)
        return titles[0] if titles else None

    def start_capture(self):
        if self.capture_process and self.capture_process.poll() is None:
            return
        ffmpeg = find_ffmpeg()
        if not ffmpeg:
            self.show_error("The bundled FFmpeg executable was not found. Please download the official Windows build of Nexus Strap again. Developers can also place ffmpeg.exe in vendor/ffmpeg or add FFmpeg to PATH.")
            return
        folder = Path(self.capture_folder.text()).expanduser()
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            self.show_error(f"Cannot create output folder: {exc}")
            return
        fps = "60" if self.capture_fps.currentIndex() == 1 else "30"
        quality = ["2", "5", "8"][self.capture_quality.currentIndex()]
        output = folder / f"NexusCapture_{datetime.now().strftime('%Y%m%d_%H%M%S')}.mp4"
        if os.name != "nt":
            self.show_error("Roblox-window capture is currently supported only on Windows.")
            return
        window_title = self.find_roblox_window_title()
        if not window_title:
            self.capture_status.setText("Roblox game window not found. Open Roblox and enter a game, then try again.")
            QMessageBox.information(
                self, "Roblox not found",
                "Nexus Capture records only a visible Roblox window. Open Roblox and join a game before starting a recording."
            )
            return
        command = [
            ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
            "-thread_queue_size", "512", "-f", "gdigrab", "-framerate", fps,
            "-i", f"title={window_title}",
        ]
        record_audio = self.capture_audio_enabled.isChecked()
        if record_audio:
            microphone = self.capture_audio_device.currentData()
            if not microphone:
                self.show_error("Choose a detected microphone, or turn off Record microphone.")
                return
            command.extend([
                "-thread_queue_size", "512", "-f", "dshow",
                "-i", f"audio={microphone}",
                "-map", "0:v:0", "-map", "1:a:0",
                "-c:a", "aac", "-b:a", "160k",
            ])
        else:
            command.extend(["-an"])
        command.extend(["-c:v", "mpeg4", "-q:v", quality, str(output)])
        try:
            self.capture_log = (folder / "nexus-capture.log").open("a", encoding="utf-8")
            creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
            self.capture_process = subprocess.Popen(
                command, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                stderr=self.capture_log, creationflags=creationflags,
            )
            self.record_button.setEnabled(False)
            self.stop_button.setEnabled(True)
            self.capture_status.setText(f"Recording Roblox video + microphone audio to: {output}" if record_audio else f"Recording Roblox video only to: {output}")
        except Exception as exc:
            if self.capture_log:
                self.capture_log.close()
                self.capture_log = None
            self.show_error(f"Could not start FFmpeg: {exc}")

    def stop_capture(self):
        process = self.capture_process
        if not process or process.poll() is not None:
            self.finish_capture()
            return
        try:
            if process.stdin:
                process.stdin.write(b"q\n")
                process.stdin.flush()
            process.wait(timeout=8)
        except Exception:
            process.terminate()
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                process.kill()
        self.finish_capture()

    def check_capture(self):
        if self.capture_process and self.capture_process.poll() is not None:
            code = self.capture_process.returncode
            self.finish_capture()
            if code not in (0, None):
                self.capture_status.setText(f"FFmpeg stopped with exit code {code}. Check nexus-capture.log in the output folder.")

    def finish_capture(self):
        self.capture_process = None
        self.record_button.setEnabled(True)
        self.stop_button.setEnabled(False)
        if self.capture_log:
            self.capture_log.close()
            self.capture_log = None
        if hasattr(self, "capture_status") and "Recording " in self.capture_status.text() and " to: " in self.capture_status.text():
            self.capture_status.setText("Recording stopped. Check the output folder for the MP4 file.")

    def open_data_folder(self, path):
        try:
            path.mkdir(parents=True, exist_ok=True)
            if sys.platform == "win32":
                os.startfile(str(path))
            elif sys.platform == "darwin":
                subprocess.Popen(["open", str(path)])
            else:
                subprocess.Popen(["xdg-open", str(path)])
        except Exception as exc:
            self.show_error(str(exc))

    def open_packs_folder(self):
        self.open_data_folder(services.PACKS_DIR)

    def open_skies_folder(self):
        self.open_data_folder(services.SKIES_DIR)

    def open_profiles_folder(self):
        self.open_data_folder(services.PROFILES_DIR)

    def show_error(self, message):
        QMessageBox.warning(self, "7TP Nexus Strap", message)

    def closeEvent(self, event):
        if self.capture_process and self.capture_process.poll() is None:
            self.stop_capture()
        if self.hotkey_listener is not None:
            self.hotkey_listener.stop()
        self.companion_overlay.close()
        event.accept()

    @staticmethod
    def stylesheet():
        return """
        QWidget { background: #0A0912; color: #F4F0FF; font-family: "Segoe UI", Arial; font-size: 13px; }
        QFrame#sidebar { background: #100D1D; border-right: 1px solid #30234D; }
        QLabel#logo { color: #A78BFA; font-size: 38px; font-weight: 900; letter-spacing: 2px; }
        QLabel#brand { color: #FFFFFF; font-size: 15px; font-weight: 800; letter-spacing: 1px; }
        QLabel#tagline { color: #9B91B8; font-size: 9px; font-weight: 800; letter-spacing: 1px; }
        QLabel#footer { color: #77718E; font-size: 11px; padding-top: 12px; border-top: 1px solid #29243D; }
        QPushButton#navButton { text-align: left; color: #A7A1BC; background: transparent; border: 1px solid transparent; border-radius: 9px; padding: 11px 9px; font-weight: 600; }
        QPushButton#navButton:hover { background: #1B1830; color: white; }
        QPushButton#navButton:checked { background: #241B3F; color: #C4B5FD; border: 1px solid #4C347A; }
        QLabel#pageTitle { color: white; font-size: 25px; font-weight: 800; }
        QLabel#muted { color: #9892AC; font-size: 12px; }
        QLabel#status { color: #C4B5FD; background: #201936; border: 1px solid #48346B; border-radius: 10px; padding: 8px 10px; font-size: 10px; font-weight: 800; }
        QFrame#hero { background: #1B1430; border: 1px solid #65469A; border-radius: 17px; }
        QFrame#card { background: #141220; border: 1px solid #302A45; border-radius: 15px; }
        QLabel#eyebrow { color: #A78BFA; font-size: 10px; font-weight: 800; letter-spacing: 1px; }
        QLabel#heroTitle { color: white; font-size: 24px; font-weight: 800; }
        QLabel#heroCopy { color: #B7B0CC; font-size: 13px; }
        QLabel#section { color: #A8A1BA; font-size: 10px; font-weight: 800; letter-spacing: 1.2px; }
        QLabel#cardTitle { color: #F7F5FF; font-size: 15px; font-weight: 750; }
        QLineEdit, QComboBox, QPlainTextEdit, QListWidget { background: #0E0D18; border: 1px solid #302A45; border-radius: 7px; padding: 8px; selection-background-color: #493276; }
        QPlainTextEdit { font-family: Consolas, monospace; }
        QPushButton#actionButton { color: #C4B5FD; background: #211936; border: 1px solid #40305F; border-radius: 9px; padding: 10px 13px; font-weight: 750; }
        QPushButton#actionButton:hover { background: #30234D; }
        QPushButton#primaryButton { color: #FFFFFF; background: #6D45C7; border: 1px solid #8B5CF6; border-radius: 9px; padding: 11px 14px; font-weight: 850; }
        QPushButton#primaryButton:hover { background: #8057DE; }
        QPushButton:disabled { color: #77718E; background: #181622; border-color: #29243D; }
        QProgressBar { background: #0E0D18; color: #F2F0FF; border: 1px solid #302A45; border-radius: 6px; text-align: center; min-height: 18px; }
        QProgressBar::chunk { background: #7C4DFF; border-radius: 5px; }
        """

def main():
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName("7TPCLAN")
    app.setFont(QFont("Segoe UI", 10))
    window = NexusWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
