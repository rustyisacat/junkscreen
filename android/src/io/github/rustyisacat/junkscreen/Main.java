package io.github.rustyisacat.junkscreen;

import android.app.Activity;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.graphics.SurfaceTexture;
import android.net.nsd.NsdManager;
import android.net.nsd.NsdServiceInfo;
import android.os.Bundle;
import android.os.Handler;
import android.os.SystemClock;
import android.provider.Settings;
import android.text.InputType;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.Surface;
import android.view.TextureView;
import android.view.View;
import android.view.WindowManager;
import android.view.inputmethod.InputMethodManager;
import android.widget.Button;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.io.IOException;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.LinkedHashMap;
import java.util.Locale;
import java.util.Map;
import java.util.concurrent.LinkedBlockingQueue;
import org.json.JSONException;
import org.json.JSONObject;

public class Main extends Activity implements TextureView.SurfaceTextureListener {
    private static final String TYPE = "_junkscreen._tcp.";
    private static final int PORT = 8731;

    private final Handler ui = new Handler();
    private final Map<String, String> computers = new LinkedHashMap<String, String>(); // name -> address
    private final ArrayDeque<NsdServiceInfo> toResolve = new ArrayDeque<NsdServiceInfo>();
    private SharedPreferences saved;
    private NsdManager nsd;
    private NsdManager.DiscoveryListener discovery;
    private boolean resolving;

    private FrameLayout root;
    private TextureView video;
    private LinearLayout menu;
    private volatile Surface surface;
    private Connection connection;
    private String chosen;         // computer to use: a name, an address, or "usb"
    private String typedCode;
    private boolean typingAddress;
    private int monitorWidth, monitorHeight;

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        saved = getSharedPreferences("junkscreen", 0);
        nsd = (NsdManager) getSystemService(Context.NSD_SERVICE);
        root = new FrameLayout(this);
        root.setBackgroundColor(Color.BLACK);
        video = new TextureView(this);
        video.setSurfaceTextureListener(this);
        video.setOnTouchListener(new Touches());
        root.addView(video, new FrameLayout.LayoutParams(-1, -1, Gravity.CENTER));
        menu = new LinearLayout(this);
        menu.setOrientation(LinearLayout.VERTICAL);
        menu.setGravity(Gravity.CENTER);
        menu.setBackgroundColor(0xff15102b);
        root.addView(menu, new FrameLayout.LayoutParams(-1, -1));
        root.addOnLayoutChangeListener(new View.OnLayoutChangeListener() {
            public void onLayoutChange(View v, int l, int t, int r, int b, int ol, int ot, int or, int ob) {
                if ((r - l != or - ol || b - t != ob - ot) && monitorWidth > 0) {
                    ui.post(new Runnable() { public void run() { fit(monitorWidth, monitorHeight); } });
                }
            }
        });
        setContentView(root);
        chosen = saved.getString("chosen", null);
        read(getIntent());
    }

    @Override protected void onNewIntent(Intent intent) {
        if (intent.hasCategory(Intent.CATEGORY_HOME)) return; // Home pressed while already here
        setIntent(intent);
        stop();
        read(intent);
        start();
    }

    private void read(Intent intent) {
        if (intent.getBooleanExtra("usb", false)) {
            chosen = "usb";
            typedCode = intent.getStringExtra("code");
        } else if ("usb".equals(chosen)) {
            chosen = saved.getString("chosen", null);
        }
    }

    @Override protected void onStart() {
        super.onStart();
        discover();
        start();
    }

    @Override protected void onStop() {
        stop();
        if (discovery != null) {
            try { nsd.stopServiceDiscovery(discovery); } catch (IllegalArgumentException ignored) { }
            discovery = null;
        }
        super.onStop();
    }

    @Override public void onWindowFocusChanged(boolean focused) {
        super.onWindowFocusChanged(focused);
        if (focused) immersive();
    }

    /** Hide the bars again; the keyboard brings them back. */
    private void immersive() {
        root.setSystemUiVisibility(View.SYSTEM_UI_FLAG_FULLSCREEN | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
                | View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY | View.SYSTEM_UI_FLAG_LAYOUT_STABLE
                | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION);
    }

    @Override public void onBackPressed() {
        if (chosen != null) {
            stop();
            chosen = null;
            saved.edit().remove("chosen").apply();
            list(null);
        } else if (typingAddress) {
            list(null);
        } else if (!isHome()) { // there is nowhere to go back to from a home screen
            super.onBackPressed();
        }
    }

    // ---- finding computers

    private void discover() {
        discovery = new NsdManager.DiscoveryListener() {
            public void onDiscoveryStarted(String t) { }
            public void onDiscoveryStopped(String t) { }
            public void onStartDiscoveryFailed(String t, int e) { }
            public void onStopDiscoveryFailed(String t, int e) { }
            public void onServiceFound(final NsdServiceInfo found) {
                ui.post(new Runnable() { public void run() { toResolve.add(found); resolve(); } });
            }
            public void onServiceLost(final NsdServiceInfo lost) {
                ui.post(new Runnable() { public void run() {
                    synchronized (computers) { computers.remove(lost.getServiceName()); }
                    if (chosen == null && !typingAddress) list(null);
                } });
            }
        };
        nsd.discoverServices(TYPE, NsdManager.PROTOCOL_DNS_SD, discovery);
    }

    private void resolve() { // NsdManager can only resolve one at a time
        if (resolving || toResolve.isEmpty()) return;
        resolving = true;
        nsd.resolveService(toResolve.poll(), new NsdManager.ResolveListener() {
            public void onResolveFailed(NsdServiceInfo s, int e) { done(null); }
            public void onServiceResolved(NsdServiceInfo s) { done(s); }
            private void done(final NsdServiceInfo s) {
                ui.post(new Runnable() { public void run() {
                    resolving = false;
                    if (s != null && s.getHost() != null) {
                        synchronized (computers) { computers.put(s.getServiceName(), s.getHost().getHostAddress()); }
                        if (chosen == null && !typingAddress) list(null);
                    }
                    resolve();
                } });
            }
        });
    }

    // ---- menus

    private void clear(String heading) {
        menu.removeAllViews();
        menu.setVisibility(View.VISIBLE);
        TextView text = new TextView(this);
        text.setText(heading);
        text.setTextSize(24);
        text.setTextColor(Color.WHITE);
        text.setGravity(Gravity.CENTER);
        text.setPadding(40, 20, 40, 40);
        menu.addView(text);
    }

    private void button(String label, final Runnable action) {
        Button button = new Button(this);
        button.setText(label);
        button.setAllCaps(false);
        button.setTextSize(22);
        button.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) { action.run(); }
        });
        menu.addView(button, new LinearLayout.LayoutParams(700, -2));
    }

    private EditText field(String hint, int type) {
        EditText field = new EditText(this);
        field.setHint(hint);
        field.setInputType(type);
        field.setTextSize(28);
        field.setGravity(Gravity.CENTER);
        menu.addView(field, new LinearLayout.LayoutParams(700, -2));
        return field;
    }

    private void list(String note) {
        typingAddress = false;
        clear((note == null ? "" : note + "\n\n")
                + (computers.isEmpty() ? "Looking for computers running junkscreen…" : "Tap your computer"));
        for (final String name : computers.keySet()) {
            button(name, new Runnable() { public void run() { choose(name); } });
        }
        button("Type an address instead", new Runnable() { public void run() { address(); } });
        button("Start straight into JunkScreen: " + (isHome() ? "on" : "off"), new Runnable() {
            public void run() { setHome(!isHome()); }
        });
        button("Tablet settings", new Runnable() { public void run() {
            startActivity(new Intent(Settings.ACTION_SETTINGS));
        } });
    }

    // ---- being the home screen

    private ComponentName home() {
        return new ComponentName(this, getPackageName() + ".Home");
    }

    private boolean isHome() {
        return getPackageManager().getComponentEnabledSetting(home())
                == PackageManager.COMPONENT_ENABLED_STATE_ENABLED;
    }

    private void setHome(boolean on) {
        getPackageManager().setComponentEnabledSetting(home(), on
                ? PackageManager.COMPONENT_ENABLED_STATE_ENABLED : PackageManager.COMPONENT_ENABLED_STATE_DEFAULT,
                PackageManager.DONT_KILL_APP);
        list(on ? "Press the Home button and pick JunkScreen (tap Always if asked)." : null);
    }

    private void address() {
        typingAddress = true;
        clear("Your computer's address, like 192.168.1.20");
        final EditText field = field("address", InputType.TYPE_CLASS_PHONE);
        button("Connect", new Runnable() { public void run() {
            String typed = field.getText().toString().trim();
            if (typed.length() > 0) choose(typed);
        } });
    }

    private void askCode(String note) {
        stop();
        clear(note + "\nType the code shown on your computer");
        final EditText field = field("123 456", InputType.TYPE_CLASS_NUMBER);
        button("Pair", new Runnable() { public void run() {
            String typed = field.getText().toString().trim();
            if (typed.length() == 0) return;
            typedCode = typed;
            start();
        } });
        button("Back", new Runnable() { public void run() { onBackPressed(); } });
    }

    private void changed() {
        stop();
        clear("This computer's identity is not the one you paired with.\n"
                + "If you reinstalled junkscreen, forget it and pair again.\nOtherwise do not connect.");
        button("Forget and pair again", new Runnable() { public void run() {
            saved.edit().remove("pin." + chosen).apply();
            start();
        } });
        button("Back", new Runnable() { public void run() { onBackPressed(); } });
    }

    private void choose(String computer) {
        chosen = computer;
        saved.edit().putString("chosen", computer).apply();
        start();
    }

    // ---- connecting

    private void start() {
        stop();
        if (chosen == null) {
            list(null);
        } else {
            clear("Connecting…\n(Back to choose another computer)");
            connection = new Connection();
            connection.start();
        }
    }

    /** The cable is gone: go back to the computer picked for Wi-Fi. */
    private void leaveUsb() {
        getIntent().removeExtra("usb"); // or a restarted activity would go straight back
        chosen = saved.getString("chosen", null);
        typedCode = null;
        start();
    }

    private void stop() {
        if (connection != null) connection.cancel();
        connection = null;
    }

    /** Places to try, best first. Others are only tried with the pin, so a stranger learns nothing. */
    private List<String> addresses(String computer) {
        List<String> all = new ArrayList<String>();
        if (computer.equals("usb")) {
            all.add("127.0.0.1");
            return all;
        }
        synchronized (computers) {
            String found = computers.get(computer);
            if (found != null) all.add(found);
            if (computer.matches("[0-9.]+")) all.add(computer);
            String last = saved.getString("last." + computer, null);
            if (last != null) all.add(last);
            if (saved.getString("pin." + computer, null) != null) all.addAll(computers.values());
        }
        return new ArrayList<String>(new LinkedHashSet<String>(all));
    }

    /** After a new address, Android may not say so; asking again does. */
    private void rediscover() {
        synchronized (computers) { computers.clear(); }
        toResolve.clear();
        if (discovery != null) {
            try { nsd.stopServiceDiscovery(discovery); } catch (IllegalArgumentException ignored) { }
            discover();
        }
    }

    private final class Connection extends Thread {
        private volatile boolean cancelled, finished;
        private volatile Link link;
        final LinkedBlockingQueue<byte[]> touches = new LinkedBlockingQueue<byte[]>();
        private final String computer = chosen;
        private final String code = typedCode;
        private int tries;

        void cancel() {
            cancelled = true;
            interrupt();
            final Link open = link;
            if (open != null) new Thread() { public void run() { open.close(); } }.start();
        }

        private void later(final Runnable r) {
            ui.post(new Runnable() { public void run() { if (!cancelled) r.run(); } });
        }

        @Override public void run() {
            while (!cancelled && !finished) {
                try {
                    session();
                } catch (Link.Changed e) {
                    later(new Runnable() { public void run() { changed(); } });
                    return;
                } catch (IOException e) {
                    if (computer.equals("usb") && tries >= 2 && saved.getString("chosen", null) != null) {
                        later(new Runnable() { public void run() { leaveUsb(); } });
                        return;
                    }
                    if (++tries % 4 == 0) later(new Runnable() { public void run() { rediscover(); } });
                    later(new Runnable() { public void run() {
                        clear("Cannot reach your computer. Trying again…\n"
                                + "Is junkscreen running, and port 8731 allowed?\n(Back to choose another)");
                    } });
                } catch (JSONException e) {
                    later(new Runnable() { public void run() { clear("Unexpected reply. Trying again…"); } });
                } catch (RuntimeException e) {
                    later(new Runnable() { public void run() { clear("Video failed. Trying again…"); } });
                }
                if (!cancelled && !finished) SystemClock.sleep(2000);
            }
        }

        private void session() throws IOException, JSONException {
            while (surface == null && !cancelled) SystemClock.sleep(100);
            List<String> places = addresses(computer);
            if (places.isEmpty()) throw new IOException("not found yet");
            final String host = places.get(tries % places.size());
            boolean usb = computer.equals("usb");
            String pin = usb ? null : saved.getString("pin." + computer, null);
            Link open;
            try {
                open = new Link(host, PORT, pin);
            } catch (Link.Changed e) {
                if (tries % places.size() != 0) throw new IOException("another computer is there now");
                throw e;
            }
            final String identity = open.certSha256();
            String token = saved.getString("token." + identity, null);
            if (token == null && code == null) {
                open.close();
                ask("");
                return;
            }
            link = open;
            Screen screen = null;
            Thread writer = null;
            try {
                if (cancelled) return;
                JSONObject hello = new JSONObject();
                if (token != null) hello.put("token", token); else hello.put("code", code);
                open.send(Link.HELLO, hello.toString().getBytes("UTF-8"));
                Link.Message reply = open.read();
                if (reply.type != Link.OK) {
                    if (token != null) { // unpaired on the computer
                        saved.edit().remove("token." + identity).commit();
                        if (code == null) ask("This device is no longer paired.");
                    } else {
                        ask("That code did not work.");
                    }
                    return;
                }
                JSONObject ok = new JSONObject(new String(reply.body, "UTF-8"));
                SharedPreferences.Editor edit = saved.edit();
                if (ok.has("token")) edit.putString("token." + identity, ok.getString("token"));
                if (!computer.equals("usb")) edit.putString("pin." + computer, identity).putString("last." + computer, host);
                edit.apply();
                tries = 0;
                ui.post(new Runnable() { public void run() { typedCode = null; } });
                final int width = ok.getInt("width"), height = ok.getInt("height");
                screen = new Screen(surface, width, height);
                writer = writer(open);
                later(new Runnable() { public void run() {
                    ((InputMethodManager) getSystemService(Context.INPUT_METHOD_SERVICE))
                            .hideSoftInputFromWindow(root.getWindowToken(), 0);
                    menu.removeAllViews();
                    menu.setVisibility(View.GONE);
                    immersive();
                    fit(width, height);
                } });
                while (!cancelled) {
                    Link.Message message = open.read();
                    if (message.type == Link.VIDEO) screen.feed(message.body);
                }
            } finally {
                link = null;
                if (writer != null) writer.interrupt();
                if (screen != null) screen.release();
                open.close();
                touches.clear();
            }
        }

        /** Stop this connection and show the code screen. */
        private void ask(final String note) {
            finished = true;
            ui.post(new Runnable() { public void run() {
                if (connection != Connection.this) return;
                typedCode = null;
                askCode(note);
            } });
        }

        private Thread writer(final Link open) {
            touches.clear();
            Thread thread = new Thread() {
                public void run() {
                    try {
                        while (true) open.send(Link.TOUCH, touches.take());
                    } catch (Exception e) {
                        open.close();
                    }
                }
            };
            thread.start();
            return thread;
        }
    }

    /** Keep the monitor's shape; what is left over stays black and ignores touches. */
    private void fit(int width, int height) {
        monitorWidth = width;
        monitorHeight = height;
        int w = root.getWidth(), h = root.getHeight();
        if (w * height > h * width) w = h * width / height; else h = w * height / width;
        video.setLayoutParams(new FrameLayout.LayoutParams(w, h, Gravity.CENTER));
    }

    /** One finger taps and drags; a three-finger tap closes the window under the fingers. */
    private final class Touches implements View.OnTouchListener {
        private static final int WAIT = 70; // ms to see whether more fingers are coming
        private int finger = -1, most;
        private boolean pressed;
        private float x, y, startX, startY, sumX, sumY;
        private long began, sent;

        private void send(String kind, float atX, float atY) {
            if (connection == null) return;
            connection.touches.offer(
                    String.format(Locale.US, "{\"t\":\"%s\",\"x\":%.5f,\"y\":%.5f}", kind, atX, atY).getBytes());
            sent = SystemClock.uptimeMillis();
        }

        private float fx(View v, MotionEvent e, int i) { return Math.max(0, Math.min(1, e.getX(i) / v.getWidth())); }
        private float fy(View v, MotionEvent e, int i) { return Math.max(0, Math.min(1, e.getY(i) / v.getHeight())); }

        private final Runnable press = new Runnable() {
            public void run() {
                if (finger < 0 || pressed || most > 1) return;
                pressed = true;
                send("down", startX, startY);
                ui.postDelayed(heartbeat, 500);
            }
        };

        private final Runnable heartbeat = new Runnable() { // a finger held still has to say it is there
            public void run() {
                if (!pressed) return;
                send("move", x, y);
                ui.postDelayed(this, 500);
            }
        };

        private void letGo() {
            if (pressed) send("up", x, y);
            pressed = false;
            ui.removeCallbacks(press);
            ui.removeCallbacks(heartbeat);
        }

        @Override public boolean onTouch(View v, MotionEvent e) {
            int action = e.getActionMasked();
            if (action == MotionEvent.ACTION_DOWN) {
                letGo();
                finger = e.getPointerId(0);
                most = 1;
                x = startX = fx(v, e, 0);
                y = startY = fy(v, e, 0);
                began = SystemClock.uptimeMillis();
                ui.postDelayed(press, WAIT);
            } else if (action == MotionEvent.ACTION_POINTER_DOWN) {
                if (e.getPointerCount() > most) {
                    most = e.getPointerCount();
                    sumX = sumY = 0;
                    for (int i = 0; i < most; i++) {
                        sumX += fx(v, e, i);
                        sumY += fy(v, e, i);
                    }
                }
                ui.removeCallbacks(press);
                if (most >= 3) letGo();
            } else if (action == MotionEvent.ACTION_MOVE) {
                int index = e.findPointerIndex(finger);
                if (index < 0 || most >= 3) return true;
                x = fx(v, e, index);
                y = fy(v, e, index);
                if (pressed && SystemClock.uptimeMillis() - sent >= 16) send("move", x, y);
            } else if (action == MotionEvent.ACTION_UP) {
                if (most >= 3) {
                    if (SystemClock.uptimeMillis() - began < 800) send("close", sumX / most, sumY / most);
                } else if (!pressed && most == 1) { // a quick tap, over before the wait was
                    send("down", startX, startY);
                    send("up", x, y);
                }
                letGo();
                finger = -1;
            } else if (action == MotionEvent.ACTION_CANCEL) {
                letGo();
                finger = -1;
            }
            return true;
        }
    }

    public void onSurfaceTextureAvailable(SurfaceTexture t, int w, int h) { surface = new Surface(t); }
    public void onSurfaceTextureSizeChanged(SurfaceTexture t, int w, int h) { }
    public void onSurfaceTextureUpdated(SurfaceTexture t) { }
    public boolean onSurfaceTextureDestroyed(SurfaceTexture t) {
        surface = null;
        if (connection != null) connection.cancel();
        return true;
    }
}
