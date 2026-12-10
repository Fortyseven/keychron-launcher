# PLAN — Keychron Launcher: Archive, Reverse-Engineer, Rust Replica

> Companion to `KICKSTART.md`. Goal: preserve launcher.keychron.com locally, fully
> understand how it talks to keyboards, and build an offline-capable Rust replica —
> starting with the **Keychron K10 HE** (Hall Effect board).
>
> **Functional scope of the site is mapped in [`SCOPE.md`](SCOPE.md)** (full
> evidence-based feature map + keep/cut tiers). Replica scope decisions reference it.

---

## 0. Recon findings (2026-12-10)

Facts established by inspecting the live site, so we don't rediscover them later:

| Area | Finding |
|---|---|
| Framework | Angular SPA, webpack build, hashed bundles, **~47 lazy chunks** (chunk map embedded in `runtime.*.js`) |
| UI tech | antd-style components, rem-based scaling for a 1920px design; `data-critters-container` (inlined critical CSS) |
| Keyboard transport | **WebHID**: `navigator.hid.requestDevice({filters:[{usage:1, usagePage:140}]})`, plus `navigator.hid.getDevices()` for reconnect |
| Bootloader / flashing | **WebUSB**: `navigator.usb.requestDevice({filters:[{vendorId, productId}]})`; also offers a `driver.exe` download (Windows) |
| Wireless firmware | **Bluetooth DFU over HID** (`bluetoothUpdate`, `getBluetoothDfuVersion`, chunked report writes) |
| Device configs | `https://launcher.keychron.com/static/device/{vendor_product_id}/json/v3.json` (some devices use `v2.json`) — per-model keymap/feature schema |
| Translations | `https://launcher.keychron.com/static/i18n/{LANG}.json` (e.g. `en-US.json`; bare `en.json` 404s) |
| Firmware metadata | `…/vapi/v2/firmware/power?productId=…&version=…`; firmware blobs under an `upload/` path |
| Mirror | `launcher.keychron.cn` serves the same structure (CN edition) |
| Telemetry (excluded) | `erpapik.keychron.cn` (event tracker, AI prompt stats), Google Analytics `G-0J1P4J9MBN` |
| Product catalog | **None exists** (verified): `v2/product/{id}` is per-ID only; device list comes from browser HID enumeration. `vendor_product_id = (VID << 16) \| PID` (decoded from `getVendorProductId`). Known-good reference: M6 8K mouse = `875876425` (VID `0x3434`/PID `0xD049`) |
| Target device | Keychron **K10 HE** — HE firmware (magnetic switches: actuation, rapid trigger, per-key analog). Not QMK. |

**Legal posture (decision, revisitable):** this is preservation + interoperability.
Archive stays **private** (no redistribution of Keychron's copyrighted assets). The
Rust replica re-implements the *protocol* from our own documentation, not their code.

---

## Phase 1 — Archive the site

**Deliverable:** a complete, verified, reproducible snapshot under `archive/` with a
manifest and the scripts that produced it.

### 1.1 Bootstrap the entry point
- [x] Save `index.html`, `runtime.*.js`, `main.*.js`, `polyfills.*.js`, `scripts.*.js`,
      `styles.*.css`, `favicon.ico`, `assets/profile/style.css`, `assets/icon/iconfont.css`
      (and the icon font files it references). — done 2026-12-10
- [x] Record server headers / `Last-Modified` as snapshot provenance. — ETag/Last-Modified
      columns in MANIFEST.tsv

### 1.2 Crawl all bundles (not a blind `wget` mirror)
- [x] Parse the webpack runtime chunk map → deterministic list of every lazy chunk
      (`{id}.{hash}.js`), download all of them. — all 44 fetched, done 2026-12-10
- [x] Scan all JS/CSS for further referenced assets (fonts, images, JSON, source maps if any) and fetch them.
      — plus template-pattern probing (keyLight/joystick/mouse/magnet families → 79 more)
- [x] Re-crawl until no new URLs appear; verify **zero 404s** for real references.
      — done; the only 404s are dead refs *inside the app itself* (documented in
      archive/README.md §Known gaps)

### 1.3 Enumerate and pull the data layer
- [x] **Find the product catalog source** — RESOLVED: there is none. `v2/product/{id}`
      is per-ID; the app enumerates devices via browser HID. ID scheme decoded:
      `vendor_product_id = (VID << 16) | PID`.
- [x] **Pull the K10 HE's `v3.json`** — done 2026-12-10: owner's `lsusb` gave VID
      `0x3434`/PID `0x0EA7` → product id `875826855` = "Keychron K10 HE V3 ANSI RGB"
      (category HE系列). v3.json (29.5 KB) + product/firmware API responses archived.
      **This unblocks the deferred scope decision (SCOPE.md §6, open question 6).**
- [x] ~~Download device JSONs for every product found~~ — impossible by design (no
      catalog); M6 8K archived as schema reference (mouse-type v3.json, differs from
      keyboard definitions — noted for Phase 2).
- [x] Extract the supported-language list from the bundle; download all `static/i18n/*.json`.
      — 35 locales × 2 hosts, byte-identical between .com and .cn.
- [x] Query firmware metadata for the K10 HE — `v2/product/{id}` + `v2/firmware/{id}`
      archived (one release: v1.0.0, 2026-07-24). The `v2/firmware/power` check needs
      the device's *current* version, which only the board reports over HID → Phase 2.
- [x] Firmware blobs — K10 HE v1.0.0 bin (141 KB) archived under `archive/external/`
      (hosted on Shopify CDN). Full sweep stays opt-in — and is moot anyway: with no
      catalog endpoint, other products' IDs are unobtainable without hardware.

### 1.4 Manifest & reproducibility
- [x] `archive/MANIFEST.tsv`: `url, local_path, sha256, bytes, fetched_at, category`.
- [x] `archive/README.md`: what this is, when snapshotted, how to re-run, legal note.
- [x] Crawler lives in `tools/archive/` and is re-runnable (idempotent; conditional
      GETs by ETag/Last-Modified) so we can re-snapshot if the site changes.

**Scope tiers (proposed default):**
- **Tier 1 (do now):** everything `launcher.keychron.com` references, incl. static JSON/i18n.
- **Tier 2 (do now, cheap):** same static assets from `launcher.keychron.cn` (diff them —
  CN/EN may differ; that difference is itself a finding).
- **Tier 3 (opt-in):** firmware binaries for all models.
- **Never:** telemetry domains, GA, driver.exe (Windows-only, not relevant to the replica).

---

## Phase 2 — Dissect, document, smoke-test

**Deliverable:** `docs/protocol.md` (byte-level) + passing out-of-browser tests against
the K10 HE over USB.

### 2.1 Make the bundle legible
- [ ] Beautify/organize the archived chunks into `analysis/src/` (tooling choice:
      `prettier` + manual module tagging, or a deobfuscation pass). No de-minified code
      ships in the replica — this is reading material only.
- [ ] Identify and annotate the key modules: HID transport, report framing/codecs,
      device-JSON schema consumer, feature modules (keymap editor, RGB, macros, HE tuning,
      firmware flow), i18n, settings persistence.

### 2.2 Document the protocol
- [x] `docs/protocol.md` — written 2026-12-10 from static analysis: handshake sequence,
      both transport families (FR/VIA report-0 path; "8k" report-178 path with 0xAA 0x55
      framing), full command tables (VIA 0x01–0x15, KC extensions 0xA0–0xAC, KC_HE/AMC
      ×19, KC_RGB ×10, KC_MISC partial, legacy debounce 0xB0), verified wire formats,
      endianness rules, timeouts/retries, firmware flow.
- [ ] Append byte-level examples **captured from the K10 HE** (see 2.3) — doc is
      evidence-based from code; live captures will confirm/extend it.
- [ ] Device-JSON v3 schema write-up — K10 HE's schema fields already analyzed
      (name/vendorProductId/firmwareVersion/feature/extra.he/menus/keycodes/
      customKeycodes/matrix/layouts); dedicated doc lands with 2.4 feature inventory.

### 2.3 Smoke tests outside the browser (K10 HE, USB)
- [ ] Pick harness language: start with a thin Rust crate (`hidapi` bindings) since the
      endgame is Rust anyway; Python only if Rust friction appears.
- [ ] Test ladder, least → most invasive:
  1. Enumerate HID devices, find the K10 HE's VID/PID.
  2. Open, identify, read a basic status/query (proves framing).
  3. Read the full keymap; compare against the device JSON's expectations.
  4. Write a single test key remap → verify → **restore original keymap**.
  5. (Later, only after 1–4 are solid) lighting/macro reads; firmware read-only queries.
- [ ] **No firmware flashing during smoke tests.** Flashing is last, separately gated,
      and only with a known-good firmware file + recovery path documented.
- [ ] Record captured traffic as fixtures (`tests/fixtures/`) for regression tests.

### 2.4 Feature inventory (feeds Phase 3)
- [ ] From K10 HE's `v3.json` + UI strings + protocol docs, produce
      `docs/features.md`: every feature Launcher offers this board, with protocol support
      level (verified / inferred / unknown). This is the menu Phase 3 gets scoped against.

**Phase 2 gate:** protocol doc reviewed + test ladder steps 1–4 green → then design Phase 3.

---

## Phase 3 — Rust replica (design intentionally deferred)

Per KICKSTART.md, we design this *after* Phase 2 tells us what's feasible. Provisional
shape, to be confirmed at the gate:

- [x] **Scope = SCOPE.md §8 — APPROVED by owner 2026-12-10** (as-is, after K10 HE
      v3.json arrived): IN = board-proven core; UNKNOWN row deferred to Phase 2
      protocol capture; OUT = mouse/trackball/screens/knob/joystick/BT-DFU/QMK-VIA/
      AI/Assistant/telemetry.
- [ ] **Core first:** a Rust library crate — device transport (hidapi), protocol codec,
      device-JSON handling — driven by a CLI (`keychron-launcher` binary) with
      subcommands (`info`, `keymap get/set`, `lights`, …). CLI proves the protocol and
      doubles as the TUI's backend.
- [ ] **TUI candidate:** ratatui (fast to ship, keyboard-native, fits the "offline tool"
      goal). **GUI candidate:** egui/iced/slint — only if the feature inventory shows
      features that demand graphical editing (e.g. keymap layout canvas, RGB previews).
- [ ] **Offline by construction:** bundle the archived device JSONs + i18n into the binary
      (or a sidecar data dir); zero calls to Keychron servers at runtime. Firmware updates,
      if ever supported: manual file input, never silent downloads.
- [ ] Reuse Phase 2's fixtures as the test suite; add a mock-HID transport so CI can run
      without hardware.

---

## Open questions (answer as we go)

1. **K10 HE connection mode used for testing** — assumed wired USB-C (WebHID-equivalent);
   confirm. BT/2.4G paths are out of scope for now per your answer.
2. **Product catalog source** — RESOLVED: none exists (see §0); K10 HE's ID must come
   from the owner's hardware (`lsusb` / Hardware IDs).
3. **Firmware blob scope** — K10 HE only (default) vs. full sweep?
4. **Archive location/backup** — stays in this repo (gitignored?) or separate repo?
5. **Phase 3 TUI vs GUI** — decided at the Phase 2 gate, informed by `docs/features.md`.
6. **Replica scope tiers** — **RESOLVED 2026-12-10**: approved as-is (SCOPE.md §8);
   UNKNOWN-row features (macros, snap tap, simultaneous keys, debounce, polling rate)
   to be settled by the Phase 2 protocol capture.

## Risks & mitigations

| Risk | Mitigation |
|---|---|
| HE protocol is undocumented and board-specific | Evidence-based doc from real captures (2.2/2.3); never invent opcodes |
| Bricking risk on write/flash experiments | Test ladder ends at keymap-remap-with-restore; flashing separately gated; recovery procedure documented first |
| Site changes or disappears | Phase 1 snapshot is dated + hash-manifested; crawler re-runnable |
| Report-size/framing assumptions differ from spec | Verify every assumption against live device before documenting it |
| Scope creep into full site clone | Phase 3 is scoped by `docs/features.md`, not by the site's full surface |

## Repo layout (as it emerges)

```
keychron-launcher/
├── KICKSTART.md        # origin brief
├── PLAN.md             # this file
├── SCOPE.md            # functional-scope report (pre-Phase-2 gate)
├── archive/            # Phase 1 snapshot (gitignored? see open q.4)
│   ├── MANIFEST.tsv
│   └── README.md
├── tools/archive/      # re-runnable crawler
├── analysis/           # Phase 2: beautified bundle reading material
│                       #   (recon artifacts currently in /tmp/kc-probe — promote in Phase 1)
├── docs/               # protocol.md, features.md
└── replica/            # Phase 3: Rust workspace (crate layout decided at gate)
```