package com.msc.mastersystem;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.ClipData;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Color;
import android.net.Uri;
import android.os.Bundle;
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
import java.io.InputStreamReader;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;

public class MainActivity extends Activity {
    private static final String PREFS = "msc_master";
    private static final String KEY_URL = "server_url";
    private static final String DEFAULT_URL = "http://192.168.1.195:8010/msc";
    private static final int FILE_CHOOSER_REQUEST = 1207;

    private WebView webView;
    private ProgressBar progress;
    private TextView status;
    private TextView updateStatus;
    private SharedPreferences prefs;
    private boolean mainFrameFailed = false;
    private ValueCallback<Uri[]> pendingFileCallback;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        prefs = getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        setContentView(buildUi());
        String saved = prefs.getString(KEY_URL, "");
        if (saved == null || saved.trim().isEmpty()) {
            showServerDialog(true);
        } else {
            load(saved);
        }
    }

    private View buildUi() {
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(Color.rgb(13, 17, 23));

        LinearLayout bar = new LinearLayout(this);
        bar.setOrientation(LinearLayout.HORIZONTAL);
        bar.setGravity(Gravity.CENTER_VERTICAL);
        bar.setPadding(dp(12), dp(8), dp(8), dp(8));

        TextView title = new TextView(this);
        title.setText("MSC Control Center");
        title.setTextColor(Color.WHITE);
        title.setTextSize(18);
        title.setTypeface(null, 1);
        bar.addView(title, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1));

        Button home = new Button(this);
        home.setText("Home");
        home.setOnClickListener(v -> load(prefs.getString(KEY_URL, DEFAULT_URL)));
        bar.addView(home);

        Button reload = new Button(this);
        reload.setText("Reload");
        reload.setOnClickListener(v -> {
            mainFrameFailed = false;
            status.setText("Connecting…");
            webView.reload();
            checkNativeUpdate(prefs.getString(KEY_URL, DEFAULT_URL));
        });
        bar.addView(reload);

        Button server = new Button(this);
        server.setText("Server");
        server.setOnClickListener(v -> showServerDialog(false));
        bar.addView(server);

        root.addView(bar, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        LinearLayout statusRow = new LinearLayout(this);
        statusRow.setOrientation(LinearLayout.HORIZONTAL);
        statusRow.setGravity(Gravity.CENTER_VERTICAL);
        statusRow.setPadding(dp(12), 0, dp(12), dp(6));

        progress = new ProgressBar(this, null, android.R.attr.progressBarStyleSmall);
        progress.setVisibility(View.GONE);
        statusRow.addView(progress);

        status = new TextView(this);
        status.setText("Not connected");
        status.setTextColor(Color.LTGRAY);
        status.setPadding(dp(8), 0, dp(8), 0);
        statusRow.addView(status, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1));

        updateStatus = new TextView(this);
        updateStatus.setText("App v" + BuildConfig.VERSION_NAME);
        updateStatus.setTextColor(Color.rgb(110, 231, 249));
        updateStatus.setTextSize(12);
        updateStatus.setPadding(dp(8), dp(4), dp(8), dp(4));
        updateStatus.setOnClickListener(v -> load(updateCenterPageUrl(prefs.getString(KEY_URL, DEFAULT_URL))));
        statusRow.addView(updateStatus);
        root.addView(statusRow);

        webView = new WebView(this);
        webView.setBackgroundColor(Color.rgb(13, 17, 23));
        webView.getSettings().setJavaScriptEnabled(true);
        webView.getSettings().setDomStorageEnabled(true);
        webView.getSettings().setBuiltInZoomControls(false);
        webView.getSettings().setDisplayZoomControls(false);
        webView.getSettings().setSupportMultipleWindows(false);
        webView.setWebChromeClient(new WebChromeClient() {
            @Override
            public void onProgressChanged(WebView view, int newProgress) {
                progress.setVisibility(newProgress < 100 ? View.VISIBLE : View.GONE);
            }

            @Override
            public boolean onShowFileChooser(
                WebView view,
                ValueCallback<Uri[]> filePathCallback,
                FileChooserParams fileChooserParams
            ) {
                if (pendingFileCallback != null) {
                    pendingFileCallback.onReceiveValue(null);
                }
                pendingFileCallback = filePathCallback;

                Intent intent;
                try {
                    intent = fileChooserParams.createIntent();
                } catch (Exception e) {
                    pendingFileCallback = null;
                    status.setText("File picker unavailable · " + e.getMessage());
                    return false;
                }

                intent.addCategory(Intent.CATEGORY_OPENABLE);
                if (fileChooserParams.getMode() == FileChooserParams.MODE_OPEN_MULTIPLE) {
                    intent.putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true);
                }

                try {
                    startActivityForResult(intent, FILE_CHOOSER_REQUEST);
                    return true;
                } catch (Exception e) {
                    pendingFileCallback = null;
                    status.setText("File picker unavailable · " + e.getMessage());
                    return false;
                }
            }
        });
        webView.setDownloadListener((url, userAgent, contentDisposition, mimeType, contentLength) -> {
            try {
                Intent intent = new Intent(Intent.ACTION_VIEW, Uri.parse(url));
                startActivity(Intent.createChooser(intent, "Download MSC update"));
                status.setText("Opening verified update download…");
            } catch (Exception e) {
                status.setText("Download handoff failed · " + e.getMessage());
            }
        });
        webView.setWebViewClient(new WebViewClient() {
            @Override
            public void onPageFinished(WebView view, String url) {
                if (!mainFrameFailed) {
                    status.setText("Connected · " + url.replace("http://", "").replace("https://", ""));
                }
            }

            @Override
            public void onReceivedError(WebView view, WebResourceRequest request, WebResourceError error) {
                if (request.isForMainFrame()) {
                    mainFrameFailed = true;
                    status.setText("Connection failed · " + error.getDescription());
                }
            }
        });
        root.addView(webView, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1));
        return root;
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
                    Uri uri = clipData.getItemAt(i).getUri();
                    if (uri != null) uris.add(uri);
                }
                if (!uris.isEmpty()) results = uris.toArray(new Uri[0]);
            } else if (data.getData() != null) {
                results = new Uri[]{data.getData()};
            }
        }

        pendingFileCallback.onReceiveValue(results);
        pendingFileCallback = null;
    }

    private void showServerDialog(boolean required) {
        EditText input = new EditText(this);
        input.setSingleLine(true);
        input.setHint(DEFAULT_URL);
        String current = prefs.getString(KEY_URL, "");
        input.setText(current != null && !current.trim().isEmpty() ? current : DEFAULT_URL);
        input.selectAll();

        int pad = dp(20);
        LinearLayout wrap = new LinearLayout(this);
        wrap.setPadding(pad, 0, pad, 0);
        wrap.addView(input, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        AlertDialog.Builder b = new AlertDialog.Builder(this)
            .setTitle("MSC server")
            .setMessage("Enter the complete MSC address exactly as it should be opened, including /msc. File uploads use Android's document picker; native update checks ask MSC's Update Center rather than GitHub directly.")
            .setView(wrap)
            .setPositiveButton("Connect", null);
        if (!required) b.setNegativeButton("Cancel", null);

        AlertDialog dialog = b.create();
        dialog.setOnShowListener(d -> dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(v -> {
            String value = normalize(input.getText().toString());
            if (value.isEmpty()) {
                input.setError("Server address required");
                return;
            }
            prefs.edit().putString(KEY_URL, value).apply();
            dialog.dismiss();
            load(value);
        }));
        dialog.setCancelable(!required);
        dialog.show();
    }

    private String normalize(String value) {
        String s = value == null ? "" : value.trim();
        if (s.isEmpty()) return "";
        if (!s.startsWith("http://") && !s.startsWith("https://")) s = "http://" + s;
        while (s.endsWith("/") && s.length() > "http://x".length()) {
            s = s.substring(0, s.length() - 1);
        }
        return s;
    }

    private String apiRoot(String serverUrl) {
        Uri uri = Uri.parse(normalize(serverUrl));
        return uri.getScheme() + "://" + uri.getEncodedAuthority();
    }

    private String updateStatusUrl(String serverUrl) {
        return apiRoot(serverUrl) + "/api/update/status";
    }

    private String updateCenterPageUrl(String serverUrl) {
        return apiRoot(serverUrl) + "/master/updates";
    }

    private boolean isNewerVersion(String candidate, String current) {
        String[] a = candidate == null ? new String[0] : candidate.split("\\.");
        String[] b = current == null ? new String[0] : current.split("\\.");
        int length = Math.max(a.length, b.length);
        for (int i = 0; i < length; i++) {
            int av = i < a.length ? numericVersionPart(a[i]) : 0;
            int bv = i < b.length ? numericVersionPart(b[i]) : 0;
            if (av != bv) return av > bv;
        }
        return false;
    }

    private int numericVersionPart(String value) {
        String digits = value == null ? "" : value.replaceAll("[^0-9].*$", "").replaceAll("[^0-9]", "");
        if (digits.isEmpty()) return 0;
        try { return Integer.parseInt(digits); } catch (NumberFormatException e) { return 0; }
    }

    private void checkNativeUpdate(String serverUrl) {
        final String normalized = normalize(serverUrl);
        if (normalized.isEmpty()) return;
        updateStatus.setText("App v" + BuildConfig.VERSION_NAME + " · checking");
        new Thread(() -> {
            HttpURLConnection connection = null;
            try {
                connection = (HttpURLConnection) new URL(updateStatusUrl(normalized)).openConnection();
                connection.setRequestMethod("GET");
                connection.setConnectTimeout(3000);
                connection.setReadTimeout(3000);
                connection.setRequestProperty("Accept", "application/json");
                connection.setRequestProperty("User-Agent", "MSC-Control-Center/" + BuildConfig.VERSION_NAME);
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
                String latest = android == null ? BuildConfig.VERSION_NAME : android.optString("version", BuildConfig.VERSION_NAME);
                boolean available = isNewerVersion(latest, BuildConfig.VERSION_NAME);
                boolean stagedReady = staged != null && staged.optBoolean("available", false) && isNewerVersion(staged.optString("version", latest), BuildConfig.VERSION_NAME);
                runOnUiThread(() -> {
                    updateStatus.setText(available ? (stagedReady ? "Update v" + latest + " ready ›" : "Update v" + latest + " ›") : "App v" + BuildConfig.VERSION_NAME);
                    updateStatus.setTextColor(available ? Color.rgb(246, 196, 83) : Color.rgb(110, 231, 249));
                    updateStatus.setOnClickListener(v -> load(updateCenterPageUrl(normalized)));
                });
            } catch (Exception ignored) {
                runOnUiThread(() -> {
                    updateStatus.setText("App v" + BuildConfig.VERSION_NAME);
                    updateStatus.setTextColor(Color.LTGRAY);
                });
            } finally {
                if (connection != null) connection.disconnect();
            }
        }, "msc-update-check").start();
    }

    private void load(String url) {
        String normalized = normalize(url);
        if (normalized.isEmpty()) {
            showServerDialog(true);
            return;
        }
        mainFrameFailed = false;
        status.setText("Connecting…");
        webView.loadUrl(normalized);
        checkNativeUpdate(normalized);
    }

    @Override
    public void onBackPressed() {
        if (webView != null && webView.canGoBack()) webView.goBack();
        else super.onBackPressed();
    }

    @Override
    protected void onDestroy() {
        if (pendingFileCallback != null) {
            pendingFileCallback.onReceiveValue(null);
            pendingFileCallback = null;
        }
        if (webView != null) {
            webView.destroy();
            webView = null;
        }
        super.onDestroy();
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }
}
