package com.msc.mastersystem;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.job.JobInfo;
import android.app.job.JobParameters;
import android.app.job.JobScheduler;
import android.app.job.JobService;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.os.Build;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

/**
 * Periodic, self-hosted notification delivery for the MSC Android console.
 *
 * This deliberately does not use FCM or any other cloud push provider. The job
 * re-authenticates to the Secure Connector with the Android Keystore device key,
 * reads the role-filtered Connector notification queue, and raises local Android
 * notifications for items that have not already been surfaced on this phone.
 * Server acknowledgment remains explicit and separate from local delivery.
 */
public final class MscNotificationJobService extends JobService {
    public static final String CHANNEL_ID = "msc_alerts";
    private static final int JOB_ID = 0x4D5343;
    private static final long PERIOD_MS = 15L * 60L * 1000L;
    private static final String PREFS = "msc_master";
    private static final String KEY_URL = "server_url";
    private static final String KEY_DELIVERED = "connector_notification_delivered";
    private static final int MAX_DELIVERED_IDS = 250;

    public static void schedule(Context context) {
        JobScheduler scheduler = (JobScheduler)context.getSystemService(Context.JOB_SCHEDULER_SERVICE);
        if (scheduler == null) return;
        ComponentName service = new ComponentName(context, MscNotificationJobService.class);
        JobInfo job = new JobInfo.Builder(JOB_ID, service)
            .setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY)
            .setPersisted(true)
            .setPeriodic(PERIOD_MS)
            .build();
        scheduler.schedule(job);
    }

    public static void ensureChannel(Context context) {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O) return;
        NotificationManager manager = (NotificationManager)context.getSystemService(Context.NOTIFICATION_SERVICE);
        if (manager == null || manager.getNotificationChannel(CHANNEL_ID) != null) return;
        NotificationChannel channel = new NotificationChannel(
            CHANNEL_ID,
            "MSC alerts",
            NotificationManager.IMPORTANCE_HIGH
        );
        channel.setDescription("Trusted notifications delivered directly from your self-hosted MSC Secure Connector.");
        manager.createNotificationChannel(channel);
    }

    @Override
    public boolean onStartJob(JobParameters params) {
        new Thread(() -> {
            try { pollOnce(); }
            catch (Exception ignored) { }
            finally { jobFinished(params, false); }
        }, "msc-notification-poll").start();
        return true;
    }

    @Override
    public boolean onStopJob(JobParameters params) {
        return true;
    }

    private void pollOnce() throws Exception {
        SharedPreferences prefs = getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        String server = prefs.getString(KEY_URL, "");
        if (server == null || server.trim().isEmpty()) return;

        MscDeviceIdentity identity = new MscDeviceIdentity(this, prefs);
        if (identity.deviceId() == null || identity.deviceId().isEmpty()) return;
        MscDeviceIdentity.AuthResult auth = identity.authenticate(server);
        if (auth.nativeSessionToken == null || auth.nativeSessionToken.isEmpty()) return;

        JSONObject inbox = identity.notifications(server, auth.nativeSessionToken, 50);
        JSONArray items = inbox.optJSONArray("items");
        if (items == null || items.length() == 0) return;

        List<String> deliveredOrder = readDeliveredIds(prefs);
        Set<String> delivered = new HashSet<>(deliveredOrder);
        List<String> newlyDelivered = new ArrayList<>();

        // Connector returns newest first. Surface oldest unseen item first so the
        // Android notification shade reads in natural chronological order.
        for (int i = items.length() - 1; i >= 0; i--) {
            JSONObject item = items.optJSONObject(i);
            if (item == null || !item.isNull("acknowledged_at")) continue;
            String id = item.optString("notification_id", "");
            if (id.isEmpty() || delivered.contains(id)) continue;
            showLocalNotification(item);
            delivered.add(id);
            deliveredOrder.add(id);
            newlyDelivered.add(id);
        }
        if (!newlyDelivered.isEmpty()) writeDeliveredIds(prefs, deliveredOrder);
    }

    private List<String> readDeliveredIds(SharedPreferences prefs) {
        List<String> out = new ArrayList<>();
        String raw = prefs.getString(KEY_DELIVERED, "[]");
        try {
            JSONArray array = new JSONArray(raw == null ? "[]" : raw);
            for (int i = 0; i < array.length(); i++) {
                String value = array.optString(i, "");
                if (!value.isEmpty()) out.add(value);
            }
        } catch (Exception ignored) { }
        return out;
    }

    private void writeDeliveredIds(SharedPreferences prefs, List<String> delivered) {
        int start = Math.max(0, delivered.size() - MAX_DELIVERED_IDS);
        JSONArray array = new JSONArray();
        for (int i = start; i < delivered.size(); i++) array.put(delivered.get(i));
        prefs.edit().putString(KEY_DELIVERED, array.toString()).apply();
    }

    private void showLocalNotification(JSONObject item) {
        ensureChannel(this);
        NotificationManager manager = (NotificationManager)getSystemService(Context.NOTIFICATION_SERVICE);
        if (manager == null) return;

        String id = item.optString("notification_id", String.valueOf(System.nanoTime()));
        String title = item.optString("title", "MSC notification");
        String body = item.optString("body", "");
        String severity = item.optString("severity", "info").toUpperCase();

        Intent open = new Intent(this, MainActivity.class)
            .putExtra("open_notifications", true)
            .addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP | Intent.FLAG_ACTIVITY_SINGLE_TOP);
        PendingIntent pending = PendingIntent.getActivity(
            this,
            id.hashCode(),
            open,
            PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE
        );

        Notification.Builder builder = Build.VERSION.SDK_INT >= Build.VERSION_CODES.O
            ? new Notification.Builder(this, CHANNEL_ID)
            : new Notification.Builder(this);
        builder.setSmallIcon(R.drawable.ic_launcher)
            .setContentTitle(title)
            .setContentText(body)
            .setSubText("MSC · " + severity)
            .setAutoCancel(true)
            .setContentIntent(pending)
            .setShowWhen(true)
            .setStyle(new Notification.BigTextStyle().bigText(body));
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O) builder.setPriority(Notification.PRIORITY_HIGH);
        manager.notify(id.hashCode(), builder.build());
    }
}
