package com.msc.mastersystem;

import android.content.Context;
import android.content.SharedPreferences;
import android.os.Build;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import android.util.Base64;

import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.security.KeyPairGenerator;
import java.security.KeyStore;
import java.security.MessageDigest;
import java.security.PrivateKey;
import java.security.Signature;
import java.security.cert.Certificate;
import java.security.spec.ECGenParameterSpec;

public final class MscDeviceIdentity {
    private static final String KEY_ALIAS = "msc_connector_device_v1";
    private static final String PREF_DEVICE_ID = "connector_device_id";
    private static final String PREF_ENROLLMENT_STATUS = "connector_enrollment_status";
    private final SharedPreferences prefs;

    public static final class AuthResult {
        public final String bootstrapUrl;
        public final String nativeSessionToken;
        public final JSONObject device;
        AuthResult(String bootstrapUrl, String nativeSessionToken, JSONObject device) {
            this.bootstrapUrl = bootstrapUrl;
            this.nativeSessionToken = nativeSessionToken;
            this.device = device;
        }
    }

    public MscDeviceIdentity(Context context, SharedPreferences prefs) throws Exception {
        this.prefs = prefs;
        ensureKey();
    }

    private void ensureKey() throws Exception {
        KeyStore ks = KeyStore.getInstance("AndroidKeyStore");
        ks.load(null);
        if (ks.containsAlias(KEY_ALIAS)) return;
        KeyPairGenerator generator = KeyPairGenerator.getInstance(KeyProperties.KEY_ALGORITHM_EC, "AndroidKeyStore");
        generator.initialize(new KeyGenParameterSpec.Builder(
            KEY_ALIAS,
            KeyProperties.PURPOSE_SIGN | KeyProperties.PURPOSE_VERIFY
        ).setAlgorithmParameterSpec(new ECGenParameterSpec("secp256r1"))
         .setDigests(KeyProperties.DIGEST_SHA256)
         .setUserAuthenticationRequired(false)
         .build());
        generator.generateKeyPair();
    }

    private KeyStore.PrivateKeyEntry entry() throws Exception {
        KeyStore ks = KeyStore.getInstance("AndroidKeyStore");
        ks.load(null);
        KeyStore.Entry e = ks.getEntry(KEY_ALIAS, null);
        if (!(e instanceof KeyStore.PrivateKeyEntry)) throw new IllegalStateException("MSC device key unavailable");
        return (KeyStore.PrivateKeyEntry)e;
    }

    public String publicKeySpkiBase64() throws Exception {
        Certificate cert = entry().getCertificate();
        return Base64.encodeToString(cert.getPublicKey().getEncoded(), Base64.URL_SAFE | Base64.NO_WRAP | Base64.NO_PADDING);
    }

    public String fingerprintSha256() throws Exception {
        byte[] der = entry().getCertificate().getPublicKey().getEncoded();
        byte[] digest = MessageDigest.getInstance("SHA-256").digest(der);
        StringBuilder out = new StringBuilder();
        for (int i = 0; i < digest.length; i++) {
            if (i > 0) out.append(':');
            out.append(String.format("%02X", digest[i] & 0xff));
        }
        return out.toString();
    }

    public String deviceId() { return prefs.getString(PREF_DEVICE_ID, ""); }
    public String enrollmentStatus() { return prefs.getString(PREF_ENROLLMENT_STATUS, "not_enrolled"); }

    private String apiRoot(String serverUrl) throws Exception {
        URL u = new URL(serverUrl);
        int port = u.getPort();
        String authority = u.getHost() + (port > 0 ? ":" + port : "");
        return u.getProtocol() + "://" + authority;
    }

    private JSONObject request(String url, String method, JSONObject body, String bearer) throws Exception {
        HttpURLConnection c = (HttpURLConnection)new URL(url).openConnection();
        c.setRequestMethod(method);
        c.setConnectTimeout(5000);
        c.setReadTimeout(7000);
        c.setRequestProperty("Accept", "application/json");
        c.setRequestProperty("User-Agent", "MSC-Android/" + BuildConfig.VERSION_NAME);
        if (bearer != null && !bearer.isEmpty()) c.setRequestProperty("Authorization", "Bearer " + bearer);
        if (body != null) {
            c.setDoOutput(true);
            c.setRequestProperty("Content-Type", "application/json");
            byte[] raw = body.toString().getBytes(StandardCharsets.UTF_8);
            try (OutputStream out = c.getOutputStream()) { out.write(raw); }
        }
        int code = c.getResponseCode();
        InputStream input = code >= 200 && code < 400 ? c.getInputStream() : c.getErrorStream();
        StringBuilder text = new StringBuilder();
        if (input != null) try (BufferedReader reader = new BufferedReader(new InputStreamReader(input, StandardCharsets.UTF_8))) {
            String line; while ((line = reader.readLine()) != null) text.append(line);
        }
        c.disconnect();
        JSONObject payload = text.length() == 0 ? new JSONObject() : new JSONObject(text.toString());
        if (code < 200 || code >= 300) {
            String detail = payload.optString("detail", payload.optString("error", "HTTP " + code));
            throw new IllegalStateException(detail);
        }
        return payload;
    }

    public JSONObject enroll(String serverUrl, String enrollmentToken) throws Exception {
        JSONObject body = new JSONObject();
        body.put("enrollment_token", enrollmentToken);
        body.put("device_name", Build.MANUFACTURER + " " + Build.MODEL);
        body.put("device_class", "mobile");
        body.put("algorithm", "ecdsa-p256-sha256");
        body.put("public_key_spki_b64", publicKeySpkiBase64());
        JSONObject result = request(apiRoot(serverUrl) + "/api/connector/enroll/request", "POST", body, null);
        JSONObject device = result.getJSONObject("device");
        prefs.edit().putString(PREF_DEVICE_ID, device.getString("device_id"))
            .putString(PREF_ENROLLMENT_STATUS, device.optString("status", "pending")).apply();
        return result;
    }

    public AuthResult authenticate(String serverUrl) throws Exception {
        String id = deviceId();
        if (id == null || id.isEmpty()) throw new IllegalStateException("device_not_enrolled");
        JSONObject challengeBody = new JSONObject(); challengeBody.put("device_id", id);
        JSONObject challenge = request(apiRoot(serverUrl) + "/api/connector/auth/challenge", "POST", challengeBody, null);
        String message = challenge.getString("message");
        PrivateKey key = entry().getPrivateKey();
        Signature signer = Signature.getInstance("SHA256withECDSA");
        signer.initSign(key);
        signer.update(message.getBytes(StandardCharsets.UTF_8));
        String signature = Base64.encodeToString(signer.sign(), Base64.URL_SAFE | Base64.NO_WRAP | Base64.NO_PADDING);
        JSONObject verifyBody = new JSONObject();
        verifyBody.put("challenge_id", challenge.getString("challenge_id"));
        verifyBody.put("signature_b64", signature);
        JSONObject verified = request(apiRoot(serverUrl) + "/api/connector/auth/verify", "POST", verifyBody, null);
        prefs.edit().putString(PREF_ENROLLMENT_STATUS, "active").apply();
        String code = verified.getString("web_bootstrap_code");
        String bootstrap = apiRoot(serverUrl) + "/api/connector/session/bootstrap?code=" +
            java.net.URLEncoder.encode(code, "UTF-8") + "&next=%2Fmsc";
        return new AuthResult(bootstrap, verified.optString("native_session_token", ""), verified.optJSONObject("device"));
    }

    public JSONObject notifications(String serverUrl, String bearer, int limit) throws Exception {
        int safeLimit = Math.max(1, Math.min(100, limit));
        return request(
            apiRoot(serverUrl) + "/api/connector/notifications?limit=" + safeLimit,
            "GET",
            null,
            bearer
        );
    }
}
