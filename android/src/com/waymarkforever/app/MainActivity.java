package com.waymarkforever.app;

import android.Manifest;
import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Bundle;
import android.os.IBinder;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.webkit.CookieManager;
import android.webkit.JavascriptInterface;
import android.webkit.PermissionRequest;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.graphics.Bitmap;
import android.os.Build;
import android.widget.FrameLayout;

import java.io.IOException;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;

import org.json.JSONArray;
import org.json.JSONObject;

/**
 * Waymark towards Forever for Android.
 *
 * A small, full-screen shell with two ways in:
 *  - online (default once a server is set): the Waymark online server's phone app at <server>/app/,
 *    which works anywhere, on Wi-Fi or mobile data. Battle.net sign-in opens in the browser
 *    (Custom Tab) and comes back through waymark://auth.
 *  - home Wi-Fi: Waymark.exe on the player's PC (phone mode), as in 0.1/0.2. Its own screens
 * (connect, scan QR code, "can't reach your PC") are in assets/ and are served from
 * https://appassets.androidplatform.net/ so the camera works for QR scanning.
 */
public class MainActivity extends Activity {
    static final String VERSION = "0.4.0";
    static final int NOTIF_REQUEST = 43;
    static final int OFFLINE_MAX = 400_000;   // characters of the saved offline bundle
    /** Origin of the page now showing; the plan and alert bridge methods answer only the app's own pages. */
    volatile String pageOrigin = "";
    static final long SPLASH_MS = 3000;   // loading screen (Skyborne + app name) on a cold start
    static final String ASSET_HOST = "appassets.androidplatform.net";
    static final String ASSETS = "https://" + ASSET_HOST + "/";
    static final int NIGHT = 0xFF0B1020;
    static final int AMBER = 0xFFF2A93B;
    static final int CAMERA_REQUEST = 7;

    WebView web;
    View progress;
    SharedPreferences prefs;
    PermissionRequest pendingCamera;
    final Handler ui = new Handler(Looper.getMainLooper());
    long splashUntil = 0;

    /** Runs r now, or when the loading screen has had its time. */
    void afterSplash(Runnable r) {
        long wait = splashUntil - SystemClock.uptimeMillis();
        ui.postDelayed(r, Math.max(0, wait));   // always on the UI thread
    }

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        prefs = getSharedPreferences("waymark", MODE_PRIVATE);
        getWindow().setStatusBarColor(NIGHT);
        getWindow().setNavigationBarColor(NIGHT);

        FrameLayout root = new FrameLayout(this);
        root.setBackgroundColor(NIGHT);
        web = new WebView(this);
        web.setBackgroundColor(NIGHT);
        root.addView(web, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        progress = new View(this);
        progress.setBackgroundColor(AMBER);
        progress.setPivotX(0);
        progress.setScaleX(0);
        progress.setVisibility(View.GONE);
        int h = Math.round(3 * getResources().getDisplayMetrics().density);
        root.addView(progress, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, h, Gravity.TOP));
        setContentView(root);

        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setMediaPlaybackRequiresUserGesture(false);
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(false);
        s.setUserAgentString(s.getUserAgentString() + " WaymarkApp/" + VERSION);
        CookieManager.getInstance().setAcceptCookie(true);
        web.addJavascriptInterface(new Bridge(), "WaymarkApp");
        web.setWebViewClient(new Client());
        web.setWebChromeClient(new Chrome());

        if (state != null && web.restoreState(state) != null) return;
        if (handleDeepLink(getIntent())) return;
        // Loading screen first; the PC check runs meanwhile, so it costs no extra time.
        web.loadUrl(ASSETS + "splash.html");
        splashUntil = SystemClock.uptimeMillis() + SPLASH_MS;
        openHome();
    }

    @Override
    protected void onSaveInstanceState(Bundle out) {
        super.onSaveInstanceState(out);
        web.saveState(out);
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        handleDeepLink(intent);
    }

    /**
     * waymark://connect?u=http://192.168.1.20:8765/?k=KEY   (PC on home Wi-Fi)
     * waymark://auth?ticket=...                              (back from Battle.net sign-in)
     * waymark://pair?id=...                                  (the PC's QR code, scanned with the phone camera)
     */
    boolean handleDeepLink(Intent intent) {
        Uri data = intent == null ? null : intent.getData();
        if (data == null || !"waymark".equals(data.getScheme())) return false;
        if ("auth".equals(data.getHost())) {
            String q = data.getEncodedQuery();
            openOnline(q == null ? "" : "?" + q);
            return true;
        }
        if ("pair".equals(data.getHost())) {
            String id = data.getQueryParameter("id");
            openOnline(id == null || !id.matches("[A-Za-z0-9_-]{1,64}") ? "" : "#/pair/" + id);
            return true;
        }
        String u = data.getQueryParameter("u");
        String err = u == null ? "No address in the link." : connect(u);
        if (err != null) web.loadUrl(ASSETS + "start.html?error=" + Uri.encode(err));
        return true;
    }

    /** The online server, e.g. https://api.example.com (built in, or typed on the start screen). Empty if none. */
    String server() {
        String s = prefs.getString("server", null);
        if (s == null || s.isEmpty()) s = getString(R.string.server_url);
        return s == null ? "" : s.trim().replaceAll("/+$", "");
    }

    String mode() {
        String m = prefs.getString("mode", null);
        if (m != null) return m;
        return prefs.getString("pc", null) != null ? "pc" : (server().isEmpty() ? "pc" : "online");
    }

    String serverOrigin() {
        String s = server();
        return s.isEmpty() ? null : origin(Uri.parse(s));
    }

    /** Opens Waymark online, the saved PC, or the start screen. */
    void openHome() {
        if ("online".equals(mode()) && !server().isEmpty()) {
            openOnline("");
            return;
        }
        String saved = prefs.getString("pc", null);
        if (saved == null) afterSplash(new Runnable() { public void run() { web.loadUrl(ASSETS + "start.html"); } });
        else openPc(saved);
    }

    /** Opens <server>/app/ plus suffix ("?ticket=..." or "#/pair/ID") once the server answers. */
    void openOnline(final String suffix) {
        final String base = server();
        if (base.isEmpty()) {
            afterSplash(new Runnable() { public void run() { web.loadUrl(ASSETS + "start.html#online"); } });
            return;
        }
        prefs.edit().putString("mode", "online").apply();
        showProgress(10);
        new Thread(new Runnable() {
            public void run() {
                final boolean ok = reachable(base + "/healthz");
                afterSplash(new Runnable() {
                    public void run() {
                        if (ok) web.loadUrl(base + "/app/" + suffix);
                        else {
                            hideProgress();
                            web.loadUrl(ASSETS + "offline.html?mode=online&u=" + Uri.encode(base));
                        }
                    }
                });
            }
        }).start();
    }

    /** Battle.net sign-in in a Custom Tab (the browser keeps Blizzard's login; we never see the password). */
    void openSignIn(Uri u) {
        Intent i = new Intent(Intent.ACTION_VIEW, u);
        Bundle extras = new Bundle();
        extras.putBinder("android.support.customtabs.extra.SESSION", (IBinder) null);
        i.putExtras(extras);
        i.putExtra("android.support.customtabs.extra.TOOLBAR_COLOR", NIGHT);
        try {
            startActivity(i);
        } catch (ActivityNotFoundException e) {
            openOutside(u);
        }
    }

    /** Checks the PC answers within a few seconds, so a sleeping PC shows a clear message fast. */
    void openPc(final String address) {
        showProgress(10);
        new Thread(new Runnable() {
            public void run() {
                boolean ok = reachable(address);
                afterSplash(new Runnable() {
                    public void run() {
                        if (ok) web.loadUrl(address);
                        else showOffline(address);
                    }
                });
            }
        }).start();
    }

    static boolean reachable(String address) {
        HttpURLConnection c = null;
        try {
            c = (HttpURLConnection) new URL(address).openConnection();
            c.setConnectTimeout(4000);
            c.setReadTimeout(6000);
            c.setInstanceFollowRedirects(false);
            c.setRequestMethod("HEAD");   // any answer at all means Waymark is there
            int code = c.getResponseCode();
            return code > 0;
        } catch (IOException e) {
            return false;
        } finally {
            if (c != null) c.disconnect();
        }
    }

    void showOffline(String address) {
        hideProgress();
        web.loadUrl(ASSETS + "offline.html?u=" + Uri.encode(address));
    }

    /** Returns null when the address was accepted, otherwise a message for the player. */
    String connect(String raw) {
        String address = normalise(raw);
        if (address == null) return "That doesn't look like a Waymark address. It starts with http:// and is shown under the QR code on your PC.";
        prefs.edit().putString("pc", address).putString("mode", "pc").apply();
        final String a = address;
        ui.post(new Runnable() { public void run() { openPc(a); } });
        return null;
    }

    static String normalise(String raw) {
        if (raw == null) return null;
        String s = raw.trim();
        if (s.isEmpty()) return null;
        if (!s.startsWith("http://") && !s.startsWith("https://")) s = "http://" + s;
        Uri u = Uri.parse(s);
        String host = u.getHost();
        if (host == null || host.isEmpty() || host.equals(ASSET_HOST)) return null;
        return s;
    }

    String savedOrigin() {
        String saved = prefs.getString("pc", null);
        if (saved == null) return null;
        Uri u = Uri.parse(saved);
        return u.getScheme() + "://" + u.getHost() + (u.getPort() > 0 ? ":" + u.getPort() : "");
    }

    /** Plain http is only allowed to a test server on the home network. */
    static boolean isLocal(Uri u) {
        String h = u.getHost() == null ? "" : u.getHost();
        return h.equals("localhost") || h.startsWith("127.") || h.startsWith("10.") || h.startsWith("192.168.")
                || h.matches("172\\.(1[6-9]|2[0-9]|3[01])\\..*");
    }

    static String origin(Uri u) {
        return u.getScheme() + "://" + u.getHost() + (u.getPort() > 0 ? ":" + u.getPort() : "");
    }

    void showProgress(int p) {
        progress.setVisibility(View.VISIBLE);
        progress.setScaleX(Math.max(0.05f, p / 100f));
    }

    void hideProgress() {
        progress.setVisibility(View.GONE);
    }

    void openOutside(Uri uri) {
        try {
            startActivity(new Intent(Intent.ACTION_VIEW, uri));
        } catch (ActivityNotFoundException ignored) {
        }
    }

    @Override
    public void onBackPressed() {
        if (web.canGoBack()) web.goBack();
        else super.onBackPressed();
    }

    @Override
    public void onRequestPermissionsResult(int code, String[] perms, int[] results) {
        if (code != CAMERA_REQUEST || pendingCamera == null) return;
        if (results.length > 0 && results[0] == PackageManager.PERMISSION_GRANTED)
            pendingCamera.grant(new String[]{PermissionRequest.RESOURCE_VIDEO_CAPTURE});
        else pendingCamera.deny();
        pendingCamera = null;
    }

    // ------------------------------------------------------------------
    class Client extends WebViewClient {
        @Override
        public boolean shouldOverrideUrlLoading(WebView view, String url) {
            Uri u = Uri.parse(url);
            String scheme = u.getScheme();
            if ("waymark".equals(scheme)) {
                handleDeepLink(new Intent(Intent.ACTION_VIEW, u));
                return true;
            }
            if (!"http".equals(scheme) && !"https".equals(scheme)) {
                openOutside(u);   // mailto:, intent:, discord links and so on
                return true;
            }
            if (ASSET_HOST.equals(u.getHost())) return false;
            String pc = savedOrigin();
            if (pc != null && pc.equals(origin(u))) return false;
            String srv = serverOrigin();
            if (srv != null && srv.equals(origin(u))) {
                if (u.getPath() != null && u.getPath().startsWith("/v1/auth/")) {
                    openSignIn(u);   // never sign in to Battle.net inside the app's WebView
                    return true;
                }
                return false;
            }
            openOutside(u);       // Battle.net, Discord, wowhead... open in the browser
            return true;
        }

        @Override
        public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest req) {
            Uri u = req.getUrl();
            if (!ASSET_HOST.equals(u.getHost()) || !"https".equals(u.getScheme())) return null;
            String path = u.getPath() == null ? "" : u.getPath();
            if (path.startsWith("/")) path = path.substring(1);
            if (path.isEmpty()) path = "start.html";
            if (path.contains("..")) return null;
            try {
                InputStream in = getAssets().open(path);
                return new WebResourceResponse(mime(path), "utf-8", in);
            } catch (IOException e) {
                return new WebResourceResponse("text/plain", "utf-8", 404, "Not found",
                        null, null);
            }
        }

        @Override
        public void onReceivedError(WebView view, WebResourceRequest req, WebResourceError err) {
            if (!req.isForMainFrame()) return;
            Uri u = req.getUrl();
            if (ASSET_HOST.equals(u.getHost())) return;
            String srv = serverOrigin();
            if (srv != null && srv.equals(origin(u))) {
                hideProgress();
                web.loadUrl(ASSETS + "offline.html?mode=online&u=" + Uri.encode(server()));
                return;
            }
            showOffline(prefs.getString("pc", u.toString()));
        }

        @Override
        public void onPageStarted(WebView view, String url, Bitmap icon) {
            pageOrigin = url == null ? "" : origin(Uri.parse(url));
        }

        @Override
        public void onPageFinished(WebView view, String url) {
            if (url != null) pageOrigin = origin(Uri.parse(url));
            hideProgress();
            // Back should never return to the loading screen.
            if (url != null && !url.endsWith("splash.html") && splashUntil != 0) {
                splashUntil = 0;
                view.clearHistory();
            }
        }
    }

    static String mime(String path) {
        if (path.endsWith(".html")) return "text/html";
        if (path.endsWith(".js")) return "application/javascript";
        if (path.endsWith(".css")) return "text/css";
        if (path.endsWith(".png")) return "image/png";
        if (path.endsWith(".svg")) return "image/svg+xml";
        return "text/plain";
    }

    class Chrome extends WebChromeClient {
        @Override
        public void onProgressChanged(WebView view, int p) {
            if (p >= 100) hideProgress();
            else showProgress(p);
        }

        @Override
        public void onPermissionRequest(final PermissionRequest request) {
            ui.post(new Runnable() {
                public void run() {
                    Uri o = request.getOrigin();
                    String srv = serverOrigin();
                    boolean ours = ASSET_HOST.equals(o.getHost()) || (srv != null && srv.equals(origin(o)));
                    boolean video = false;
                    for (String r : request.getResources())
                        if (PermissionRequest.RESOURCE_VIDEO_CAPTURE.equals(r)) video = true;
                    if (!ours || !video) {
                        request.deny();
                        return;
                    }
                    if (checkSelfPermission(Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED) {
                        request.grant(new String[]{PermissionRequest.RESOURCE_VIDEO_CAPTURE});
                    } else {
                        pendingCamera = request;
                        requestPermissions(new String[]{Manifest.permission.CAMERA}, CAMERA_REQUEST);
                    }
                }
            });
        }
    }

    /** window.WaymarkApp in the app's own screens. */
    class Bridge {
        @JavascriptInterface
        public String connect(String address) {
            String err = MainActivity.this.connect(address);
            return err == null ? "" : err;
        }

        @JavascriptInterface
        public String saved() {
            String s = prefs.getString("pc", null);
            return s == null ? "" : s;
        }

        @JavascriptInterface
        public void forget() {
            prefs.edit().remove("pc").apply();
            ui.post(new Runnable() {
                public void run() {
                    CookieManager.getInstance().removeAllCookies(null);
                    web.clearHistory();
                }
            });
        }

        @JavascriptInterface
        public void retry() {
            ui.post(new Runnable() { public void run() { openHome(); } });
        }

        @JavascriptInterface
        public void openOutside(final String url) {
            final Uri u = Uri.parse(url);
            if (!"https".equals(u.getScheme())) return;
            ui.post(new Runnable() { public void run() { MainActivity.this.openOutside(u); } });
        }

        @JavascriptInterface
        public String version() {
            return VERSION;
        }

        /** Starts Battle.net sign-in; only for this app's own server. */
        @JavascriptInterface
        public void openSignIn(String url) {
            final Uri u = Uri.parse(url);
            String srv = serverOrigin();
            if (srv == null || !srv.equals(origin(u)) || !"https".equals(u.getScheme()) && !isLocal(u)) return;
            ui.post(new Runnable() { public void run() { MainActivity.this.openSignIn(u); } });
        }

        @JavascriptInterface
        public void setSignedIn(boolean on) {
            prefs.edit().putBoolean("onlineSignedIn", on).apply();
        }

        @JavascriptInterface
        public boolean hasPc() {
            return prefs.getString("pc", null) != null;
        }

        @JavascriptInterface
        public String server() {
            return MainActivity.this.server();
        }

        @JavascriptInterface
        public String mode() {
            return MainActivity.this.mode();
        }

        /** Home Wi-Fi: open the saved PC, or the connect screen. */
        @JavascriptInterface
        public void usePc() {
            prefs.edit().putString("mode", "pc").apply();
            ui.post(new Runnable() { public void run() {
                if (prefs.getString("pc", null) != null) openPc(prefs.getString("pc", null));
                else web.loadUrl(ASSETS + "start.html#connect");
            } });
        }

        /** Anywhere: Waymark online. An address typed on the start screen overrides the built-in one. */
        @JavascriptInterface
        public String useOnline(String typed) {
            if (typed != null && !typed.trim().isEmpty()) {
                String s = typed.trim();
                if (!s.startsWith("http://") && !s.startsWith("https://")) s = "https://" + s;
                Uri u = Uri.parse(s);
                if (u.getHost() == null || u.getHost().isEmpty() || (!"https".equals(u.getScheme()) && !isLocal(u)))
                    return "Use the https:// address of the Waymark server.";
                prefs.edit().putString("server", origin(u)).apply();
            }
            if (MainActivity.this.server().isEmpty()) return "Type the Waymark server address first.";
            prefs.edit().putString("mode", "online").apply();
            ui.post(new Runnable() { public void run() { openOnline(""); } });
            return "";
        }
            // ---- 0.4.0: away alerts, plan and poetry book when away from home -------------

        /** True for this app's own screens, the linked PC and the Waymark server. */
        boolean trusted() {
            String o = pageOrigin;
            if (o == null || o.isEmpty()) return false;
            if (o.equals(origin(Uri.parse(ASSETS)))) return true;
            String pc = savedOrigin();
            if (pc != null && pc.equals(o)) return true;
            String srv = serverOrigin();
            return srv != null && srv.equals(o);
        }

        /** The PC sends the alerts it predicts from the last save of the game; they fire even with the app closed. */
        @JavascriptInterface
        public int scheduleAlerts(String json) {
            if (!trusted()) return -1;
            int n = Alerts.schedule(MainActivity.this, json);
            if (n > 0) ui.post(new Runnable() { public void run() { MainActivity.this.askNotifications(); } });
            return n;
        }

        @JavascriptInterface
        public String alerts() {
            return trusted() ? prefs.getString("alerts", "[]") : "[]";
        }

        @JavascriptInterface
        public boolean notificationsAllowed() {
            return MainActivity.this.notificationsAllowed();
        }

        @JavascriptInterface
        public void askNotifications() {
            if (!trusted()) return;
            prefs.edit().remove("askedNotif").apply();
            ui.post(new Runnable() { public void run() { MainActivity.this.askNotifications(); } });
        }

        /** Plan, poetry book and alerts, kept for when the PC can't be reached. */
        @JavascriptInterface
        public boolean saveOffline(String json) {
            if (!trusted() || json == null || json.length() > OFFLINE_MAX) return false;
            try {
                new JSONObject(json);
            } catch (Exception e) {
                return false;
            }
            prefs.edit().putString("offline", json).putLong("offlineAt", System.currentTimeMillis()).apply();
            return true;
        }

        @JavascriptInterface
        public String offline() {
            return trusted() ? prefs.getString("offline", "") : "";
        }

        /** Plan changes made away from home, sent to the PC the next time the phone reaches it. */
        @JavascriptInterface
        public String pendingPlan() {
            return trusted() ? prefs.getString("planOps", "[]") : "[]";
        }

        @JavascriptInterface
        public synchronized boolean addPlanOp(String json) {
            if (!trusted()) return false;
            try {
                JSONObject op = new JSONObject(json);
                String kind = op.optString("op");
                if (!"add".equals(kind) && !"remove".equals(kind)) return false;
                JSONArray ops = new JSONArray(prefs.getString("planOps", "[]"));
                if (ops.length() >= 200 || json.length() > 2000) return false;
                ops.put(op);
                prefs.edit().putString("planOps", ops.toString()).apply();
                return true;
            } catch (Exception e) {
                return false;
            }
        }

        /** Drops the first n changes once the PC has taken them. */
        @JavascriptInterface
        public synchronized void clearPendingPlan(int n) {
            if (!trusted() || n <= 0) return;
            try {
                JSONArray ops = new JSONArray(prefs.getString("planOps", "[]"));
                JSONArray rest = new JSONArray();
                for (int i = n; i < ops.length(); i++) rest.put(ops.get(i));
                prefs.edit().putString("planOps", rest.toString()).apply();
            } catch (Exception ignored) {
            }
        }
    }

    boolean notificationsAllowed() {
        if (Build.VERSION.SDK_INT < 33) {
            try {   // API 24; this app builds against API 23
                Object nm = getSystemService(NOTIFICATION_SERVICE);
                return (Boolean) nm.getClass().getMethod("areNotificationsEnabled").invoke(nm);
            } catch (Exception e) {
                return true;
            }
        }
        return checkSelfPermission("android.permission.POST_NOTIFICATIONS") == PackageManager.PERMISSION_GRANTED;
    }

    /** Android 13+ asks once; after that the plan screen offers a button. */
    void askNotifications() {
        if (Build.VERSION.SDK_INT < 33 || notificationsAllowed() || prefs.getBoolean("askedNotif", false)) return;
        prefs.edit().putBoolean("askedNotif", true).apply();
        requestPermissions(new String[]{"android.permission.POST_NOTIFICATIONS"}, NOTIF_REQUEST);
    }
}
