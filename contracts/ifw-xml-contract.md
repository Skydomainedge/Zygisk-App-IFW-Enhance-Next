# IFW XML Generation & Atomic Deployment Contract

## 1. File Set & Category Mapping

| Tag | Intent Action | Target File under `/data/system/ifw/` | Filter Details |
| :--- | :--- | :--- | :--- |
| `1_share` | `android.intent.action.SEND` | `TigerInTheWall_Intent_send.xml` | `DEFAULT` + `type="*/*"` |
| `2_share_multi` | `android.intent.action.SEND_MULTIPLE` | `TigerInTheWall_Intent_send_multi.xml` | `DEFAULT` + `type="*/*"` |
| `3_view` | `android.intent.action.VIEW` | `TigerInTheWall_Intent_view.xml` | `DEFAULT` + `type="*/*"` |
| `4_text` | `android.intent.action.PROCESS_TEXT` | `TigerInTheWall_Intent_text.xml` | `DEFAULT` + `type="*/*"` |
| `5_browser` | `android.intent.action.VIEW` | `TigerInTheWall_Intent_browser.xml` | `DEFAULT` + `BROWSABLE` + `scheme="http"` + `scheme="https"` |
| `pref_direct_share` | `android.service.chooser.ChooserTargetService` | `TigerInTheWall_Intent_direct_share.xml` | Present iff `pref_direct_share == true`; removed when `false` |

## 2. Rule Capacity & Component Validation
- MUST process **all** stored entries (no legacy 256-entry cap, no silently dropping uninstalled packages during restore).
- Every `<component equals="pkg/cls" />` MUST pass strict identifier regex validation (`<= 1024` chars, no XML/shell metacharacters).
- Empty categories MUST delete their corresponding XML file rather than writing broken XML.

## 3. Atomic Write & SELinux Hygiene
1. Stage complete UTF-8 LF XML to app private cache with `fsync()`.
2. Copy to `/data/system/ifw/<file>.tmp` and `mv -f` into place atomically so `IntentFirewall`'s `FileObserver` never parses a half-written file.
3. Enforce `chown 1000:1000`, `chmod 755 /data/system/ifw`, `chmod 644 /data/system/ifw/<file>`, and `restorecon` (`u:object_r:system_data_file:s0`).

## 4. Next-Gen Improvement Note
Sort selected component keys lexicographically before serializing XML so output XML SHA-256 is 100% deterministic across devices and storage backends (eliminating MMKV hash-table iteration order variance).
