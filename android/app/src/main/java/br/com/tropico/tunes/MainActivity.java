package br.com.tropico.tunes;

import android.app.Activity;
import android.content.Context;
import android.content.Intent;
import android.graphics.Insets;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.util.Base64;
import android.util.Log;
import android.view.Gravity;
import android.view.WindowInsets;
import android.webkit.CookieManager;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.TextView;

import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;

import java.io.File;
import java.security.SecureRandom;

public final class MainActivity extends Activity {
    private static final String TAG = "TropicoTunes";
    private static LocalStore localStore;

    private FrameLayout root;
    private WebView webView;
    private Bundle webState;
    private String webStateOrigin;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        webState = savedInstanceState == null ? null : savedInstanceState.getBundle("store");
        webStateOrigin = savedInstanceState == null ? null : savedInstanceState.getString("origin");
        root = new FrameLayout(this);
        if (Build.VERSION.SDK_INT >= 30) {
            getWindow().setDecorFitsSystemWindows(false);
            root.setOnApplyWindowInsetsListener((view, insets) -> {
                Insets safe = insets.getInsets(WindowInsets.Type.systemBars()
                        | WindowInsets.Type.displayCutout() | WindowInsets.Type.ime());
                view.setPadding(safe.left, safe.top, safe.right, safe.bottom);
                return insets;
            });
        }
        setContentView(root);
        startStore();
    }

    private void startStore() {
        showStatus(false);
        new Thread(() -> {
            try {
                LocalStore store = getOrStartStore(getApplicationContext());
                runOnUiThread(() -> {
                    if (!isFinishing() && !isDestroyed()) {
                        openStore(store);
                    }
                });
            } catch (RuntimeException error) {
                Log.e(TAG, "Failed to start the local store", error);
                runOnUiThread(() -> {
                    if (!isFinishing() && !isDestroyed()) {
                        showStatus(true);
                    }
                });
            }
        }, "tropico-startup").start();
    }

    private static synchronized LocalStore getOrStartStore(Context context) {
        if (localStore != null) {
            return localStore;
        }
        if (!Python.isStarted()) {
            Python.start(new AndroidPlatform(context));
        }
        byte[] randomBytes = new byte[32];
        new SecureRandom().nextBytes(randomBytes);
        String token = Base64.encodeToString(randomBytes,
                Base64.URL_SAFE | Base64.NO_WRAP | Base64.NO_PADDING);
        File databaseHome = new File(context.getNoBackupFilesDir(), "tropico");
        int port = Python.getInstance().getModule("tropico_android")
                .callAttr("start", databaseHome.getAbsolutePath(), token).toInt();
        localStore = new LocalStore(port, token);
        return localStore;
    }

    private void showStatus(boolean failed) {
        root.removeAllViews();
        LinearLayout panel = new LinearLayout(this);
        panel.setOrientation(LinearLayout.VERTICAL);
        panel.setGravity(Gravity.CENTER);
        root.addView(panel, new FrameLayout.LayoutParams(-1, -1));

        TextView message = new TextView(this);
        message.setText(failed ? R.string.startup_error : R.string.starting);
        message.setTextSize(18);
        message.setGravity(Gravity.CENTER);
        if (!failed) {
            panel.addView(new ProgressBar(this));
        }
        panel.addView(message);
        if (failed) {
            Button retry = new Button(this);
            retry.setText(R.string.retry);
            retry.setOnClickListener(view -> startStore());
            panel.addView(retry);
        }
    }

    private void openStore(LocalStore store) {
        CookieManager cookies = CookieManager.getInstance();
        cookies.setAcceptCookie(true);
        cookies.setCookie(store.url(), "tropico_native=" + store.token
                + "; Path=/; HttpOnly; SameSite=Strict", applied -> {
            if (isFinishing() || isDestroyed()) {
                return;
            }
            if (!applied) {
                showStatus(true);
                return;
            }
            attachWebView(store);
        });
    }

    private void attachWebView(LocalStore store) {
        webView = new WebView(this);
        WebSettings settings = webView.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(false);
        settings.setGeolocationEnabled(false);
        settings.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);

        webView.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                Uri uri = request.getUrl();
                if (store.owns(uri)) {
                    return false;
                }
                if (request.isForMainFrame() && "https".equals(uri.getScheme())) {
                    Intent browser = new Intent(Intent.ACTION_VIEW, uri);
                    try {
                        startActivity(browser);
                    } catch (android.content.ActivityNotFoundException ignored) {
                        // The local app works even if no external browser is installed.
                    }
                }
                return true;
            }
        });

        root.removeAllViews();
        root.addView(webView, new FrameLayout.LayoutParams(-1, -1));
        if (!store.url().equals(webStateOrigin)
                || webState == null || webView.restoreState(webState) == null) {
            webView.loadUrl(store.url());
        }
        webStateOrigin = store.url();
        webState = null;
    }

    @Override
    protected void onSaveInstanceState(Bundle outState) {
        super.onSaveInstanceState(outState);
        if (webView != null) {
            Bundle state = new Bundle();
            webView.saveState(state);
            outState.putBundle("store", state);
            outState.putString("origin", webStateOrigin);
        }
    }

    @Override
    public void onBackPressed() {
        if (webView != null && webView.canGoBack()) {
            webView.goBack();
        } else {
            super.onBackPressed();
        }
    }

    @Override
    protected void onDestroy() {
        if (webView != null) {
            root.removeView(webView);
            webView.destroy();
            webView = null;
        }
        super.onDestroy();
    }

    private static final class LocalStore {
        final int port;
        final String token;

        LocalStore(int port, String token) {
            this.port = port;
            this.token = token;
        }

        String url() {
            return "http://127.0.0.1:" + port + "/";
        }

        boolean owns(Uri uri) {
            return "http".equals(uri.getScheme())
                    && ("127.0.0.1:" + port).equals(uri.getAuthority());
        }
    }
}
