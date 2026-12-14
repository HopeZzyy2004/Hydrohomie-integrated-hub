package ph.org.hydrohomie.resident;

import android.Manifest;
import android.app.AlertDialog;
import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.provider.Settings;
import android.util.Log;
import android.webkit.GeolocationPermissions;
import android.webkit.ServiceWorkerClient;
import android.webkit.ServiceWorkerController;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;

import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.util.Collections;

public class MainActivity extends Activity {
    private static final int LOCATION_PERMISSION_REQUEST = 41;
    private static final String APP_HOST = "hydrohomie-public-production.up.railway.app";
    private static final String APP_URL = "https://" + APP_HOST + "/app/";
    private static final String APP_SCRIPT_PATH = "/app/js/app.js";

    private WebView webView;
    private GeolocationPermissions.Callback pendingLocationCallback;
    private String pendingLocationOrigin;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        webView = new WebView(this);
        WebSettings settings = webView.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setDatabaseEnabled(true);
        settings.setGeolocationEnabled(true);
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(false);
        settings.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        installServiceWorkerClient();
        webView.setWebViewClient(new AppWebViewClient());
        webView.setWebChromeClient(new AppWebChromeClient());
        setContentView(webView);

        if (savedInstanceState == null) {
            webView.loadUrl(APP_URL);
        } else {
            webView.restoreState(savedInstanceState);
        }
    }

    @Override
    protected void onSaveInstanceState(Bundle outState) {
        super.onSaveInstanceState(outState);
        webView.saveState(outState);
    }

    @Override
    public void onBackPressed() {
        if (webView.canGoBack()) {
            webView.goBack();
        } else {
            super.onBackPressed();
        }
    }

    @Override
    public void onRequestPermissionsResult(
            int requestCode, String[] permissions, int[] grantResults) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults);
        if (requestCode != LOCATION_PERMISSION_REQUEST || pendingLocationCallback == null) {
            return;
        }

        boolean granted = hasLocationPermission();
        completeLocationPermissionRequest(granted);
        if (!granted
                && !shouldShowRequestPermissionRationale(Manifest.permission.ACCESS_FINE_LOCATION)
                && !shouldShowRequestPermissionRationale(Manifest.permission.ACCESS_COARSE_LOCATION)) {
            showLocationSettingsPrompt();
        }
    }

    private boolean hasLocationPermission() {
        return checkSelfPermission(Manifest.permission.ACCESS_FINE_LOCATION)
                == PackageManager.PERMISSION_GRANTED
                || checkSelfPermission(Manifest.permission.ACCESS_COARSE_LOCATION)
                == PackageManager.PERMISSION_GRANTED;
    }

    private void requestLocationPermissions() {
        boolean needsRationale =
                shouldShowRequestPermissionRationale(Manifest.permission.ACCESS_FINE_LOCATION)
                        || shouldShowRequestPermissionRationale(
                                Manifest.permission.ACCESS_COARSE_LOCATION);
        if (!needsRationale) {
            requestSystemLocationPermissions();
            return;
        }

        new AlertDialog.Builder(this)
                .setTitle("Allow location access")
                .setMessage(
                        "HydroHomie uses your location to show where you are and include your "
                                + "location in an SOS. Android will ask you to allow access while "
                                + "using the app.")
                .setPositiveButton("Continue", (dialog, which) -> requestSystemLocationPermissions())
                .setNegativeButton("Not now", (dialog, which) -> completeLocationPermissionRequest(false))
                .setOnCancelListener(dialog -> completeLocationPermissionRequest(false))
                .show();
    }

    private void requestSystemLocationPermissions() {
        requestPermissions(
                new String[] {
                    Manifest.permission.ACCESS_COARSE_LOCATION,
                    Manifest.permission.ACCESS_FINE_LOCATION
                },
                LOCATION_PERMISSION_REQUEST);
    }

    private void completeLocationPermissionRequest(boolean granted) {
        if (pendingLocationCallback != null) {
            pendingLocationCallback.invoke(pendingLocationOrigin, granted, false);
        }
        pendingLocationCallback = null;
        pendingLocationOrigin = null;
    }

    private void showLocationSettingsPrompt() {
        new AlertDialog.Builder(this)
                .setTitle("Location permission is off")
                .setMessage("Enable location access for HydroHomie in Android app settings, then tap Use GPS again.")
                .setPositiveButton(
                        "Open settings",
                        (dialog, which) -> {
                            Intent intent = new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS);
                            intent.setData(Uri.parse("package:" + getPackageName()));
                            startActivity(intent);
                        })
                .setNegativeButton("Not now", null)
                .show();
    }

    private void installServiceWorkerClient() {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.N) {
            return;
        }
        ServiceWorkerController.getInstance().setServiceWorkerClient(new ServiceWorkerClient() {
            @Override
            public WebResourceResponse shouldInterceptRequest(WebResourceRequest request) {
                return interceptBundledAppScript(request);
            }
        });
    }

    private WebResourceResponse interceptBundledAppScript(WebResourceRequest request) {
        Uri uri = request.getUrl();
        if (!"https".equals(uri.getScheme())
                || !APP_HOST.equals(uri.getHost())
                || !APP_SCRIPT_PATH.equals(uri.getPath())) {
            return null;
        }
        try {
            return new WebResourceResponse(
                    "application/javascript", "UTF-8", getAssets().open("live-app.js"));
        } catch (IOException error) {
            Log.e("HydroHomie", "Could not load the bundled SOS screen update", error);
            return new WebResourceResponse(
                    "text/plain", "UTF-8", 500, "Bundled app script missing",
                    Collections.emptyMap(), new ByteArrayInputStream(new byte[0]));
        }
    }

    private final class AppWebViewClient extends WebViewClient {
        @Override
        public WebResourceResponse shouldInterceptRequest(
                WebView view, WebResourceRequest request) {
            WebResourceResponse bundled = interceptBundledAppScript(request);
            return bundled != null ? bundled : super.shouldInterceptRequest(view, request);
        }

        @Override
        public void onReceivedError(
                WebView view, WebResourceRequest request, WebResourceError error) {
            super.onReceivedError(view, request, error);
            Uri uri = request.getUrl();
            if (request.isForMainFrame()
                    && "https".equals(uri.getScheme())
                    && APP_HOST.equals(uri.getHost())) {
                String page = "<!doctype html><html lang=\"en\"><meta name=\"viewport\" "
                        + "content=\"width=device-width, initial-scale=1\"><title>Connection needed"
                        + "</title><body style=\"font:16px sans-serif;max-width:34rem;margin:18vh "
                        + "auto;padding:24px;color:#18324b;background:#f4f8fc\"><h1>Can't connect "
                        + "right now</h1><p>Connect to the internet, then try opening HydroHomie "
                        + "again.</p><a style=\"display:inline-block;padding:12px 18px;background:"
                        + "#2f7bff;color:white;border-radius:10px;text-decoration:none\" href=\""
                        + APP_URL + "\">Try again</a></body></html>";
                view.loadDataWithBaseURL(APP_URL, page, "text/html", "UTF-8", APP_URL);
            }
        }

        @Override
        public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
            Uri uri = request.getUrl();
            if ("https".equals(uri.getScheme()) && APP_HOST.equals(uri.getHost())) {
                return false;
            }

            try {
                Intent intent = "tel".equals(uri.getScheme())
                        ? new Intent(Intent.ACTION_DIAL, uri)
                        : new Intent(Intent.ACTION_VIEW, uri);
                startActivity(intent);
            } catch (android.content.ActivityNotFoundException ignored) {
                // Leave unsupported external links unopened.
            }
            return true;
        }
    }

    private final class AppWebChromeClient extends WebChromeClient {
        @Override
        public void onGeolocationPermissionsShowPrompt(
                String origin, GeolocationPermissions.Callback callback) {
            Uri originUri = Uri.parse(origin);
            if (!"https".equals(originUri.getScheme())
                    || !APP_HOST.equals(originUri.getHost())
                    || (originUri.getPort() != -1 && originUri.getPort() != 443)) {
                callback.invoke(origin, false, false);
                return;
            }
            if (hasLocationPermission()) {
                callback.invoke(origin, true, false);
                return;
            }

            pendingLocationOrigin = origin;
            pendingLocationCallback = callback;
            requestLocationPermissions();
        }
    }
}
