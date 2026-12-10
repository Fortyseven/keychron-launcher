# SCOPE — What launcher.keychron.com Actually Is

> Functional-scope report produced before Phase 2, to decide what the Rust replica
> should and shouldn't target. Evidence base: full bundle set (44 lazy chunks +
> entry bundles, ~8.9 MB JS) and all 35 i18n locale files (en-US as the feature
> catalog), analyzed 2026-12-10. Items marked *(inferred)* are reasoned, not verified.

---

## 1. Executive summary

Keychron Launcher is **not a keyboard configurator — it's a product-ecosystem
control platform** spanning three devices classes, four transport layers, a
cloud-connected AI agent, and a desktop companion app. The offline-critical core
(HID communication, keymap, lighting, HE tuning, macros, profiles) is a minority
of the total surface area.

Three architectural facts drive every scoping decision:

1. **The web app is only half the product.** A desktop app ("Keychron Assistant")
   is downloaded from the site and talks to the web app over
   `ws://localhost:23333` (and a second local service on `ws://localhost:40003`,
   *(inferred)* used for the cross-device features). Features like Quick Start
   (bind apps/URLs to keys) and cross-screen file transfer **do not work without it**.
2. **AI is baked deep in.** "Keychron AI" chat can connect devices, remap keys,
   set lighting, create macros, and undo remaps (agent-style tool use — the bundle
   ships LangChain/LangGraph). It calls a server-side LLM proxy
   (`launcher.keychron.cn/api/v1/chat/completions`, DeepSeek) **and** can run
   against a **local Ollama** (`http://127.0.0.1:11434`). There are also AI-coding
   macro-pad templates (codex/claude profiles + dictation keys) and AI-generated
   lighting glyphs.
3. **Per-device capability is data-driven.** What a specific board can do is
   defined by its `static/device/{id}/json/v3.json` + firmware version, not by
   the app. The K10 HE's real feature list is unknown until we pull its JSON
   (Phase 1, task 1.3).

## 2. Evidence base

| Artifact | Amount | Notes |
|---|---|---|
| Entry bundles | 5 (index, runtime, main, polyfills, scripts) | main.js = 3.3 MB |
| Lazy chunks | 44, all fetched, zero 404s | 5.3 MB total; chunk 547 alone is 1.4 MB (LangChain + Ollama client) |
| Styles | 1 CSS (572 KB) + profile/icon CSS | |
| i18n | 35 locales, 4.0 MB | en-US.json = 100 KB feature catalog |
| Data endpoints found | i18n, device JSON v2/v3, `v2/firmware/power`, AI proxy, telemetry | §5 |

## 3. Device classes supported

| Class | Evidence | Relevant to us? |
|---|---|---|
| Keyboards — QMK-based | QMK Toolbox driver flow, `qmk_lighting` tab, VIA JSON import | No (K10 HE is not QMK) |
| Keyboards — HE (Hall Effect) | `keyboard_he` "HE Mode" menu, `magnet.*` namespace | **Yes — the K10 HE** |
| Keyboards — other/wireless | BT DFU firmware, `wt_lighting` tab *(inferred: wireless variant lighting)* | Partially (if K10 HE is tri-mode) |
| Mice | `mouse.*` (40 namespaces: DPI, gestures, buttons, scroll, haptics, profiles, `mouse_4k`) | No hardware → defer |
| Trackballs | `trackball.*`, sensor angle adjustment, trackball scroll speed | No hardware → defer |
| Receivers/dongles | `fr_firmware` "Receiver Update" | Only if K10 HE ships a 2.4G dongle we update |
| Keyboards with screens | `keyboard.screen`, `screen.*` (wallpaper ≤240×240, clock/typing modes, brush tools) | Unknown for K10 HE — device JSON will say |

## 4. Functional map (complete)

### 4.1 Connectivity & device management
- WebHID pairing (`usage:1, usagePage:140` filter), `getDevices()` reconnect, device picker
- WebUSB for bootloader/flashing (vid/pid filters); Windows driver + QMK Toolbox flows
- Layout-language detection & switch (keycap sets per OS: Win/Mac/Linux)
- OS key-switch assistant (Win↔Mac Alt/Win↔Cmd), onboarding tour
- Connection guide (cable / 2.4G receiver; "some models only support wired mode")

### 4.2 Keymap
- Per-layer editing (multi-layer, MO/TG-style layer keys, layer display vs functional layers)
- Action menu per key: Remap, Macro, **Key Combo**, Launch App, Launch Web, DPI cycle, trackball gesture/DPI
- **Simultaneous keys** (up to 4 keys pressed together → tap/hold outputs, combo timeout, tapping term)
- Mod-tap (hold = modifier / tap = key), **Snap Tap** (magnetic keys only), advanced/super keys
- Knob/encoder customization (firmware-gated), DPI keys, scroll wheel / side pad / touchpad tabs (mouse-class)
- Key combos & special keys catalog (BTH1/BTH2 host switching, etc.)

### 4.3 Macros
- Record / text / code-input / mouse actions, fixed & dynamic delays, loop modes & counts, up to 200 macros

### 4.4 Lighting
- Per-key RGB with region painting (brush/fill/eraser), RGB zones, **timeline effects** (2 zones, scheduled loops)
- 24 named global effects (Breathing, Band Spiral Val, Typing Heatmap, Digital Rain, Reactive Splash…)
- Light bar / LED strip, brightness, color pickers, **AI glyph generation** for key letters (calls DeepSeek proxy)
- Keyboard-screen effects (if screen hardware): solid/breathing/cycle/marquee, clock, typing, wallpaper upload

### 4.5 HE / magnetic-switch engine (the K10 HE core)
- Per-key **actuation distance** + **Rapid Trigger** (press/release distances, sensitivity, global set-all)
- **Calibration** workflow (per-key press-to-bottom, live UI feedback) + trigger demo
- **Switch-type registry** (Gateron Jade, Kailh Aurora, Keychron Lime-fast, Starry Pupil, TTC Horse, TTC KOM) with hot-swap recalibration flow
- **Rocker/analog curves** ("Rocker Curve Settings", analog curve profiles), joystick/stick button mapping & key-emulation
- **Debounce engine**: 5 modes (none, eager/per-key, defer/global, eager-defer), response time, scan rate, sub-10ms override with double-click warning
- NKRO toggle (6KRO fallback), polling rate per connection mode (BT fixed 125 Hz), performance modes (battery/normal/high), sleep & backlight-off timeouts
- Onboard HE profiles (Fn+P+Z/X/C quick-switch), DKR/PDO max-trigger-count

### 4.6 Mouse / trackball (no hardware — defer)
- DPI stages & dynamic DPI, gesture engine (68 gesture actions: clipboard, media, dictation, shortcuts…)
- Button remap (79 entries), scroll/wheel config, haptic feedback (motor strength), anti-interference, sensor angle calibration, optical/magnetic/haptic switch variants, mouse firmware flow ("press K,E,Y to enter HID"), 4K-polling variant

### 4.7 Firmware
- Keyboard firmware: version check (`v2/firmware/power`), WebUSB flash, history list, rollback, size/date metadata
- Wireless firmware via **Bluetooth DFU over HID** (chunked report writes)
- Receiver firmware update; "Sync Quick Start" during update *(inferred: re-pushes Assistant bindings)*

### 4.8 Profiles & configuration persistence
- Onboard profile slots + **browser-local profiles** (written to keyboard on switch), export/import/share JSON
- VIA JSON import path (for QMK devices), raw "Json Setting" view/edit
- App-linked profiles ("Link App") *(inferred: per-application keymap switching via Assistant)*

### 4.9 Testing & sounds
- Key test matrix, type test (exp tools), **per-key sound binding** (built-in sounds or uploaded audio MP3/WAV/OGG/M4A, storage-limited)

### 4.10 AI & Assistant (cloud/desktop-dependent)
- Keychron AI chat: device connect, remap, lighting, macros, undo — models: DeepSeek v4 flash/pro, MiMo v2.5(-pro); **local Ollama supported**; deep-thinking toggle; usage telemetry to `erpapik.keychron.cn`
- AI-coding macro-pad templates (codex/claude/custom profiles), dictation key setup (macOS guided flow)
- Assistant desktop app: Quick Start (apps/URLs bound to keys, limit 5), cross-screen file transfer (send/receive, history, trust-device pairing), accessibility-permission onboarding, autostart

### 4.11 Misc
- Settings (language ×35, theme/appearance, device info, release notes), Help Center, User Manual, Feedback, "Legacy version" link, factory reset

## 5. Network dependency map

| Endpoint | Purpose | Needed offline? |
|---|---|---|
| `launcher.keychron.com/static/i18n/*.json` | UI text | Archive & bundle (done in Phase 1) |
| `…/static/device/{id}/json/v3.json` (+v2) | Device capability schema | **Critical** — archive |
| `…/vapi/v2/firmware/power` | Firmware version check | Replicable locally / manual firmware input |
| `launcher.keychron.cn/api/v1/chat/completions` | AI LLM proxy (DeepSeek) | Cut or make optional (Ollama/local) |
| `erpapik.keychron.cn/*` | Telemetry + AI usage stats | Cut |
| `googletagmanager.com` (G-0J1P4J9MBN) | Analytics | Cut |
| driver.exe / QMK Toolbox / Assistant downloads | Windows drivers, desktop app | Out of scope for replica |
| `ws://localhost:23333`, `ws://localhost:40003` | Assistant + local services | Cut (or reimplement later) |
| `http://127.0.0.1:11434` | Ollama (local LLM) | Optional future integration |

**Good news:** nothing in the *device-communication* path requires the internet.
All cloud dependencies are AI, telemetry, or firmware *distribution* — the HID
protocol itself is fully local.

## 6. Scoping implications

### Tier A — required for the K10 HE replica (offline-capable)
HID connect/identify → device JSON load → keymap edit (layers, combos, simultaneous,
mod-tap, snap tap) → HE tuning (actuation, RT, calibration, debounce, scan rate,
NKRO, polling) → macros → lighting → onboard profiles + import/export → key test.
All of this is protocol work we can verify against one board.

### Tier B — cheap to include, no hardware needed
Settings/i18n (bundle archived JSONs), factory reset, device info, JSON config
view, profile share-files. *(Some gated on K10 HE capabilities — device JSON decides.)*

### Tier C — defer (no hardware / no value offline)
Mouse & trackball suites, keyboard-screen features (unless K10 HE has a screen —
unknown), QMK/VIA paths, receiver updates.

### Tier D — cut (contradicts the offline goal or duplicates effort)
Keychron AI chat + LLM proxy, Assistant desktop integration (Quick Start,
cross-screen file transfer), telemetry, analytics, AI glyph generation
(could be revisited with a local model later).

### Firmware — special case
The *update mechanism* (WebUSB + BT DFU) is protocol we should **document** in
Phase 2 (risk noted in PLAN.md), but *distribution* stays out: replica takes
user-supplied firmware files, never downloads.

## 7. Unknowns that could change this report

1. ~~**K10 HE's actual capability set**~~ — RESOLVED 2026-12-10: no screen, knob,
   joystick, or BT DFU; see §8.
2. ~~**Product catalog source**~~ — RESOLVED: none exists (per-ID API only);
   `vendor_product_id = (VID << 16) | PID`.
3. **Port 40003's role** — *(inferred)* cross-device/file-transfer service; only
   matters if we ever touch Tier D.
4. Whether K10 HE configuration is stored **on-board** (profiles) or host-side —
   affects profile design. Protocol capture (Phase 2) will show.
5. **Which UNKNOWN-row features the K10 HE firmware actually implements** (macros,
   snap tap, simultaneous keys, debounce, polling rate) — Phase 2.

## 8. Scope decision (approved 2026-12-10)

After Phase 1 delivered the K10 HE's `v3.json` (product id `875826855`, "Keychron
K10 HE V3 ANSI RGB": `feature: ["HE"]`, actuation 0.2–3.3 mm, 25 lighting effects
incl. Per Key RGB + Mix RGB, tri-mode BT1–3/2.4G/wired, onboard profiles 1–3,
WebUSB flashing yes / Bluetooth DFU **no**), the owner approved the following split:

- **IN (board-proven):** HID connect/identify · keymap editing · HE tuning
  (actuation, rapid trigger, calibration) · lighting (25 effects, per-key) ·
  onboard profiles + import/export · battery/host status · firmware update via
  user-supplied file · key test.
- **UNKNOWN → settled by Phase 2 protocol capture:** macros, snap tap, simultaneous
  keys, debounce/scan-rate, polling-rate settings (app-level features not visible
  in v3.json).
- **OUT:** mouse/trackball suites · screens · knob/joystick · Bluetooth DFU ·
  QMK/VIA import paths · AI/Assistant/telemetry/analytics.

Consequence: the replica is a focused, fully-offline HE keyboard tool with zero
cloud dependencies.