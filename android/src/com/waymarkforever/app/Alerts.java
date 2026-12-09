package com.waymarkforever.app;

import android.app.AlarmManager;
import android.app.Notification;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.os.Build;

import org.json.JSONArray;
import org.json.JSONObject;

/**
 * Away alerts: things Waymark can predict from the last save of the game
 * (an alt's rested XP is full, a letter or auction gold has arrived, an auction
 * ends soon, a raid resets tomorrow, a map pin's time is close).
 *
 * The PC app works them out; this class keeps them on the phone and shows each
 * as a notification at its time, even with the app closed, away from home Wi-Fi
 * and with no Waymark server. Rescheduled after a phone restart (BootReceiver).
 */
final class Alerts {
    static final String CHANNEL = "waymark-alerts";
    static final int MAX = 60;
    static final int FLAG_IMMUTABLE = 0x04000000;   // PendingIntent.FLAG_IMMUTABLE (API 23)

    private Alerts() {}

    static SharedPreferences prefs(Context c) {
        return c.getSharedPreferences("waymark", Context.MODE_PRIVATE);
    }

    /** Replaces all scheduled alerts with these: [{id, at (unix seconds), title, text}]. Returns how many are pending. */
    static int schedule(Context c, String json) {
        JSONArray list;
        try {
            list = new JSONArray(json == null ? "[]" : json);
        } catch (Exception e) {
            return -1;
        }
        AlarmManager am = (AlarmManager) c.getSystemService(Context.ALARM_SERVICE);
        int old = prefs(c).getInt("alertsCount", 0);
        for (int i = 0; i < Math.max(old, MAX); i++) {
            PendingIntent pi = PendingIntent.getBroadcast(c, 1000 + i, new Intent(c, AlertReceiver.class)
                    .setAction(AlertReceiver.ACTION), PendingIntent.FLAG_NO_CREATE | FLAG_IMMUTABLE);
            if (pi != null) {
                am.cancel(pi);
                pi.cancel();
            }
        }
        long now = System.currentTimeMillis();
        int n = 0;
        JSONArray kept = new JSONArray();
        for (int i = 0; i < list.length() && n < MAX; i++) {
            JSONObject a = list.optJSONObject(i);
            if (a == null) continue;
            long at = a.optLong("at", 0) * 1000L;
            if (at <= now) continue;
            String title = clip(a.optString("title", "Waymark"), 80);
            String text = clip(a.optString("text", ""), 240);
            Intent it = new Intent(c, AlertReceiver.class).setAction(AlertReceiver.ACTION)
                    .putExtra("n", n).putExtra("title", title).putExtra("text", text);
            PendingIntent pi = PendingIntent.getBroadcast(c, 1000 + n, it,
                    PendingIntent.FLAG_UPDATE_CURRENT | FLAG_IMMUTABLE);
            am.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, at, pi);
            kept.put(a);
            n++;
        }
        prefs(c).edit().putString("alerts", kept.toString()).putInt("alertsCount", n)
                .putLong("alertsAt", now).apply();
        return n;
    }

    /** After a restart of the phone (alarms don't survive it). */
    static void reschedule(Context c) {
        schedule(c, prefs(c).getString("alerts", "[]"));
    }

    static String clip(String s, int max) {
        return s.length() <= max ? s : s.substring(0, max - 1) + "…";
    }

    static void ensureChannel(Context c) {
        if (Build.VERSION.SDK_INT < 26) return;
        try {   // NotificationChannel is API 26; this app builds against API 23, so via reflection
            Class<?> ch = Class.forName("android.app.NotificationChannel");
            Object channel = ch.getConstructor(String.class, CharSequence.class, int.class)
                    .newInstance(CHANNEL, "Away alerts", 3 /* IMPORTANCE_DEFAULT */);
            ch.getMethod("setDescription", String.class).invoke(channel,
                    "Rested XP full, letters arrived, auctions ending, raid resets, map pin times");
            NotificationManager nm = (NotificationManager) c.getSystemService(Context.NOTIFICATION_SERVICE);
            NotificationManager.class.getMethod("createNotificationChannel", ch).invoke(nm, channel);
        } catch (Exception ignored) {
        }
    }

    @SuppressWarnings("deprecation")
    static void show(Context c, int n, String title, String text) {
        ensureChannel(c);
        Notification.Builder b;
        if (Build.VERSION.SDK_INT >= 26) {
            try {
                b = Notification.Builder.class.getConstructor(Context.class, String.class).newInstance(c, CHANNEL);
            } catch (Exception e) {
                b = new Notification.Builder(c);
            }
        } else {
            b = new Notification.Builder(c);
        }
        Intent open = new Intent(c, MainActivity.class).setFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP);
        PendingIntent pi = PendingIntent.getActivity(c, 2000 + n, open, PendingIntent.FLAG_UPDATE_CURRENT | FLAG_IMMUTABLE);
        b.setSmallIcon(R.drawable.ic_stat_waymark)
                .setColor(0xFFF2A93B)
                .setContentTitle(title)
                .setContentText(text)
                .setStyle(new Notification.BigTextStyle().bigText(text))
                .setContentIntent(pi)
                .setAutoCancel(true)
                .setWhen(System.currentTimeMillis())
                .setShowWhen(true);
        NotificationManager nm = (NotificationManager) c.getSystemService(Context.NOTIFICATION_SERVICE);
        try {
            nm.notify(3000 + n, b.build());
        } catch (SecurityException ignored) {   // notifications not allowed (Android 13+): nothing to do
        }
    }
}
