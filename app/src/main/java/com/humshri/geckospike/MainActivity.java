package com.humshri.geckospike;

import android.app.Activity;
import android.app.PictureInPictureParams;
import android.content.Intent;
import android.content.res.Configuration;
import android.os.Build;
import android.os.Bundle;
import android.util.Log;
import android.util.Rational;
import android.view.View;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.TextView;

import org.mozilla.geckoview.GeckoResult;
import org.mozilla.geckoview.GeckoRuntime;
import org.mozilla.geckoview.GeckoSession;
import org.mozilla.geckoview.GeckoSessionSettings;
import org.mozilla.geckoview.GeckoView;
import org.mozilla.geckoview.MediaSession;
import org.mozilla.geckoview.PictureInPictureController;

public final class MainActivity extends Activity
        implements GeckoMediaPlaybackService.CommandListener {
    private static final String TAG = "GeckoViewSpike";

    private GeckoRuntime runtime;
    private GeckoSession mainSession;
    private GeckoSession pipSession;
    private GeckoView mainView;
    private GeckoView pipView;
    private FrameLayout root;
    private LinearLayout toolbar;
    private EditText address;
    private TextView status;

    private MediaSession activeMediaSession;
    private boolean mediaSessionActive;
    private boolean mediaPlaying;
    private boolean fullscreen;
    private boolean pipRequestPending;
    private String mediaTitle = "Video playback";
    private String mediaArtist = "Humshri";

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);

        runtime = ((HumshriApplication) getApplication()).getGeckoRuntime();
        runtime.configurationChanged(getResources().getConfiguration());
        GeckoSessionSettings sessionSettings = new GeckoSessionSettings.Builder()
                .suspendMediaWhenInactive(false)
                .build();
        mainSession = new GeckoSession(sessionSettings);
        mainSession.open(runtime);
        configureSession(mainSession);
        GeckoMediaPlaybackService.setCommandListener(this);

        root = new FrameLayout(this);
        LinearLayout shell = new LinearLayout(this);
        shell.setOrientation(LinearLayout.VERTICAL);

        toolbar = new LinearLayout(this);
        toolbar.setOrientation(LinearLayout.HORIZONTAL);
        address = new EditText(this);
        address.setSingleLine(true);
        address.setText("https://www.youtube.com/");
        toolbar.addView(address, new LinearLayout.LayoutParams(0, dp(48), 1f));
        Button go = new Button(this);
        go.setText("Go");
        toolbar.addView(go, new LinearLayout.LayoutParams(dp(64), dp(48)));
        status = new TextView(this);
        status.setText("Humshri GeckoView 163 · fullscreen/PiP/media test");

        shell.addView(toolbar);
        shell.addView(status);
        mainView = new GeckoView(this);
        mainView.setSession(mainSession);
        shell.addView(mainView, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f));
        root.addView(shell, new FrameLayout.LayoutParams(
                FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT));

        pipView = new GeckoView(this);
        pipView.setVisibility(View.GONE);
        root.addView(pipView, new FrameLayout.LayoutParams(
                FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT));
        setContentView(root);

        go.setOnClickListener(v -> loadAddress());
        address.setOnEditorActionListener((v, actionId, event) -> {
            loadAddress();
            return true;
        });
        mainSession.loadUri("https://www.youtube.com/");
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }

    private void loadAddress() {
        String value = address.getText().toString().trim();
        if (value.isEmpty()) return;
        if (!value.matches("^[a-zA-Z][a-zA-Z0-9+.-]*:.*")) value = "https://" + value;
        mainSession.loadUri(value);
    }

    private void configureSession(GeckoSession session) {
        session.setContentDelegate(new GeckoSession.ContentDelegate() {
            @Override
            public void onTitleChange(GeckoSession source, String title) {
                runOnUiThread(() -> status.setText("Title: " + (title == null ? "" : title)));
            }

            @Override
            public void onFullScreen(GeckoSession source, boolean enabled) {
                if (source != mainSession) return;
                fullscreen = enabled;
                Log.i(TAG, "fullscreen=" + enabled);
                runOnUiThread(() -> applyFullscreenUi(enabled));
            }

            @Override
            public void onCrash(GeckoSession source) {
                Log.e(TAG, "Gecko content process crashed");
                runOnUiThread(() -> status.setText("Gecko content process crashed"));
            }
        });

        session.setMediaSessionDelegate(new MediaSession.Delegate() {
            @Override
            public void onActivated(GeckoSession source, MediaSession media) {
                if (source != mainSession) return;
                activeMediaSession = media;
                mediaSessionActive = true;
                Log.i(TAG, "media session activated");
            }

            @Override
            public void onDeactivated(GeckoSession source, MediaSession media) {
                if (source != mainSession || activeMediaSession != media) return;
                Log.i(TAG, "media session deactivated");
                activeMediaSession = null;
                mediaSessionActive = false;
                mediaPlaying = false;
                GeckoMediaPlaybackService.stop(MainActivity.this);
            }

            @Override
            public void onMetadata(GeckoSession source, MediaSession media,
                    MediaSession.Metadata metadata) {
                if (source != mainSession) return;
                if (metadata.title != null && !metadata.title.isEmpty()) {
                    mediaTitle = metadata.title;
                }
                if (metadata.artist != null && !metadata.artist.isEmpty()) {
                    mediaArtist = metadata.artist;
                }
                if (mediaPlaying) updateSystemMediaSession(true);
            }

            @Override
            public void onPlay(GeckoSession source, MediaSession media) {
                if (source != mainSession) return;
                activeMediaSession = media;
                mediaSessionActive = true;
                mediaPlaying = true;
                Log.i(TAG, "media playback started");
                mainSession.setPriorityHint(GeckoSession.PRIORITY_HIGH);
                updateSystemMediaSession(true);
            }

            @Override
            public void onPause(GeckoSession source, MediaSession media) {
                if (source != mainSession) return;
                mediaPlaying = false;
                Log.i(TAG, "media playback paused");
                mainSession.setPriorityHint(GeckoSession.PRIORITY_DEFAULT);
                updateSystemMediaSession(false);
            }
        });

        session.setPictureInPictureDelegate(
                new PictureInPictureController.SessionPictureInPicture.Delegate() {
            @Override
            public void onEnterPictureInPicture(GeckoSession source, String placementToken,
                    PictureInPictureController.VideoDetails videoDetails) {
                Log.i(TAG, "Gecko PiP callback; tokenPresent=" +
                        (placementToken != null && !placementToken.isEmpty()) +
                        " video=" + videoDetails.videoWidth + "x" + videoDetails.videoHeight);
                runOnUiThread(() -> enterGeckoPictureInPicture(source, placementToken,
                        videoDetails));
            }

            @Override
            public void onExitPictureInPicture(GeckoSession source) {
                Log.i(TAG, "Gecko requested PiP close");
                runOnUiThread(() -> finishGeckoPictureInPicture());
            }
        });
    }

    private void applyFullscreenUi(boolean enabled) {
        toolbar.setVisibility(enabled ? View.GONE : View.VISIBLE);
        status.setVisibility(enabled ? View.GONE : View.VISIBLE);

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            getWindow().setDecorFitsSystemWindows(!enabled);
            WindowInsetsController controller = getWindow().getInsetsController();
            if (controller != null) {
                if (enabled) {
                    controller.setSystemBarsBehavior(
                            WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE);
                    controller.hide(WindowInsets.Type.systemBars());
                } else {
                    controller.show(WindowInsets.Type.systemBars());
                }
            }
        } else {
            getWindow().getDecorView().setSystemUiVisibility(enabled
                    ? View.SYSTEM_UI_FLAG_FULLSCREEN
                        | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
                        | View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY
                        | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN
                        | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION
                        | View.SYSTEM_UI_FLAG_LAYOUT_STABLE
                    : View.SYSTEM_UI_FLAG_VISIBLE);
        }
    }

    @Override
    protected void onUserLeaveHint() {
        super.onUserLeaveHint();
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O
                || !fullscreen || !mediaPlaying || !mediaSessionActive
                || activeMediaSession == null || mainSession == null
                || pipSession != null || pipRequestPending) {
            return;
        }

        pipRequestPending = true;
        Log.i(TAG, "requesting Gecko PiP because user is leaving active fullscreen video");
        try {
            mainSession.getSessionPictureInPicture().request().accept(
                    new GeckoResult.Consumer<Void>() {
                        @Override
                        public void accept(Void value) {
                            pipRequestPending = false;
                            if (pipSession == null) {
                                Log.w(TAG, "Gecko PiP request completed without opening a window");
                            }
                        }
                    },
                    new GeckoResult.Consumer<Throwable>() {
                        @Override
                        public void accept(Throwable error) {
                            pipRequestPending = false;
                            Log.w(TAG, "Gecko PiP request failed", error);
                        }
                    });
        } catch (Throwable error) {
            pipRequestPending = false;
            Log.w(TAG, "Unable to request Gecko PiP", error);
        }
    }

    private void enterGeckoPictureInPicture(GeckoSession source, String token,
            PictureInPictureController.VideoDetails videoDetails) {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O || source != mainSession
                || !fullscreen || !mediaPlaying || token == null || token.isEmpty()) {
            Log.w(TAG, "Ignoring PiP request: missing token or video is not active fullscreen playback");
            pipRequestPending = false;
            return;
        }
        if (pipSession != null) finishGeckoPictureInPicture();

        source.getSessionPictureInPicture().setKeepActive(true);
        GeckoSessionSettings pipSettings = new GeckoSessionSettings.Builder()
                .pictureInPictureToken(token)
                .suspendMediaWhenInactive(false)
                .build();
        pipSession = new GeckoSession(pipSettings);
        pipSession.open(runtime);
        pipView.setSession(pipSession);
        pipView.setVisibility(View.VISIBLE);
        mainView.setVisibility(View.GONE);

        int width = videoDetails.videoWidth > 0 ? videoDetails.videoWidth : 16;
        int height = videoDetails.videoHeight > 0 ? videoDetails.videoHeight : 9;
        PictureInPictureParams params = new PictureInPictureParams.Builder()
                .setAspectRatio(new Rational(width, height))
                .build();
        boolean entered = enterPictureInPictureMode(params);
        if (!entered) {
            Log.w(TAG, "Android rejected PiP request");
            finishGeckoPictureInPicture();
        }
        pipRequestPending = false;
    }

    private void finishGeckoPictureInPicture() {
        if (pipSession == null) return;
        GeckoSession old = pipSession;
        pipSession = null;
        try {
            old.getSessionPictureInPicture().exit();
        } catch (Throwable error) {
            Log.w(TAG, "PiP exit notification failed", error);
        }
        pipView.setVisibility(View.GONE);
        pipView.setSession(null);
        old.close();
        if (mainSession != null) {
            mainSession.getSessionPictureInPicture().setKeepActive(false);
            mainView.setVisibility(View.VISIBLE);
        }
    }

    private void updateSystemMediaSession(boolean playing) {
        if (activeMediaSession == null) return;
        GeckoMediaPlaybackService.update(this, playing, mediaTitle, mediaArtist);
    }

    @Override
    public void onPlayFromSystem() {
        MediaSession media = activeMediaSession;
        if (media != null && mediaSessionActive) {
            media.play();
        }
    }

    @Override
    public void onPauseFromSystem() {
        MediaSession media = activeMediaSession;
        if (media != null && mediaSessionActive) {
            media.pause();
        }
    }

    @Override
    public void onPictureInPictureModeChanged(boolean inPip, Configuration newConfig) {
        super.onPictureInPictureModeChanged(inPip, newConfig);
        Log.i(TAG, "Android PiP mode=" + inPip);
        if (!inPip && pipSession != null) finishGeckoPictureInPicture();
    }

    @Override
    public void onConfigurationChanged(Configuration newConfig) {
        super.onConfigurationChanged(newConfig);
        runtime.configurationChanged(newConfig);
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (mainSession != null) mainSession.setFocused(true);
    }

    @Override
    protected void onPause() {
        if (mainSession != null) mainSession.setFocused(false);
        super.onPause();
    }

    @Override
    protected void onDestroy() {
        GeckoMediaPlaybackService.clearCommandListener(this);
        if (pipSession != null) {
            try { pipSession.close(); } catch (Throwable ignored) { }
            pipSession = null;
        }
        if (mainSession != null) {
            try { mainSession.close(); } catch (Throwable ignored) { }
            mainSession = null;
        }
        super.onDestroy();
    }
}
