package nl.endless.schoonschip;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.ContentResolver;
import android.content.ContentValues;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Color;
import android.net.Uri;
import android.os.Bundle;
import android.provider.MediaStore;
import android.text.InputType;
import android.util.Base64;
import android.view.Gravity;
import android.view.Menu;
import android.view.MenuItem;
import android.view.ViewGroup;
import android.webkit.CookieManager;
import android.webkit.JavascriptInterface;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.widget.Toast;

import java.io.OutputStream;

/**
 * Schoonschip voor Android: een venster op de Schoonschip-server op je Raspberry Pi.
 * De koppeling is het adres dat het Pi-installatiescript laat zien:
 *   http://<pi-ip>:8765/login?token=....
 */
public class MainActivity extends Activity {
    private static final String PREFS = "schoonschip";
    private static final String SLEUTEL_BASIS = "basis";
    private static final int KIES_BESTAND = 42;

    private WebView web;
    private ValueCallback<Uri[]> bestandTerug;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        getWindow().setStatusBarColor(Color.parseColor("#050d1c"));
        if (getActionBar() != null) getActionBar().setTitle("⚓ Schoonschip");
        String basis = prefs().getString(SLEUTEL_BASIS, "");
        if (basis.isEmpty()) toonKoppelScherm(null);
        else toonWeb(basis, null);
    }

    private SharedPreferences prefs() {
        return getSharedPreferences(PREFS, MODE_PRIVATE);
    }

    // ------------------------------------------------------------ koppelen
    private void toonKoppelScherm(String melding) {
        web = null;
        LinearLayout l = new LinearLayout(this);
        l.setOrientation(LinearLayout.VERTICAL);
        l.setPadding(48, 64, 48, 48);
        l.setBackgroundColor(Color.parseColor("#081733"));

        TextView titel = new TextView(this);
        titel.setText("⚓ Schoonschip koppelen");
        titel.setTextSize(24);
        titel.setTextColor(Color.parseColor("#9fd0ff"));
        l.addView(titel);

        TextView uitleg = new TextView(this);
        uitleg.setText("Plak hier het koppel-adres dat het installatiescript op je Raspberry Pi liet zien. "
                + "Het ziet er zo uit:\n\nhttp://192.168.x.x:8765/login?token=...\n\n"
                + "Je telefoon moet in hetzelfde (thuis)netwerk zitten als de Pi"
                + " (of via Tailscale verbonden zijn)."
                + (melding != null ? "\n\n⚠ " + melding : ""));
        uitleg.setTextColor(Color.parseColor("#e8f0ff"));
        uitleg.setPadding(0, 24, 0, 24);
        l.addView(uitleg);

        final EditText invoer = new EditText(this);
        invoer.setHint("http://...:8765/login?token=...");
        invoer.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        invoer.setTextColor(Color.WHITE);
        invoer.setHintTextColor(Color.parseColor("#8ea6cc"));
        l.addView(invoer, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        Button knop = new Button(this);
        knop.setText("Koppelen");
        knop.setOnClickListener(v -> {
            String tekst = invoer.getText().toString().trim();
            Uri u = Uri.parse(tekst);
            if (u.getScheme() == null || u.getHost() == null
                    || !(u.getScheme().equals("http") || u.getScheme().equals("https"))) {
                Toast.makeText(this, "Dat is geen geldig adres.", Toast.LENGTH_LONG).show();
                return;
            }
            String basis = u.getScheme() + "://" + u.getHost() + (u.getPort() > 0 ? ":" + u.getPort() : "");
            prefs().edit().putString(SLEUTEL_BASIS, basis).apply();
            String login = (u.getPath() != null && u.getPath().startsWith("/login")) ? tekst : null;
            toonWeb(basis, login);
        });
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        lp.gravity = Gravity.END;
        lp.topMargin = 24;
        l.addView(knop, lp);

        final String opgeslagen = prefs().getString(SLEUTEL_BASIS, "");
        if (melding != null && !opgeslagen.isEmpty()) {
            Button opnieuw = new Button(this);
            opnieuw.setText("Opnieuw proberen (" + opgeslagen + ")");
            opnieuw.setOnClickListener(v -> toonWeb(opgeslagen, null));
            l.addView(opnieuw, lp);
        }
        setContentView(l);
    }

    // ------------------------------------------------------------ webweergave
    private void toonWeb(final String basis, String loginUrl) {
        web = new WebView(this);
        web.setBackgroundColor(Color.parseColor("#050d1c"));
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(false);
        s.setSupportMultipleWindows(false);
        CookieManager.getInstance().setAcceptCookie(true);

        final Uri basisUri = Uri.parse(basis);
        web.addJavascriptInterface(new Brug(), "SchoonschipAndroid");
        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest req) {
                Uri u = req.getUrl();
                if (basisUri.getHost().equals(u.getHost()) && basisUri.getPort() == u.getPort()) return false;
                openExtern(u.toString());
                return true;
            }

            @Override
            public void onReceivedError(WebView view, WebResourceRequest req, WebResourceError err) {
                if (req.isForMainFrame()) {
                    toonKoppelScherm("Kan " + basis + " niet bereiken (" + err.getDescription()
                            + "). Staat de Pi aan en zit je in hetzelfde netwerk?");
                }
            }
        });
        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onShowFileChooser(WebView v, ValueCallback<Uri[]> terug, FileChooserParams params) {
                if (bestandTerug != null) bestandTerug.onReceiveValue(null);
                bestandTerug = terug;
                Intent i = new Intent(Intent.ACTION_GET_CONTENT);
                i.addCategory(Intent.CATEGORY_OPENABLE);
                i.setType("*/*");
                i.putExtra(Intent.EXTRA_MIME_TYPES, new String[]{
                        "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "application/octet-stream"});
                try {
                    startActivityForResult(Intent.createChooser(i, "Kies een Word-bestand"), KIES_BESTAND);
                } catch (Exception e) {
                    bestandTerug = null;
                    return false;
                }
                return true;
            }
        });
        setContentView(web);
        web.loadUrl(loginUrl != null ? loginUrl : basis + "/");
    }

    @Override
    protected void onActivityResult(int code, int resultaat, Intent data) {
        if (code == KIES_BESTAND && bestandTerug != null) {
            Uri[] r = (resultaat == RESULT_OK && data != null && data.getData() != null) ? new Uri[]{data.getData()} : null;
            bestandTerug.onReceiveValue(r);
            bestandTerug = null;
            return;
        }
        super.onActivityResult(code, resultaat, data);
    }

    private void openExtern(String url) {
        try {
            Uri u = Uri.parse(url);
            Intent i = "mailto".equals(u.getScheme()) ? new Intent(Intent.ACTION_SENDTO, u) : new Intent(Intent.ACTION_VIEW, u);
            startActivity(i);
        } catch (Exception e) {
            Toast.makeText(this, "Geen app gevonden om dit te openen.", Toast.LENGTH_LONG).show();
        }
    }

    /** Functies die de webpagina mag aanroepen (window.SchoonschipAndroid). */
    private class Brug {
        @JavascriptInterface
        public void open(String url) {
            if (url == null) return;
            String laag = url.toLowerCase();
            if (laag.startsWith("https://") || laag.startsWith("mailto:")) runOnUiThread(() -> openExtern(url));
        }

        @JavascriptInterface
        public void kopieer(String tekst) {
            runOnUiThread(() -> {
                ClipboardManager cm = (ClipboardManager) getSystemService(Context.CLIPBOARD_SERVICE);
                cm.setPrimaryClip(ClipData.newPlainText("Schoonschip", tekst == null ? "" : tekst));
            });
        }

        @JavascriptInterface
        public void bewaar(String naam, String base64, String mime) {
            try {
                byte[] data = Base64.decode(base64, Base64.DEFAULT);
                String veiligeNaam = (naam == null ? "concept.eml" : naam).replaceAll("[\\\\/:*?\"<>|]", "_");
                ContentValues cv = new ContentValues();
                cv.put(MediaStore.Downloads.DISPLAY_NAME, veiligeNaam);
                cv.put(MediaStore.Downloads.MIME_TYPE, mime == null ? "application/octet-stream" : mime);
                ContentResolver cr = getContentResolver();
                Uri uri = cr.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, cv);
                if (uri == null) throw new Exception("geen opslagplek");
                try (OutputStream os = cr.openOutputStream(uri)) {
                    os.write(data);
                }
                runOnUiThread(() -> Toast.makeText(MainActivity.this, "Opgeslagen in Downloads: " + veiligeNaam, Toast.LENGTH_LONG).show());
            } catch (Exception e) {
                runOnUiThread(() -> Toast.makeText(MainActivity.this, "Opslaan mislukt: " + e.getMessage(), Toast.LENGTH_LONG).show());
            }
        }
    }

    // ------------------------------------------------------------ menu & terug
    @Override
    public boolean onCreateOptionsMenu(Menu menu) {
        menu.add(0, 1, 0, "Vernieuwen");
        menu.add(0, 2, 1, "Koppeling wijzigen");
        return true;
    }

    @Override
    public boolean onOptionsItemSelected(MenuItem item) {
        if (item.getItemId() == 1 && web != null) {
            web.reload();
            return true;
        }
        if (item.getItemId() == 2) {
            new AlertDialog.Builder(this)
                    .setTitle("Koppeling wijzigen")
                    .setMessage("Wil je een ander koppel-adres invoeren?")
                    .setPositiveButton("Ja", (d, w) -> {
                        prefs().edit().remove(SLEUTEL_BASIS).apply();
                        CookieManager.getInstance().removeAllCookies(null);
                        toonKoppelScherm(null);
                    })
                    .setNegativeButton("Nee", null)
                    .show();
            return true;
        }
        return super.onOptionsItemSelected(item);
    }

    @Override
    public void onBackPressed() {
        if (web != null && web.canGoBack()) web.goBack();
        else super.onBackPressed();
    }
}
