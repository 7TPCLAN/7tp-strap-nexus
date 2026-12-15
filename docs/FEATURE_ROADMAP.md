# 7TP Nexus Strap — Feature Expansion Roadmap

**PLAY. CREATE. OPTIMIZE.**  
This roadmap records the requested feature direction. A feature listed here is planned, not implemented, until it has working code and has been tested.

## 1. Mods

| Feature | Planned behavior | Notes |
|---|---|---|
| Headless | Optional local avatar appearance preset | Prefer supported in-experience/avatar controls; no client patching. |
| Animation Changer | Choose official Roblox animation assets where the experience supports them | Experience permissions and asset ownership may limit use. |
| Cursor Changer | Import PNG cursor images | Apply only through supported UI/customization paths. |
| Shift Lock Changer | Custom shift-lock cursor | Compatibility-dependent. |
| Font Changer | Import TTF/OTF font previews and presets | Roblox UI replacement may require unsupported client modification; keep preview/export separate. |
| Sound Changer | Import and preview OGG/MP3/WAV files | No replacing Roblox client/game assets without a supported mechanism. |
| Emoji Changer | Emoji appearance presets | UI-only preview first. |
| Emote Wheel Background | Custom image/color presets | Apply only where supported. |
| Avatar Background | Custom avatar-preview background | Launcher-side preview first. |
| UI Recolor | Color/gradient theme editor | Native Nexus theme first; Roblox integration only if supported. |
| FastFlag Editor | Search, validate, and export settings | Respect Roblox's supported/allowlisted settings; no injection into running clients. |
| Auto Start | Configure up to five user-selected desktop apps | Explicit opt-in and visible app paths. |
| Close Crash Handler | Not planned | Avoid suppressing crash reporting or interfering with Roblox diagnostics. |
| Multi Instances | Not planned for initial roadmap | Avoid account/session workarounds and unsupported client behavior. |
| NVIDIA Profile Inspector | Link to official NVIDIA tools/documentation | Requires NVIDIA GPU; no hidden-driver tweaks in-app initially. |

## 2. In-game addons / companion HUD

Initial safe companion overlay candidates:
- FPS and play-time display.
- Clock.
- Keystrokes display.
- Custom crosshair.
- Player-independent game/session information where reliably available.
- HUD editor for position, size, opacity, and colors.
- Profiles for saving HUD layouts.
- Notifications controlled by the user.

Compatibility-dependent ideas requiring research and explicit testing:
- Ping, game region, player list, player info/health, game map.
- Weather, motion blur, ambient, shadows, time, field of view, fog, particles, free zoom, exposure.
- VSync and frame-rate controls.
- Auto rejoin and friend notifications.
- Sound player and background clips.

The companion HUD must not read private game data, inspect protected process memory, inject code, or evade anti-cheat. Overlay visibility controls must be transparent; no stealth or stream-evasion feature.

## 3. In-game menu

Planned companion-app menu sections:
- Edit HUD.
- Profiles.
- Settings and supported configuration export.
- Local media library for user-imported assets.

Not planned:
- Injecting FastFlags into an already-running Roblox process.
- Scraping private/protected client caches.
- Replacing live game assets with an unverified patcher.
- Automated server hopping or other behavior that circumvents Roblox controls.

## 4. Game settings

Potential settings to investigate and implement only when supported by Roblox/Windows:
- Resolution and windowed/fullscreen preferences.
- Windows DPI guidance.
- Mouse sensitivity and vertical-axis preferences stored as Nexus profiles (not forced into Roblox).
- Volume guidance and supported Windows audio controls.
- Process priority with conservative defaults and clear warnings.
- Reduced-motion preferences where exposed by the app/experience.
- Chat visibility where supported by the experience.

Not planned as direct client overrides: GPU/rendering injection, MSAA forcing, texture-file patching, voxelizer freezing, CPU affinity hacks, artificial RAM limits, preferred-region forcing, blocking Roblox captures, or undocumented settings. Any safe Windows-level option must be clearly labeled and reversible.

## 5. Launcher

Planned launcher improvements:
- Roblox web pages embedded or opened through official Roblox endpoints.
- Roblox Player and Studio detection and launch status.
- Recent games and shortcuts where official links are available.
- Roblox version/install status; version switching only if Roblox provides a supported route.
- Account area linking to official account management; no credential storage or automated account switching.
- Discord Rich Presence only with user consent and a clear privacy toggle.
- Notification duration, position, and count.
- Startup and system-tray options.
- Exportable/importable Nexus Packs.
- Localization framework, initially English; Portuguese, Spanish, French, and German translations can follow.

## 6. Delivery phases

1. **Foundation:** feature registry, settings schema, permissions, import validation, backups, and clear implemented/planned labels.
2. **Low-risk desktop features:** launcher quality-of-life, profiles, theme editor, cursor previews, media previews, clock, keystrokes, play-time and FPS overlay where reliable.
3. **Customization:** supported animation/theme/asset workflows and portable Nexus Packs.
4. **Advanced integrations:** investigate compatibility and platform support before committing to any client-facing feature.
5. **Quality:** automated tests, Windows hardware testing, accessibility, localization, packaging, and release notes.

## Safety and compatibility

- Never advertise a feature as working until it has been implemented and tested.
- Do not bypass anti-cheat, inject into Roblox, inspect protected process memory, or hide activity from screenshots/recordings.
- Do not store Roblox passwords, session cookies, or authentication tokens.
- Keep risky or unsupported client-file modifications out of the default build.
- Back up user settings before any reversible Windows configuration change.
- Clearly label platform limitations and experimental features.
