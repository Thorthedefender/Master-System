package com.msc.mastersystem;

import android.Manifest;
import android.app.Activity;
import android.app.AlertDialog;
import android.app.PendingIntent;
import android.content.ClipData;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageInstaller;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.provider.Settings;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.TextView;

import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.List;

public class MainActivity extends Activity {
    private static final String PREFS = "msc_master";
    private static final String KEY_URL = "server_url";
    private static final String DEFAULT_URL = "";
    private static final String SERVER_HINT = "http://<unraid-lan-ip>:8010/msc";
    private static final int FILE_CHOOSER_REQUEST = 1207;
    private static final int NOTIFICATION_PERMISSION_REQUEST = 1208;
    private static final int UPDATE_INSTALL_REQUEST = 1209;
    private static final String ACTION_INSTALL_STATUS = "com.msc.mastersystem.INSTALL_STATUS";

    private WebView webView;
    private ProgressBar progress;
    private TextView status;
    private TextView updateStatus;
    private TextView postureStatus;
    private LinearLayout rootLayout;
    private LinearLayout chromePane;
    private LinearLayout navigationRow;
    private LinearLayout statusRow;
    private View foldSpacer;
    private MscFoldLayoutController foldLayoutController;
    private SharedPreferences prefs;
    private boolean mainFrameFailed = false;
    private boolean openNotificationsAfterConnect = false;
    private ValueCallback<Uri[]> pendingFileCallback;
    private MscDeviceIdentity deviceIdentity;
    private String nativeSessionToken = "";
    private String pendingUpdateVersion = "";
    private String pendingUpdateSha256 = "";
    private String pendingUpdateDownloadPath = "";
    private long pendingUpdateSizeBytes = 0L;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        prefs = getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        openNotificationsAfterConnect = getIntent() != null && getIntent().getBooleanExtra("open_notifications", false);
        MscNotificationJobService.ensureChannel(this);
        MscNotificationJobService.schedule(this);
        requestNotificationPermissionIfNeeded();
        try { deviceIdentity = new MscDeviceIdentity(this, prefs); }
        catch (Exception e) { deviceIdentity = null; }
        setContentView(buildUi());
        foldLayoutController = new MscFoldLayoutController(
            this,
            rootLayout,
            chromePane,
            navigationRow,
            statusRow,
            foldSpacer,
            webView,
            postureStatus
        );
        handleInstallStatusIntent(getIntent());
        String saved = prefs.getString(KEY_URL, "");
        if (saved == null || saved.trim().isEmpty()) showServerDialog(true);
        else load(saved);
    }

    private void requestNotificationPermissionIfNeeded() {
        if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, NOTIFICATION_PERMISSION_REQUEST);
        }
    }

    private View buildUi() {
        rootLayout = new LinearLayout(this);
        rootLayout.setOrientation(LinearLayout.VERTICAL);
        rootLayout.setBackgroundColor(Color.rgb(13, 17, 23));

        chromePane = new LinearLayout(this);
        chromePane.setOrientation(LinearLayout.VERTICAL);
        chromePane.setBackgroundColor(Color.rgb(13, 17, 23));

        LinearLayout header = new LinearLayout(this);
        header.setOrientation(LinearLayout.HORIZONTAL);
        header.setGravity(Gravity.CENTER_VERTICAL);
        header.setPadding(dp(12), dp(8), dp(12), dp(4));

        TextView title = new TextView(this);
        title.setText("MSC Control Center");
        title.setTextColor(Color.WHITE);
        title.setTextSize(18);
        title.setTypeface(null, 1);
        header.addView(title, new LinearLayout.LayoutParams(
            0, ViewGroup.LayoutParams.WRAP_CONTENT, 1
        ));

        postureStatus = new TextView(this);
        postureStatus.setText("COMPACT");
        postureStatus.setTextColor(Color.rgb(148, 163, 184));
        postureStatus.setTextSize(10);
        postureStatus.setPadding(dp(8), dp(4), dp(8), dp(4));
        header.addView(postureStatus);
        chromePane.addView(header);

        navigationRow = new LinearLayout(this);
        navigationRow.setOrientation(LinearLayout.HORIZONTAL);
        navigationRow.setGravity(Gravity.CENTER_VERTICAL);
        navigationRow.setPadding(dp(8), dp(2), dp(8), dp(6));

        Button home = new Button(this);
        home.setText("Home");
        home.setOnClickListener(v -> load(prefs.getString(KEY_URL, DEFAULT_URL)));
        navigationRow.addView(home);

        Button reload = new Button(this);
        reload.setText("Reload");
        reload.setOnClickListener(v -> load(prefs.getString(KEY_URL, DEFAULT_URL)));
        navigationRow.addView(reload);

        Button alerts = new Button(this);
        alerts.setText("Alerts");
        alerts.setOnClickListener(v -> openNotificationCenter());
        navigationRow.addView(alerts);

        Button device = new Button(this);
        device.setText("Device");
        device.setOnClickListener(v -> showDeviceDialog());
        navigationRow.addView(device);

        Button server = new Button(this);
        server.setText("Server");
        server.setOnClickListener(v -> showServerDialog(false));
        navigationRow.addView(server);
        chromePane.addView(navigationRow);

        statusRow = new LinearLayout(this);
        statusRow.setOrientation(LinearLayout.HORIZONTAL);
        statusRow.setGravity(Gravity.CENTER_VERTICAL);
        statusRow.setPadding(dp(12), 0, dp(12), dp(8));

        progress = new ProgressBar(this, null, android.R.attr.progressBarStyleSmall);
        progress.setVisibility(View.GONE);
        statusRow.addView(progress);

        status = new TextView(this);
        status.setText(deviceIdentity == null ? "Device identity unavailable" : "Device trust ready");
        status.setTextColor(Color.LTGRAY);
        status.setPadding(dp(8), 0, dp(8), 0);
        statusRow.addView(status, new LinearLayout.LayoutParams(
            0, ViewGroup.LayoutParams.WRAP_CONTENT, 1
        ));

        updateStatus = new TextView(this);
        updateStatus.setText("App v" + BuildConfig.VERSION_NAME);
        updateStatus.setTextColor(Color.rgb(110, 231, 249));
        updateStatus.setTextSize(12);
        updateStatus.setPadding(dp(8), dp(4), dp(8), dp(4));
        updateStatus.setOnClickListener(v -> onUpdateStatusTapped());
        statusRow.addView(updateStatus);
        chromePane.addView(statusRow);

        webView = new WebView(this);
        webView.setBackgroundColor(Color.rgb(13, 17, 23));
        webView.getSettings().setJavaScriptEnabled(true);
        webView.getSettings().setDomStorageEnabled(true);
        webView.getSettings().setBuiltInZoomControls(false);
        webView.getSettings().setDisplayZoomControls(false);
        webView.getSettings().setSupportMultipleWindows(false);
        webView.setWebChromeClient(new WebChromeClient() {
            @Override public void onProgressChanged(WebView view, int newProgress) {
                progress.setVisibility(newProgress < 100 ? View.VISIBLE : View.GONE);
            }
            @Override public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> filePathCallback, FileChooserParams params) {
                if (pendingFileCallback != null) pendingFileCallback.onReceiveValue(null);
                pendingFileCallback = filePathCallback;
                Intent intent;
                try { intent = params.createIntent(); }
                catch (Exception e) { pendingFileCallback = null; status.setText("File picker unavailable · " + e.getMessage()); return false; }
                intent.addCategory(Intent.CATEGORY_OPENABLE);
                if (params.getMode() == FileChooserParams.MODE_OPEN_MULTIPLE) intent.putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true);
                try { startActivityForResult(intent, FILE_CHOOSER_REQUEST); return true; }
                catch (Exception e) { pendingFileCallback = null; status.setText("File picker unavailable · " + e.getMessage()); return false; }
            }
        });
        webView.setDownloadListener((url, userAgent, contentDisposition, mimeType, contentLength) -> {
            try { startActivity(Intent.createChooser(new Intent(Intent.ACTION_VIEW, Uri.parse(url)), "Open MSC download")); }
            catch (Exception e) { status.setText("Download handoff failed · " + e.getMessage()); }
        });
        webView.setWebViewClient(new WebViewClient() {
            @Override public void onPageFinished(WebView view, String url) {
                if (!mainFrameFailed) status.setText("Connected · " + url.replace("http://", "").replace("https://", ""));
                if (openNotificationsAfterConnect && !mainFrameFailed) {
                    String path = Uri.parse(url).getPath();
                    if (path != null && (path.equals("/msc") || path.startsWith("/master/"))) {
                        if (!path.equals("/master/notifications")) {
                            openNotificationsAfterConnect = false;
                            view.loadUrl(notificationCenterPageUrl(prefs.getString(KEY_URL, DEFAULT_URL)));
                        } else {
                            openNotificationsAfterConnect = false;
                        }
                    }
                }
            }
            @Override public void onReceivedError(WebView view, WebResourceRequest request, WebResourceError error) {
                if (request.isForMainFrame()) { mainFrameFailed = true; status.setText("Connection failed · " + error.getDescription()); }
            }
        });

        foldSpacer = new View(this);
        foldSpacer.setBackgroundColor(Color.rgb(6, 10, 16));
        foldSpacer.setVisibility(View.GONE);

        rootLayout.addView(chromePane, new LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT,
            ViewGroup.LayoutParams.WRAP_CONTENT
        ));
        rootLayout.addView(foldSpacer, new LinearLayout.LayoutParams(0, 0));
        rootLayout.addView(webView, new LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, 0, 1
        ));
        return rootLayout;
    }

    private void openNotificationCenter() {
        String server = prefs.getString(KEY_URL, "");
        if (server == null || server.trim().isEmpty()) { showServerDialog(true); return; }
        webView.loadUrl(notificationCenterPageUrl(server));
    }

    @Override
    protected void onStart() {
        super.onStart();
        if (foldLayoutController != null) foldLayoutController.start();
    }

    @Override
    protected void onStop() {
        if (foldLayoutController != null) foldLayoutController.stop();
        super.onStop();
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        handleInstallStatusIntent(intent);
        if (intent != null && intent.getBooleanExtra("open_notifications", false)) {
            openNotificationsAfterConnect = true;
            String server = prefs.getString(KEY_URL, "");
            if (server != null && !server.trim().isEmpty()) load(server);
        }
    }

    private void handleInstallStatusIntent(Intent intent) {
        if (intent == null || !ACTION_INSTALL_STATUS.equals(intent.getAction())) return;
        int installStatus = intent.getIntExtra(PackageInstaller.EXTRA_STATUS, PackageInstaller.STATUS_FAILURE);
        if (installStatus == PackageInstaller.STATUS_PENDING_USER_ACTION) {
            Intent confirmation = (Intent) intent.getParcelableExtra(Intent.EXTRA_INTENT);
            if (confirmation != null) {
                confirmation.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                try {
                    startActivity(confirmation);
                    status.setText("Android confirmation required to install the MSC update");
                } catch (Exception e) {
                    status.setText("Unable to open Android install confirmation · " + e.getMessage());
                }
            }
            return;
        }
        if (installStatus == PackageInstaller.STATUS_SUCCESS) {
            status.setText("MSC update installed");
            updateStatus.setText("App updated");
            return;
        }
        String detail = intent.getStringExtra(PackageInstaller.EXTRA_STATUS_MESSAGE);
        status.setText("MSC update install failed" + (detail == null || detail.isEmpty() ? "" : " · " + detail));
    }

    private void onUpdateStatusTapped() {
        if (!pendingUpdateVersion.isEmpty() && !pendingUpdateSha256.isEmpty() && !pendingUpdateDownloadPath.isEmpty()) {
            showNativeUpdateDialog();
            return;
        }
        String server = prefs.getString(KEY_URL, DEFAULT_URL);
        if (server == null || server.trim().isEmpty()) {
            showServerDialog(true);
            return;
        }
        webView.loadUrl(updateCenterPageUrl(server));
    }

    private void showNativeUpdateDialog() {
        String sizeText = pendingUpdateSizeBytes > 0 ? " (" + formatBytes(pendingUpdateSizeBytes) + ")" : "";
        new AlertDialog.Builder(this)
            .setTitle("MSC update " + pendingUpdateVersion)
            .setMessage("Download the verified APK" + sizeText + " and hand it to Android for a confirmed in-place update. Your MSC server setting, enrollment record, and Android Keystore device key remain in the app data store.")
            .setPositiveButton("Download & install", (dialog, which) -> beginNativeUpdate())
            .setNeutralButton("Update Center", (dialog, which) -> {
                String server = prefs.getString(KEY_URL, DEFAULT_URL);
                if (server != null && !server.trim().isEmpty()) webView.loadUrl(updateCenterPageUrl(server));
            })
            .setNegativeButton("Cancel", null)
            .show();
    }

    private String formatBytes(long bytes) {
        if (bytes < 1024L * 1024L) return String.format("%.1f KB", bytes / 1024.0);
        return String.format("%.1f MB", bytes / (1024.0 * 1024.0));
    }

    private void beginNativeUpdate() {
        if (Build.VERSION.SDK_INT >= 26 && !getPackageManager().canRequestPackageInstalls()) {
            status.setText("Allow MSC Control Center to install this verified update, then tap the update badge again");
            try {
                Intent settings = new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:" + getPackageName()));
                startActivity(settings);
            } catch (Exception e) {
                status.setText("Open Android settings and allow installs for MSC Control Center");
            }
            return;
        }

        final String version = pendingUpdateVersion;
        final String expectedSha = pendingUpdateSha256.toLowerCase();
        final String downloadPath = pendingUpdateDownloadPath;
        final long expectedSize = pendingUpdateSizeBytes;
        final String server = prefs.getString(KEY_URL, DEFAULT_URL);
        if (server == null || server.trim().isEmpty()) {
            showServerDialog(true);
            return;
        }

        updateStatus.setText("Update v" + version + " · downloading");
        status.setText("Downloading verified MSC update…");
        new Thread(() -> {
            HttpURLConnection connection = null;
            File apk = new File(getCacheDir(), "msc-update-" + version.replaceAll("[^0-9A-Za-z._-]", "_") + ".apk");
            try {
                String url = downloadPath.startsWith("http://") || downloadPath.startsWith("https://")
                    ? downloadPath : apiRoot(server) + downloadPath;
                connection = (HttpURLConnection)new URL(url).openConnection();
                connection.setRequestMethod("GET");
                connection.setConnectTimeout(5000);
                connection.setReadTimeout(30000);
                connection.setRequestProperty("Accept", "application/vnd.android.package-archive");
                connection.setRequestProperty("User-Agent", "MSC-Control-Center/" + BuildConfig.VERSION_NAME);
                if (!nativeSessionToken.isEmpty()) connection.setRequestProperty("Authorization", "Bearer " + nativeSessionToken);
                int code = connection.getResponseCode();
                if (code < 200 || code >= 300) throw new IllegalStateException("download HTTP " + code);

                MessageDigest digest = MessageDigest.getInstance("SHA-256");
                long received = 0L;
                try (InputStream in = connection.getInputStream(); FileOutputStream out = new FileOutputStream(apk, false)) {
                    byte[] buffer = new byte[1024 * 256];
                    int count;
                    while ((count = in.read(buffer)) != -1) {
                        if (count == 0) continue;
                        out.write(buffer, 0, count);
                        digest.update(buffer, 0, count);
                        received += count;
                    }
                    out.getFD().sync();
                }
                if (expectedSize > 0 && received != expectedSize) {
                    throw new IllegalStateException("download size mismatch");
                }
                String actualSha = hex(digest.digest());
                if (!actualSha.equals(expectedSha)) {
                    throw new SecurityException("SHA-256 mismatch");
                }
                runOnUiThread(() -> {
                    updateStatus.setText("Update v" + version + " · verified");
                    status.setText("APK verified · opening Android installer…");
                });
                installVerifiedApk(apk);
            } catch (Exception e) {
                apk.delete();
                runOnUiThread(() -> {
                    updateStatus.setText("Update v" + version + " · retry");
                    updateStatus.setTextColor(Color.rgb(246,196,83));
                    status.setText("MSC update failed · " + e.getMessage());
                });
            } finally {
                if (connection != null) connection.disconnect();
            }
        }, "msc-update-download").start();
    }

    private String hex(byte[] bytes) {
        StringBuilder value = new StringBuilder(bytes.length * 2);
        for (byte b : bytes) value.append(String.format("%02x", b & 0xff));
        return value.toString();
    }

    private void installVerifiedApk(File apk) throws Exception {
        PackageInstaller installer = getPackageManager().getPackageInstaller();
        PackageInstaller.SessionParams params = new PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL);
        params.setAppPackageName(getPackageName());
        if (Build.VERSION.SDK_INT >= 31) {
            params.setRequireUserAction(PackageInstaller.SessionParams.USER_ACTION_REQUIRED);
        }
        int sessionId = installer.createSession(params);
        PackageInstaller.Session session = installer.openSession(sessionId);
        boolean committed = false;
        try (FileInputStream in = new FileInputStream(apk);
             OutputStream out = session.openWrite("msc-control-center.apk", 0, apk.length())) {
            byte[] buffer = new byte[1024 * 256];
            int count;
            while ((count = in.read(buffer)) != -1) {
                if (count == 0) continue;
                out.write(buffer, 0, count);
            }
            session.fsync(out);
        }
        try {
            Intent callback = new Intent(this, MainActivity.class)
                .setAction(ACTION_INSTALL_STATUS)
                .putExtra("expected_version", pendingUpdateVersion);
            int flags = PendingIntent.FLAG_UPDATE_CURRENT;
            if (Build.VERSION.SDK_INT >= 31) flags |= PendingIntent.FLAG_MUTABLE;
            PendingIntent pendingIntent = PendingIntent.getActivity(this, UPDATE_INSTALL_REQUEST, callback, flags);
            session.commit(pendingIntent.getIntentSender());
            committed = true;
            runOnUiThread(() -> status.setText("Verified APK staged · waiting for Android confirmation"));
        } finally {
            if (!committed) {
                try { session.abandon(); } catch (Exception ignored) {}
            }
            session.close();
        }
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode != FILE_CHOOSER_REQUEST || pendingFileCallback == null) return;
        Uri[] results = null;
        if (resultCode == RESULT_OK && data != null) {
            ClipData clipData = data.getClipData();
            if (clipData != null) {
                List<Uri> uris = new ArrayList<>();
                for (int i = 0; i < clipData.getItemCount(); i++) {
                    Uri uri = clipData.getItemAt(i).getUri(); if (uri != null) uris.add(uri);
                }
                if (!uris.isEmpty()) results = uris.toArray(new Uri[0]);
            } else if (data.getData() != null) results = new Uri[]{data.getData()};
        }
        pendingFileCallback.onReceiveValue(results); pendingFileCallback = null;
    }

    private void showDeviceDialog() {
        LinearLayout wrap = new LinearLayout(this);
        wrap.setOrientation(LinearLayout.VERTICAL);
        wrap.setPadding(dp(20), 0, dp(20), 0);
        TextView info = new TextView(this);
        info.setTextColor(Color.DKGRAY);
        try {
            if (deviceIdentity == null) throw new IllegalStateException("Android Keystore identity unavailable");
            String id = deviceIdentity.deviceId();
            info.setText("Fingerprint\n" + deviceIdentity.fingerprintSha256() + "\n\nDevice ID\n" + (id.isEmpty() ? "Not enrolled" : id) + "\nStatus: " + deviceIdentity.enrollmentStatus());
        } catch (Exception e) { info.setText("Device identity error: " + e.getMessage()); }
        wrap.addView(info);
        EditText token = new EditText(this);
        token.setHint("One-time enrollment token");
        wrap.addView(token, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        AlertDialog dialog = new AlertDialog.Builder(this).setTitle("MSC device identity")
            .setMessage("This phone signs Connector challenges with an ECDSA P-256 key held by Android Keystore. The private key never leaves the phone.")
            .setView(wrap).setPositiveButton("Enroll", null).setNegativeButton("Close", null).create();
        dialog.setOnShowListener(d -> dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(v -> {
            if (deviceIdentity == null) { token.setError("Device identity unavailable"); return; }
            String enrollmentToken = token.getText().toString().trim();
            if (enrollmentToken.isEmpty()) { token.setError("Enrollment token required"); return; }
            String server = prefs.getString(KEY_URL, DEFAULT_URL);
            dialog.getButton(AlertDialog.BUTTON_POSITIVE).setEnabled(false);
            status.setText("Requesting device enrollment…");
            new Thread(() -> {
                try {
                    JSONObject result = deviceIdentity.enroll(normalize(server), enrollmentToken);
                    runOnUiThread(() -> { status.setText("Enrollment requested · approve this fingerprint in Connector"); dialog.dismiss(); });
                } catch (Exception e) {
                    runOnUiThread(() -> { token.setError(e.getMessage()); dialog.getButton(AlertDialog.BUTTON_POSITIVE).setEnabled(true); });
                }
            }, "msc-device-enroll").start();
        }));
        dialog.show();
    }

    private void showServerDialog(boolean required) {
        EditText input = new EditText(this); input.setSingleLine(true); input.setHint(SERVER_HINT);
        String current = prefs.getString(KEY_URL, ""); input.setText(current != null && !current.trim().isEmpty() ? current : DEFAULT_URL); input.selectAll();
        LinearLayout wrap = new LinearLayout(this); wrap.setPadding(dp(20), 0, dp(20), 0); wrap.addView(input, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        AlertDialog.Builder b = new AlertDialog.Builder(this).setTitle("MSC server")
            .setMessage("Enter the complete MSC address including /msc. It may be a LAN Connector URL or your private HTTPS hostname.")
            .setView(wrap).setPositiveButton("Connect", null);
        if (!required) b.setNegativeButton("Cancel", null);
        AlertDialog dialog = b.create();
        dialog.setOnShowListener(d -> dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(v -> {
            String value = normalize(input.getText().toString());
            if (value.isEmpty()) { input.setError("Server address required"); return; }
            prefs.edit().putString(KEY_URL, value).apply(); dialog.dismiss(); load(value);
        }));
        dialog.setCancelable(!required); dialog.show();
    }

    private String normalize(String value) {
        String s = value == null ? "" : value.trim(); if (s.isEmpty()) return "";
        if (!s.startsWith("http://") && !s.startsWith("https://")) s = "http://" + s;
        while (s.endsWith("/") && s.length() > "http://x".length()) s = s.substring(0, s.length() - 1);
        return s;
    }

    private String apiRoot(String serverUrl) {
        Uri uri = Uri.parse(normalize(serverUrl)); return uri.getScheme() + "://" + uri.getEncodedAuthority();
    }
    private String updateStatusUrl(String serverUrl) { return apiRoot(serverUrl) + "/api/update/status"; }
    private String updateCenterPageUrl(String serverUrl) { return apiRoot(serverUrl) + "/master/updates"; }
    private String notificationCenterPageUrl(String serverUrl) { return apiRoot(serverUrl) + "/master/notifications"; }

    private boolean isSecureConnector(String serverUrl) {
        HttpURLConnection c = null;
        try {
            c = (HttpURLConnection)new URL(apiRoot(serverUrl) + "/api/connector/meta").openConnection();
            c.setRequestMethod("GET");
            c.setConnectTimeout(3500);
            c.setReadTimeout(3500);
            c.setRequestProperty("Accept", "application/json");
            c.setRequestProperty("User-Agent", "MSC-Control-Center/" + BuildConfig.VERSION_NAME);
            int code = c.getResponseCode();
            if (code < 200 || code >= 300) return false;
            BufferedReader reader = new BufferedReader(new InputStreamReader(c.getInputStream(), StandardCharsets.UTF_8));
            StringBuilder text = new StringBuilder();
            String line;
            while ((line = reader.readLine()) != null) text.append(line);
            reader.close();
            JSONObject payload = new JSONObject(text.toString());
            return "MSC-SECURE-CONNECTOR-1.0".equals(payload.optString("schema"))
                && "MSC-DEVICE-AUTH-1.0".equals(payload.optString("auth_schema"))
                && "required".equals(payload.optString("device_authentication"));
        } catch (Exception e) {
            return false;
        } finally {
            if (c != null) c.disconnect();
        }
    }

    private int probeStatus(String url) {
        HttpURLConnection c = null;
        try {
            c = (HttpURLConnection)new URL(url).openConnection(); c.setRequestMethod("GET"); c.setConnectTimeout(3500); c.setReadTimeout(3500);
            c.setRequestProperty("User-Agent", "MSC-Control-Center/" + BuildConfig.VERSION_NAME); return c.getResponseCode();
        } catch (Exception e) { return -1; }
        finally { if (c != null) c.disconnect(); }
    }

    private boolean isNewerVersion(String candidate, String current) {
        String[] a = candidate == null ? new String[0] : candidate.split("\\."); String[] b = current == null ? new String[0] : current.split("\\.");
        int length = Math.max(a.length, b.length); for (int i = 0; i < length; i++) { int av = i < a.length ? numericVersionPart(a[i]) : 0; int bv = i < b.length ? numericVersionPart(b[i]) : 0; if (av != bv) return av > bv; } return false;
    }
    private int numericVersionPart(String value) { String digits = value == null ? "" : value.replaceAll("[^0-9].*$", "").replaceAll("[^0-9]", ""); if (digits.isEmpty()) return 0; try { return Integer.parseInt(digits); } catch (NumberFormatException e) { return 0; } }

    private void checkNativeUpdate(String serverUrl) {
        final String normalized = normalize(serverUrl); if (normalized.isEmpty()) return;
        updateStatus.setText("App v" + BuildConfig.VERSION_NAME + " · checking");
        new Thread(() -> {
            HttpURLConnection connection = null;
            try {
                connection = (HttpURLConnection)new URL(updateStatusUrl(normalized)).openConnection();
                connection.setRequestMethod("GET");
                connection.setConnectTimeout(3000);
                connection.setReadTimeout(5000);
                connection.setRequestProperty("Accept", "application/json");
                connection.setRequestProperty("User-Agent", "MSC-Control-Center/" + BuildConfig.VERSION_NAME);
                if (!nativeSessionToken.isEmpty()) connection.setRequestProperty("Authorization", "Bearer " + nativeSessionToken);
                int code = connection.getResponseCode();
                if (code < 200 || code >= 300) throw new IllegalStateException("HTTP " + code);

                BufferedReader reader = new BufferedReader(new InputStreamReader(connection.getInputStream(), StandardCharsets.UTF_8));
                StringBuilder text = new StringBuilder();
                String line;
                while ((line = reader.readLine()) != null) text.append(line);
                reader.close();

                JSONObject payload = new JSONObject(text.toString());
                JSONObject manifest = payload.optJSONObject("manifest");
                JSONObject android = manifest == null ? null : manifest.optJSONObject("android");
                JSONObject clients = payload.optJSONObject("clients");
                JSONObject staged = clients == null ? null : clients.optJSONObject("android");

                String manifestVersion = android == null ? BuildConfig.VERSION_NAME : android.optString("version", BuildConfig.VERSION_NAME);
                boolean manifestNewer = isNewerVersion(manifestVersion, BuildConfig.VERSION_NAME);
                boolean stagedAvailable = staged != null && staged.optBoolean("available", false);
                String stagedVersion = stagedAvailable ? staged.optString("version", "") : "";
                boolean stagedNewer = stagedAvailable && isNewerVersion(stagedVersion, BuildConfig.VERSION_NAME);
                String stagedSha = stagedAvailable ? staged.optString("sha256", "") : "";
                String stagedPath = stagedAvailable ? staged.optString("download_url", staged.optString("download_path", "")) : "";
                long stagedSize = stagedAvailable ? staged.optLong("size_bytes", 0L) : 0L;

                if (stagedNewer && stagedSha.matches("(?i)^[0-9a-f]{64}$") && !stagedPath.isEmpty()) {
                    pendingUpdateVersion = stagedVersion;
                    pendingUpdateSha256 = stagedSha;
                    pendingUpdateDownloadPath = stagedPath;
                    pendingUpdateSizeBytes = stagedSize;
                    runOnUiThread(() -> {
                        updateStatus.setText("Update v" + stagedVersion + " ready · tap");
                        updateStatus.setTextColor(Color.rgb(246,196,83));
                    });
                } else {
                    pendingUpdateVersion = "";
                    pendingUpdateSha256 = "";
                    pendingUpdateDownloadPath = "";
                    pendingUpdateSizeBytes = 0L;
                    runOnUiThread(() -> {
                        updateStatus.setText(manifestNewer ? "Update v" + manifestVersion + " not staged" : "App v" + BuildConfig.VERSION_NAME);
                        updateStatus.setTextColor(manifestNewer ? Color.rgb(246,196,83) : Color.rgb(110,231,249));
                    });
                }
            } catch (Exception e) {
                pendingUpdateVersion = "";
                pendingUpdateSha256 = "";
                pendingUpdateDownloadPath = "";
                pendingUpdateSizeBytes = 0L;
                runOnUiThread(() -> {
                    updateStatus.setText("App v" + BuildConfig.VERSION_NAME + " · update check failed");
                    updateStatus.setTextColor(Color.LTGRAY);
                });
            } finally {
                if (connection != null) connection.disconnect();
            }
        }, "msc-update-check").start();
    }

    private void load(String url) {
        String normalized = normalize(url); if (normalized.isEmpty()) { showServerDialog(true); return; }
        mainFrameFailed = false; status.setText("Connecting…");
        new Thread(() -> {
            if (!isSecureConnector(normalized)) {
                runOnUiThread(() -> status.setText("Connection refused · target is not an MSC Secure Connector"));
                return;
            }
            int code = probeStatus(normalized);
            if (code == 401) {
                if (deviceIdentity == null) { runOnUiThread(() -> status.setText("Connector requires device identity · tap Device")); return; }
                try {
                    MscDeviceIdentity.AuthResult auth = deviceIdentity.authenticate(normalized); nativeSessionToken = auth.nativeSessionToken == null ? "" : auth.nativeSessionToken;
                    runOnUiThread(() -> { status.setText("Device verified · opening MSC…"); webView.loadUrl(auth.bootstrapUrl); checkNativeUpdate(normalized); });
                } catch (Exception e) { runOnUiThread(() -> status.setText("Device authentication required · " + e.getMessage() + " · tap Device")); }
                return;
            }
            if (code >= 200 && code < 400) {
                runOnUiThread(() -> { webView.loadUrl(normalized); checkNativeUpdate(normalized); });
            } else if (code == 403) {
                runOnUiThread(() -> status.setText("Secure Connector denied this device/session"));
            } else {
                runOnUiThread(() -> status.setText("Connection failed · Secure Connector unreachable or unhealthy"));
            }
        }, "msc-connect").start();
    }

    @Override public void onBackPressed() { if (webView != null && webView.canGoBack()) webView.goBack(); else super.onBackPressed(); }
    @Override protected void onDestroy() { if (pendingFileCallback != null) { pendingFileCallback.onReceiveValue(null); pendingFileCallback = null; } if (webView != null) { webView.destroy(); webView = null; } super.onDestroy(); }
    private int dp(int value) { return Math.round(value * getResources().getDisplayMetrics().density); }
}
