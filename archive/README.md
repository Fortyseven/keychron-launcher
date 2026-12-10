# archive/ — Preservation snapshot of Keychron Launcher

Snapshot of **launcher.keychron.com** (and the static-asset mirror of
launcher.keychron.cn) taken **2026-12-10**, for offline preservation and
reverse-engineering of the web keyboard-configuration app. See `../SCOPE.md`
for what the site does and `../PLAN.md` for the project plan.

## Layout

```
archive/
├── README.md          # this file
├── MANIFEST.tsv       # every URL fetched: host, url, path, sha256, bytes,
│                      #   status, fetched_at, etag, last_modified, category
├── .crawl-state.json  # conditional-GET state (ETags/Last-Modified) — do not edit
├── com/               # mirror of https://launcher.keychron.com (URL paths preserved)
│   ├── index.html, runtime/main/polyfills/scripts/styles + 44 lazy chunks
│   ├── static/i18n/*.json      (35 locales)
│   ├── static/device/875826855/json/v3.json   (Keychron K10 HE V3 ANSI RGB)
│   ├── vapi/…                  (API reference responses)
│   └── assets/…                (all site imagery/sounds/fonts, 189 files)
├── external/          # off-host artifacts (firmware bins on CDNs), path-attributed
└── cn/                # mirror of https://launcher.keychron.cn static assets only
    └── static/i18n/*.json      (35 locales — byte-identical to com/ as of snapshot)
```

## Re-running (idempotent)

```sh
python3 ../tools/archive/archive.py        # full .com mirror
python3 ../tools/archive/archive.py --cn   # .cn static assets only
```

Conditional GETs skip unchanged files; extra URLs (device JSONs, API responses)
are listed in `../tools/archive/discovered-urls.txt` and fetched automatically.
Statuses in the manifest: `ok` (fetched), `304` (unchanged), `missing` (404
page), `error:*` (probed, not found — kept as provenance).

## Known gaps & quirks (verified, not oversights)

1. **No product catalog exists.** `v2/product/{id}` is per-ID only; the app
   builds its device list from browser HID enumeration. `vendor_product_id`
   is `(VID << 16) | PID` (decoded from `getVendorProductId` in main.js).
   Product JSONs can therefore only be pulled for IDs we obtain elsewhere
   (hardware, user reports). Two reference products are archived: **M6 8K**
   (mouse), id `875876425` = VID `0x3434` / PID `0xD049`, and the project's target
   **K10 HE V3 ANSI RGB**, id `875826855` = VID `0x3434` / PID `0x0EA7` (v3.json,
   product + firmware API responses, and its v1.0.0 firmware bin under external/).
2. **Runtime-constructed asset URLs** were expanded by probing template
   patterns (keyLight effects, joystick, mouse theme variants, magnet icons);
   results live in discovered-urls.txt. Two template families remain
   unexpanded because their variables resolve from device/runtime data:
   `assets/menu/${icon}${theme}.png` and `assets/keyboard/${name}${theme}.png`.
3. **Dead references inside the app itself**: `assets/joystick/15–29.png` and
   several others 404 on the live server (the app references files that no
   longer exist). Recorded as `error:404` in the manifest.
4. Product cover images (`upload/device/…`) are dead links on both hosts.
5. `.com` vs `.cn`: i18n sets are byte-identical (2026-12-10). Device/firmware
   data on `.cn` was not enumerated (same no-catalog limitation).

## Legal

Private preservation snapshot for interoperability/research. Keychron's
assets remain their copyright — **do not redistribute this directory**.
The Rust replica (Phase 3) re-implements protocols from our own
documentation, not from this code.