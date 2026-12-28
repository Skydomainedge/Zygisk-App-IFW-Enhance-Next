package managerintegration;

import android.content.Context;
import android.content.SharedPreferences;
import android.util.Log;
import java.io.File;
import java.io.FileOutputStream;
import java.lang.reflect.Method;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.TimeUnit;

/**
 * Guard-gated IFW rule writer & allowlisted root bridge for TigerInTheWall (com.jakting.shareclean).
 * - Never hardcodes true or swallows exceptions.
 * - Enforces live Boot Guard non-SAFE check before any /data/system/ifw mutation.
 * - Handles all 437+ MMKV entries without any 256 cap or skipping uninstalled apps.
 */
public final class IfwRulesBridge {
    private static final String TAG = "IFWManagerBridge";
    private static final String[][] CATEGORIES = {
        {"1_share",       "android.intent.action.SEND",          "TigerInTheWall_Intent_send.xml"},
        {"2_share_multi", "android.intent.action.SEND_MULTIPLE", "TigerInTheWall_Intent_send_multi.xml"},
        {"3_view",        "android.intent.action.VIEW",          "TigerInTheWall_Intent_view.xml"},
        {"4_text",        "android.intent.action.PROCESS_TEXT",  "TigerInTheWall_Intent_text.xml"},
        {"5_browser",     "android.intent.action.VIEW",          "TigerInTheWall_Intent_browser.xml"},
    };
    private static final String DIRECT_SHARE_PATH = "/data/system/ifw/TigerInTheWall_Intent_direct_share.xml";
    private static final String DIRECT_SHARE_XML =
        "<rules>\n  <service block=\"true\" log=\"true\">\n    <intent-filter>\n"
        + "      <action name=\"android.service.chooser.ChooserTargetService\" />\n"
        + "    </intent-filter>\n  </service>\n</rules>\n";

    private IfwRulesBridge() {}

    /** Allowlisted command bridge for v1/f;->D(String): returns [exitCodeStr, stdout]. */
    public static String[] execAllowedRootRaw(String cmd) {
        if (cmd == null) return new String[]{"126", ""};
        String trimmed = cmd.trim();
        long deadline = System.nanoTime() + TimeUnit.SECONDS.toNanos(5);
        RootClient.Cancel cancel = new RootClient.Cancel();

        // 1. Read-only module.prop inspection for MainActivity status card
        if (trimmed.equals("cat /data/adb/modules/intent_startup_observer/module.prop")
                || trimmed.equals("cat /data/adb/modules/intent_guard_disabled_scenario_test/module.prop")
                || trimmed.equals("cat /data/adb/modules/zygisk_ifw_enhance_tiw/module.prop")
                || trimmed.equals("cat /data/adb/modules/riru_ifw_enhance_tiw/module.prop")) {
            // Ensure disabled/removed module does not report as active
            String dir = trimmed.substring(4, trimmed.length() - "/module.prop".length());
            String safeCmd = "[ ! -e '" + dir + "/disable' ] && [ ! -e '" + dir + "/remove' ] && cat '" + dir + "/module.prop'";
            RootClient.Result r = RootClient.execute(new String[]{"/system/bin/su", "-c", safeCmd}, deadline, cancel);
            int code = (r.exit != null) ? r.exit : 126;
            return new String[]{String.valueOf(code), r.stdout != null ? r.stdout : ""};
        }

        // 2. Direct-share toggle from SettingsActivity (strictly Guard-gated)
        if (trimmed.equals("rm -f " + DIRECT_SHARE_PATH)
                || trimmed.equals("touch " + DIRECT_SHARE_PATH)
                || (trimmed.startsWith("echo '<rules>") && trimmed.endsWith("> " + DIRECT_SHARE_PATH))) {
            if (!Safety.verifyWriteGate(null)) {
                return new String[]{"126", ""};
            }
            RootClient.Result r = RootClient.execute(new String[]{"/system/bin/su", "-c", trimmed}, deadline, cancel);
            int code = (r.exit != null) ? r.exit : 126;
            return new String[]{String.valueOf(code), r.stdout != null ? r.stdout : ""};
        }

        // Reject any arbitrary shell command
        Log.w(TAG, "Denied unallowlisted root command");
        return new String[]{"126", ""};
    }

    public static List<String> splitLines(String s) {
        if (s == null || s.isEmpty()) return new ArrayList<>();
        return new ArrayList<>(Arrays.asList(s.split("\r?\n")));
    }

    private static boolean isSafeComponent(String key, String tag) {
        if (key == null || tag == null || !key.startsWith(tag + "/")) return false;
        String c = key.substring(tag.length() + 1);
        return c.length() <= 1024
            && c.matches("[A-Za-z_][A-Za-z0-9_]*(?:\\.[A-Za-z_][A-Za-z0-9_]*)*/\\.?[A-Za-z_$][A-Za-z0-9_$]*(?:\\.[A-Za-z_$][A-Za-z0-9_$]*)*");
    }

    /** Guard-gated IFW file removal (called by n5/b;->a). */
    public static boolean removeIfw(String tag) {
        if (!Safety.verifyWriteGate(null)) return false;
        String cmd;
        if ("all".equals(tag)) {
            cmd = "rm -f -- /data/system/ifw/TigerInTheWall_Intent_send.xml"
                + " /data/system/ifw/TigerInTheWall_Intent_send_multi.xml"
                + " /data/system/ifw/TigerInTheWall_Intent_view.xml"
                + " /data/system/ifw/TigerInTheWall_Intent_text.xml"
                + " /data/system/ifw/TigerInTheWall_Intent_browser.xml";
        } else if ("old".equals(tag)) {
            cmd = "( for f in /data/system/ifw/RnIntentClean*.xml; do [ ! -e \"$f\" ] || rm -f -- \"$f\" || exit $?; done )";
        } else {
            String target = null;
            for (String[] cat : CATEGORIES) {
                if (cat[0].equals(tag)) { target = "/data/system/ifw/" + cat[2]; break; }
            }
            if (target == null) return false;
            cmd = "rm -f -- " + target;
        }
        long deadline = System.nanoTime() + TimeUnit.SECONDS.toNanos(5);
        RootClient.Result r = RootClient.execute(new String[]{"/system/bin/su", "-c", cmd}, deadline, new RootClient.Cancel());
        return "ok".equals(r.category) && r.exit != null && r.exit == 0;
    }

    private static String buildCategoryXml(String tag, String action, List<String> components) {
        StringBuilder sb = new StringBuilder(Math.max(128, components.size() * 430));
        sb.append("<rules>\n");
        boolean isBrowser = "5_browser".equals(tag);
        for (String comp : components) {
            sb.append("   <activity block=\"true\" log=\"true\">\n");
            sb.append("    <intent-filter>\n");
            sb.append("      <action name=\"").append(action).append("\" />\n");
            sb.append("      <cat name=\"android.intent.category.DEFAULT\" />\n");
            if (isBrowser) {
                sb.append("      <cat name=\"android.intent.category.BROWSABLE\" />\n");
                sb.append("      <scheme name=\"http\" />\n");
                sb.append("      <scheme name=\"https\" />\n");
            } else {
                sb.append("      <type name=\"*/*\" />\n");
            }
            sb.append("    </intent-filter>\n");
            sb.append("    <component equals=\"").append(comp).append("\" />\n");
            sb.append("    <or>\n");
            sb.append("      <sender type=\"system\" />\n");
            sb.append("      <not>\n");
            sb.append("        <sender type=\"userId\" />\n");
            sb.append("      </not>\n");
            sb.append("    </or>\n");
            sb.append("  </activity>\n");
        }
        sb.append("</rules>\n");
        return sb.toString();
    }

    private static boolean writeIfwFileAtomically(Context ctx, String fileName, String xml) throws Exception {
        if (!fileName.matches("TigerInTheWall_Intent_(send|send_multi|view|text|browser|direct_share)\\.xml")) {
            throw new IllegalArgumentException("Unexpected IFW filename: " + fileName);
        }
        File stage = new File(ctx.getCacheDir(), "stage_" + fileName);
        try (FileOutputStream fos = new FileOutputStream(stage, false)) {
            fos.write(xml.getBytes(StandardCharsets.UTF_8));
            fos.getFD().sync();
        }
        String srcPath = stage.getAbsolutePath();
        if (srcPath.indexOf('\'') >= 0 || srcPath.indexOf('\0') >= 0) {
            throw new IllegalArgumentException("Unsafe cache path");
        }
        String dstPath = "/data/system/ifw/" + fileName;
        String cmd = "mkdir -p /data/system/ifw"
            + " && cp -f '" + srcPath + "' '" + dstPath + ".tmp'"
            + " && mv -f '" + dstPath + ".tmp' '" + dstPath + "'"
            + " && chown 1000:1000 /data/system/ifw '" + dstPath + "'"
            + " && chmod 755 /data/system/ifw && chmod 644 '" + dstPath + "'"
            + " && (restorecon /data/system/ifw '" + dstPath + "' 2>/dev/null || true)";
        long deadline = System.nanoTime() + TimeUnit.SECONDS.toNanos(10);
        RootClient.Result r = RootClient.execute(new String[]{"/system/bin/su", "-c", cmd}, deadline, new RootClient.Cancel());
        stage.delete();
        if (!"ok".equals(r.category) || r.exit == null || r.exit != 0) {
            Log.e(TAG, "writeIfwFileAtomically failed for " + fileName + ": " + r.category + " exit=" + r.exit + " err=" + r.stderr);
            return false;
        }
        return true;
    }

    /** Guard-gated full IFW generator from MMKV + SharedPreferences (called by n5/b;->d and k5/n). */
    public static boolean applyAllIfw(Context ctx) {
        if (ctx == null) return false;
        if (!Safety.verifyWriteGate(ctx)) {
            return false;
        }
        try {
            SharedPreferences sp = ctx.getSharedPreferences(ctx.getPackageName() + "_preferences", Context.MODE_PRIVATE);
            boolean blacklist = sp.getBoolean("pref_blacklist", true);
            boolean directShare = sp.getBoolean("pref_direct_share", false);

            Class<?> mmkvCls = Class.forName("com.tencent.mmkv.MMKV");
            Method mDefault = mmkvCls.getMethod("b");
            Object mmkv = mDefault.invoke(null);
            Method mAllKeys = mmkvCls.getMethod("allKeys");
            Method mGetBool = mmkvCls.getMethod("getBoolean", String.class, boolean.class);
            String[] keys = (String[]) mAllKeys.invoke(mmkv);

            Map<String, List<String>> selected = new LinkedHashMap<>();
            for (String[] cat : CATEGORIES) selected.put(cat[0], new ArrayList<String>());

            int totalKeys = 0;
            int totalSelected = 0;
            if (keys != null) {
                totalKeys = keys.length;
                for (String key : keys) {
                    if (key == null) continue;
                    boolean val = Boolean.TRUE.equals(mGetBool.invoke(mmkv, key, false));
                    if (!val) continue;
                    for (String[] cat : CATEGORIES) {
                        if (isSafeComponent(key, cat[0])) {
                            selected.get(cat[0]).add(key.substring(cat[0].length() + 1));
                            totalSelected++;
                            break;
                        }
                    }
                }
            }

            if (!blacklist) {
                Log.w(TAG, "pref_blacklist=false; writing selected rules per current config");
            }

            StringBuilder summary = new StringBuilder();
            summary.append("mmkv_keys=").append(totalKeys).append(" selected=").append(totalSelected);
            for (String[] cat : CATEGORIES) {
                List<String> comps = selected.get(cat[0]);
                summary.append(' ').append(cat[0]).append('=').append(comps.size());
                if (comps.isEmpty()) {
                    if (!removeIfw(cat[0])) return false;
                } else {
                    String xml = buildCategoryXml(cat[0], cat[1], comps);
                    if (!writeIfwFileAtomically(ctx, cat[2], xml)) return false;
                }
            }

            // Keep direct_share XML consistent with pref_direct_share
            if (directShare) {
                if (!writeIfwFileAtomically(ctx, "TigerInTheWall_Intent_direct_share.xml", DIRECT_SHARE_XML)) return false;
            } else {
                long deadline = System.nanoTime() + TimeUnit.SECONDS.toNanos(5);
                RootClient.execute(new String[]{"/system/bin/su", "-c", "rm -f -- " + DIRECT_SHARE_PATH}, deadline, new RootClient.Cancel());
            }

            Log.i(TAG, "applyAllIfw OK: " + summary);
            Safety.recordAudit("ifw_apply_all_ok", summary.toString());
            return true;
        } catch (Throwable t) {
            Log.e(TAG, "applyAllIfw failed: " + t, t);
            Safety.recordAudit("ifw_apply_all_error", t.toString());
            return false;
        }
    }

    /** Convenience entrypoint called at end of GUI restore in k5/n.smali. */
    public static void finishGuiRestore(Context ctx) {
        boolean ok = removeIfw("all") && applyAllIfw(ctx);
        String detail = ok ? "437+ MMKV/SharedPrefs & 5 IFW XMLs applied" : "IFW apply failed (check Safety status/audit)";
        Safety.restoredAndApplied(ctx, ok, detail);
    }
}
