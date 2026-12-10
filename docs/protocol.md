# Keychron Launcher — Keyboard Protocol (static analysis)

> **Status:** derived from static analysis of the archived web bundles (Phase 2.1/2.2).
> Everything marked **[code]** is read directly out of the bundle; everything marked
> **[device]** still needs verification against the K10 HE over real HID (Phase 2.3).
> Evidence line numbers refer to `analysis/src/main.beautified.js` (js-beautified copy
> of `main.feac53d244a9d2a4.js` from the 2026-12-10 archive snapshot).
>
> Target device: **Keychron K10 HE V3 ANSI RGB** — VID `0x3434`, PID `0x0EA7`,
> vendor_product_id `875826855` = `(0x3434 << 16) | 0x0EA7` **[code]** (L69432
> `vendorProductId(o,d){return 65536*o+d}`).

## 1. Architecture

The app contains **two protocol families** and a built-in device simulator:

| Family | Transport | Used by |
|---|---|---|
| **FR/VIA path** | WebHID `sendReport(0, 32-byte buffer)`, responses matched on `report[0] == cmd` | Keychron keyboards incl. HE boards (class at L30313, module 9789) |
| **"8k" path** | WebHID `sendReport(178, buffer)`, `0xAA 0x55` response framing | 8K-polling family; mice (class at L30007, module 24823). **Whether the K10 HE uses this path too is an open question (§9)** |

Both sit on `navigator.hid`. The app's default connection filters **[code]**:

```js
[{usage: 97, usagePage: 65376},   // 0xFF60 / usage 97
 {usage: 1,  usagePage: 140},     // 0x008C / usage 1
 {usage: 1,  usagePage: 65473},   // 0xFFC1 / usage 1
 {usage: 1,  usagePage: 65290}]   // 0xFF0A / usage 1
```

The FR/VIA wrapper also special-cases **Nordic mice** via collection
`usage=1, usagePage=65290` (0xFECA) **[code]** (L30039).

## 2. FR/VIA transport (the likely K10 HE path)

**Out:** every command is a 32-byte `Uint8Array`, sent as HID output report
**ID 0** (`write(x){ this.hid.sendReport(0, x) }`, L30346).

**In:** `inputreport` events → raw `Uint8Array` → `report$` stream; every
service filters on `report[0] === commandByte` (and often `report[1]` subcommand).

### 2.1 Connection handshake (init sequence) **[code]** (L30462 `init()`)

Executed in order, each waits for the previous:

| # | Command | Request bytes | Response parse |
|---|---|---|---|
| 1 | `FR_GET_PROTOCOL_VERSION` `0xB1` | `[0xB1, 0, …]` | `version = LE16(report[1..2])`; features = bit-strings of `report[3]`, `report[4]` |
| 2 | `FR_GET_STATE` `0xB2` | `[0xB2, 0, …]` | `vid = LE16(report[2..3])`, `pid = LE16(report[4..5])`, `connected = report[6]==1`, `vpid = (vid<<16)\|pid` |
| 3 | `FR_GET_FW_VERSION` `0xB3` | `[0xB3, 0, …]` | ASCII of non-zero bytes `report[1..]` |
| 4 | VIA `GET_PROTOCOL_VERSION` `0x01` | `[0x01, 0, …]` | `viaVersion = report[2]`; **2500 ms timeout**; failure ⇒ "keyboard not support wireless" error path |
| 5 | `GET_KEYBOARD_VALUE` sub `4` | `[0x02, 4, 0, …]` | `jsonVersion = BE32(report[2..5])`; values > 100 are treated as 0 |

`FR_*` enum (L57988): `0xB1` GET_PROTOCOL_VERSION, `0xB2` GET_STATE,
`0xB3` GET_FW_VERSION, `0xB5` CTL_GAMEPAD_RPT_ENABLE (`[0xB5,1,on/off]` set,
`[0xB5,2]` get → `report[2]==1`), `0xBA` DFU_OVER_VIA.

Note step 4's error text — the VIA layer is expected to work **over wireless
connections**; wired-only fallback behaviour is **[device]**.

## 3. Command sets **[code]** (enum at L58010, module 44040)

### 3.1 VIA-standard commands (shared with the open VIA protocol)

| Cmd | Name | Cmd | Name |
|---|---|---|---|
| `0x01` | GET_PROTOCOL_VERSION | `0x0C` | DYNAMIC_KEYMAP_MACRO_GET_COUNT |
| `0x02` | GET_KEYBOARD_VALUE | `0x0D` | DYNAMIC_KEYMAP_MACRO_GET_BUFFER_SIZE |
| `0x03` | SET_KEYBOARD_VALUE | `0x0E` | DYNAMIC_KEYMAP_MACRO_GET_BUFFER |
| `0x04` | DYNAMIC_KEYMAP_GET_KEYCODE | `0x0F` | DYNAMIC_KEYMAP_MACRO_SET_BUFFER |
| `0x05` | DYNAMIC_KEYMAP_SET_KEYCODE | `0x10` | DYNAMIC_KEYMAP_MACRO_RESET |
| `0x06` | DYNAMIC_KEYMAP_CLEAR_ALL | `0x11` | DYNAMIC_KEYMAP_GET_LAYER_COUNT |
| `0x07` | CUSTOM_MENU_SET_VALUE ≡ BACKLIGHT_CONFIG_SET_VALUE | `0x12` | DYNAMIC_KEYMAP_GET_BUFFER |
| `0x08` | CUSTOM_MENU_GET_VALUE ≡ BACKLIGHT_CONFIG_GET_VALUE | `0x13` | DYNAMIC_KEYMAP_SET_BUFFER |
| `0x09` | CUSTOM_MENU_SAVE ≡ BACKLIGHT_CONFIG_SAVE | `0x14` | DYNAMIC_KEYMAP_GET_ENCODER |
| `0x0A` | EEPROM_RESET | `0x15` | DYNAMIC_KEYMAP_SET_ENCODER |
| `0x0B` | BOOTLOADER_JUMP | | |

(The backlight trio reuses codes 7/8/9 — the device disambiguates by context.
`CUSTOM_MENU_*` is how the K10 HE's v3.json `menus` (Lighting/Backlight) are
read and written.)

### 3.2 Keychron extension commands

| Cmd | Name | Purpose |
|---|---|---|
| `0xA0` | KC_GET_PROTOCOL_VERSION | Keychron-side protocol version |
| `0xA1` | KC_FIRMWARE_VERSION | Firmware version |
| `0xA2` | KC_GET_SUPPORT_FEATURE | Capability flags (`report[3]` parsed, 500 ms timeout) |
| `0xA3` | KC_GET_CURRENT_LAYER | Active layer |
| `0xA7` | KC_MISC_CMD_GROUP | See §3.5 |
| `0xA8` | KC_RGB | Lighting; see §3.4 |
| `0xA9` | KC_HE | Hall Effect; see §3.3 |
| `0xAB` | KC_FACTORY | Factory functions |
| `0xAC` | KC_SCREEN | Keyboard screens (K10 HE: not present in its v3.json) |

### 3.3 KC_HE `0xA9` — AMC subcommands (L58013)

| Sub | Name | Wire format (verified usages) |
|---|---|---|
| `0x01` | AMC_GET_VERSION | `[0xA9, 0x01]` |
| `0x10` | AMC_GET_PROFILES_INFO | `[0xA9, 0x10]` → profile info list |
| `0x11` | AMC_SELECT_PROFILE | select onboard profile |
| `0x12` | AMC_GET_PROFILE_BUFFER | `[0xA9, 0x12, profile, off&0xFF, off>>8, 30]` → response `slice(6,32)` (26-byte chunks); offset echoed in `[3][4]`, constant `30` in `[5]` |
| `0x13` | AMC_SET_PROFILE_NAME | rename profile |
| `0x14` | AMC_SET_TRAVAL | `[0xA9, 0x14, profile, workMode, press, sens_press, sens_release, keyMode, …buffer]`; buffer appended only when `keyMode==0`; ack = `report[2]` |
| `0x15` | AMC_SET_ADVANCE_MODE | `[0xA9, 0x15, profile, workMode?, row, col, position, dist0, dist3, dist1, dist2, …keycodes]` (per-key); also used as `[0xA9, 0x15, profile, 0, config, ?]` for whole-profile apply |
| `0x16` | AMC_SET_ACT_ON_AXIS | actuation-on-axis (joystick/rocker) |
| `0x1D` | AMC_RESET_SINGLE_KEY | reset one key's HE params |
| `0x1E` | AMC_CLEAR_PROFILE_BUFFER | clear profile storage |
| `0x1F` | AMC_SAVE_PROFILE_BUFFER | `[0xA9, 0x1F, profile]` → ack `report[2]` |
| `0x20` | AMC_GET_CURVE | `[0xA9, 0x20]` → 4 coordinate pairs (rocker/analog curve) |
| `0x21` | AMC_SET_CURVE | `[0xA9, 0x21, x0,y0, x1,y1, x2,y2, x3,y3]` |
| `0x30` | AMC_GET_REALTIME_TRAVEL | `[0xA9, 0x30, …]` → live travel value in `report[2]` (calibration/trigger demo) |
| `0x40` | AMC_CALIBRATE | start calibration |
| `0x41` | AMC_GET_CALIBRATE_STATE | calibration progress/state |
| `0x42` | AMC_GET_CALIBRATED_VALUE | calibrated min/max values |
| `0x50` | AMC_GET_AXIS_TYPE | switch-type registry query (Gateron Jade, TTC KOM, …) |
| `0x51` | AMC_SET_AXIS_TYPE | set switch type (triggers recalibration flow) |

Mapping to UI (v3.json / i18n): actuation distance + rapid trigger →
`AMC_SET_TRAVAL` / `AMC_SET_ADVANCE_MODE`; calibration → `0x40/0x41/0x42` +
`AMC_GET_REALTIME_TRAVEL`; profiles 1–3 → `0x10–0x13, 0x1E, 0x1F`; rocker
curves → `0x20/0x21`; switch types → `0x50/0x51`.

`workMode` appears in every HE write — presumably the connection mode
(wired/BT/2.4G) the setting applies to. **Meaning/encoding: [device]**.

### 3.4 KC_RGB `0xA8` subcommands (L32287)

`0x01` Version · `0x02` SaveLedConf · `0x03` LedIndicationGet · `0x04`
LedIndicationSet · `0x05` LedCount · `0x06` LedNumber · `0x07` GetEffect ·
`0x08` SetEffect · `0x09` GetLedColor · `0x0A` SetLedColor.

Verified response shapes: effect/brightness reads match
`[0xA8, 0x01]` with value `LE16(report[2..3])` or `LE16(report[3..4])`
(500 ms timeout); `GetLedColor` → `report[3 .. 3*N+3]` RGB triples;
`LedNumber`-matched → `report.slice(3, 26)`. Per-key RGB and Mix RGB (both in
the K10 HE's 25-effect list) use these **[code]**; exact chunking for large
LED counts **[device]**.

### 3.5 KC_MISC_CMD_GROUP `0xA7` subcommands (L31429, partial)

| Sub | Name | Notes |
|---|---|---|
| `0x07` | Snap_Size | snap-tap capacity |
| `0x08` | Snap_Get | read snap-tap config |
| `0x09` | Snap_Set | write snap-tap config |
| `0x0A` | Snap_save | persist |
| `0x11`/`0x12` | Get / Set | (adjacent group; see bundle) |
| `0x14` (=20, used as literal) | keymap single-key reset | `[0xA7, 20, 2^layer, keyIndex, …codes]` |
| `0x15` | JumpBootloader | enter firmware-update mode |
| `0x16` | GetCount | (counter read) |
| `0x17`/`0x18` | GetToggle / SetToggle | `[0xA7, sub, 1, idx, row, col, …val]` — per-key toggle/mod-tap style config |

**Snap Tap is in the protocol** — this partially resolves the scope report's
UNKNOWN row (device-level confirmation still pending, §9).

### 3.6 Legacy debounce command (versioned) **[code]** (L30911)

Debounce config is version-branched (`null | Old | QMK | Telink`):
- `Old`: `[0xB0, scan, press, release]` via the FR/VIA write path
- `QMK` / `Telink`: new-version config objects (Telink = the wireless MCU
  family; encoding **[device]**)

Scan rate / response time / debounce modes map here. Sleep settings
(`getSleep/setSleep`) are **stubs in the bundle** (return constants) — sleep
is likely configured elsewhere or not over HID at all **[device]**.

## 4. The "8k" transport family **[code]** (module 24823)

For completeness (mice/8K boards; relevance to K10 HE pending §9):

- Writes: `sendReport(178, buffer)`; notification subscribe: `sendReport(0, [0xBC, …])`
- Packet header: `PacketType_Header = 0xAA (170)`, `Send_NoAck = 0x55 (85)`,
  `Send_Ack = 0x56 (86)` (L58025)
- Packet shape: `[0xAA, type, len, byteNor(len), cmd, data…]` — `byteNor` is
  the 8-bit ones'-complement (inverted length check byte)
- `request(cmd, timeout=1500, retries=0)`: accumulates input reports with
  `report[0]==0xAA && report[1]==0x55`; first packet must echo command bytes
  at `report[4]/[5]`; `report[8]==0xFF` ⇒ flash error; continuation packets
  until `report[0]` ∉ {0xE2 (226), 0xBC (188)}; timeout → retry with delay
- Unsolicited events: `report[0]==0xE2` → connect event (`report[2]`);
  `report[0]==0xBC` → sub-device states (kb1/kb2/mouse)
- Bootloader: `[0xAA, 0x55, 3, byteNor(3), 1, 0x67, 0x67]` (cmd `0x67`)
- Bluetooth DFU: get version cmd `0x60` (`[0xAA,0x55,3,~3,1,0x60,0x60]`),
  `0x61` (wired DFU); status `report[9]` ∈ {1,2} ok; module/fw/hw versions
  ASCII at response offsets 4–14 / 16–26 / 26–36 (after `slice(5)`)
- DFU write packets: `[0xAA, NoAck, 4, ~4, 2, 0x62, 0, 0x62]` and
  `[0xAA, Ack, 4, ~4, 3, 0x63, ver, 0x63+ver]`

**K10 HE has `support_bluetooth_update: 0`** (product API) — the BT-DFU path
is out of scope for our replica regardless.

## 5. Keymap operations (FR/VIA path) **[code]** (module 44007, L30479+)

- **Set one key:** `[0x05, layer, row, col, code>>8, code&0xFF]`
  (`DYNAMIC_KEYMAP_SET_KEYCODE`; also used for "exchange keys" — writing the
  target code to the source position)
- **Matrix state:** `[0x02, 3]` → per-row bitmasks; bits reversed per byte;
  when `protocol >= 12` payload starts at offset 3 instead of 2; 300 ms timeout
- **Keycode encoding:** standard QMK 16-bit codes (full KC_* table in bundle,
  L58027) with two advanced-encoding variants (`_QK_MOD_TAP` at 24576 vs 8192
  bases — two keycode schemes coexist; which one the K10 HE stores is **[device]**)
- **Keymap buffer:** layer-wise buffers via `0x12/0x13` (GET/SET_BUFFER) and
  per-key `0x04/0x05`; layer count via `0x11`; clear-all `0x06`
- **Encoders:** `[0x14, layer, …]` get / `[0x15, …]` set; response code at
  `report[4]<<8 | report[5]`; 1500 ms timeout
- **Macros:** count `0x0C` → `report[1]`; buffer size `0x0D` → `BE16(report[1..2])`;
  buffer get/set `0x0E/0x0F`; reset `0x10`. Macro byte format branches on
  `protocol >= 11` vs older **[device]**. (Up to 200 macros per the UI.)

## 6. Byte utilities (module 60915, XW) **[code]**

| Helper | Semantics |
|---|---|
| `vendorProductId(vid, pid)` | `vid * 65536 + pid` |
| `byteNor(x, d=8)` | d-bit ones' complement (invert bits) — used as length check byte |
| `byteToNum(bytes, "HighToLow")` | compose integer, first arg = MSB (so `byteToNum([r[2],r[1]])` = little-endian on the wire) |
| `oct2Bin(n, d=8, "head")` | number → zero-padded binary string |
| `bin2Oct(s)` | binary string → integer |
| `byteToAscii(bytes)` | string from non-zero bytes |

Endianness summary: **vid/pid/protocol-version = little-endian on the wire;
json-version and macro-buffer-size = big-endian.**

## 7. Built-in device simulator (reference gold) **[code]** (L29280+)

The bundle ships **fake HID devices** with canned command→response tables
(e.g. keyboard VID `0x3434`/PID `0x0E20`, and "M6 8K" `0x3434`/PID `0xD049`).
They include response shapes like `KC_GET_SUPPORT_FEATURE → [0xA2, 0, 0x8F, 0, …]`
and `GET_KEYBOARD_VALUE sub 4 → [0x02, 4, 0, …]`. Useful as a cross-check when
writing the Rust codec and the mock-HID test transport — and it proves the app
was tested against emulated devices, i.e. our smoke-test approach is the same
one Keychron uses internally.

## 8. Firmware update flow (summary) **[code]**

1. Version check via `vapi/v2/firmware/{id}` (web side; K10 HE: v1.0.0 on Shopify CDN, archived)
2. `KC_GET_SUPPORT_FEATURE` / capability flags gate the flow
3. Enter bootloader: `0xA7` sub `0x15` (JumpBootloader) or `BOOTLOADER_JUMP` `0x0B` (FR/VIA path); 8k family uses cmd `0x67`
4. Device re-enumerates via **WebUSB** (`navigator.usb.requestDevice` with vid/pid filters); Windows may need the QMK Toolbox driver
5. Flash the `.bin`; K10 HE: `support_update: 1`, **no** BT DFU

The replica will take user-supplied firmware files only (scope decision) —
the WebUSB write mechanics get documented in full when we reach that step.

## 9. Open items for Phase 2.3 (device verification)

1. **Which transport the K10 HE actually uses** — FR/VIA (report 0) vs "8k"
   (report 178). The product record has no explicit protocol field; observe
   the live init sequence with the board connected.
2. **Input report size** on the real device (32 vs 64 bytes) and report IDs
   the device emits.
3. `workMode` encoding in AMC commands (wired/BT/2.4G mapping).
4. `keyMode` + buffer semantics of `AMC_SET_TRAVAL` (per-key vs global mode).
5. Profile buffer (26-byte chunk) internal layout.
6. `AMC_CALIBRATE` (0x40–0x42) state machine + `AMC_GET_REALTIME_TRAVEL` units
   (v3.json says actuation range 0.2–3.3 mm, deadzone 0.2 — verify scaling).
7. `KC_GET_SUPPORT_FEATURE` flag bit meanings (canned response suggests bits).
8. **Macros**: does K10 HE firmware implement `0x0C–0x10`? (scope UNKNOWN row)
9. Keycode encoding variant (24576-base vs 8192-base advanced encodings).
10. Simultaneous-keys / mod-tap storage (`0xA7` toggles? custom menus?).

## 10. Evidence index (main.beautified.js, 2026-12-10 snapshot)

| Topic | Lines |
|---|---|
| Fake-device simulators | 29280–29700 |
| "8k" transport class (module 24823) | 30007–30310 |
| FR/VIA transport class (module 9789) | 30313–30477 |
| Keyboard service classes (module 44007) | 30479–30910 |
| Debounce versioned writer | 30911+ |
| MISC subcommand enum | 31429 |
| RGB subcommand enum | 32287 |
| KC_HE AMC command usages | 34534–34790 |
| FR enum | 57988 |
| VIA/KC command enum | 58010 |
| AMC enum | 58013 |
| PacketType enum | 58025 |
| QMK keycode tables | 58027+ |
| XW utilities (module 60915) | 69349+ |