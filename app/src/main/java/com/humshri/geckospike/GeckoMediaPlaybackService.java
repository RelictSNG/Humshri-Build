package com.humshri.geckospike;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.drawable.Drawable;
import android.media.MediaMetadata;
import android.media.session.MediaSession;
import android.media.session.PlaybackState;
import android.os.Build;
import android.os.IBinder;
import android.os.Handler;
import android.os.Looper;
import android.util.Log;

public final class GeckoMediaPlaybackService extends Service {
    private static final String CHANNEL_ID = "humshri_media_playback";
    private static final int NOTIFICATION_ID = 4102;

    private static final String ACTION_UPDATE = "com.humshri.geckospike.MEDIA_UPDATE";
    private static final String ACTION_STOP = "com.humshri.geckospike.MEDIA_STOP";
    private static final String ACTION_PLAY = "com.humshri.geckospike.MEDIA_PLAY";
    private static final String ACTION_PAUSE = "com.humshri.geckospike.MEDIA_PAUSE";
    private static final String ACTION_ARTWORK = "com.humshri.geckospike.MEDIA_ARTWORK";

    private static volatile Bitmap currentArtwork;
    private static volatile boolean serviceRunning;
    private static volatile boolean taskRemoved;
    private static volatile GeckoMediaPlaybackService instance;

    // Position callbacks can arrive before the foreground service has created its
    // MediaSession. Keep only the newest callback until the session is ready.
    private static final Object POSITION_UPDATE_LOCK = new Object();
    private static long nextPositionSequence;
    private static PositionUpdate pendingPositionUpdate;

    private static final class PositionUpdate {
        final long sequence;
        final long positionMs;
        final long durationMs;
        final float playbackRate;

        PositionUpdate(long sequence, long positionMs, long durationMs, float playbackRate) {
            this.sequence = sequence;
            this.positionMs = positionMs;
            this.durationMs = durationMs;
            this.playbackRate = playbackRate;
        }
    }

    private static volatile CommandListener commandListener;

    public interface CommandListener {
        void onPlayFromSystem();
        void onPauseFromSystem();
        default void onSeekToFromSystem(long positionMs) {
            // Legacy activities may not expose seek-to; keep them source-compatible.
        }
    }

    public static void setCommandListener(CommandListener listener) {
        commandListener = listener;
        if (listener != null) {
            taskRemoved = false;
        }
    }

    /** Clear only the listener owned by the Activity being destroyed. */
    public static void clearCommandListener(CommandListener listener) {
        if (commandListener == listener) {
            commandListener = null;
        }
    }

    public static void update(Context context, boolean playing, String title, String artist) {
        update(context, playing, title, artist,
                PlaybackState.PLAYBACK_POSITION_UNKNOWN, 0L, 1f);
    }

    public static void update(Context context, boolean playing, String title, String artist,
                              long positionMs, long durationMs, float playbackRate) {
        if (taskRemoved) return;
        final long updateSequence;
        synchronized (POSITION_UPDATE_LOCK) {
            updateSequence = ++nextPositionSequence;
        }
        Intent intent = new Intent(context, GeckoMediaPlaybackService.class)
                .setAction(ACTION_UPDATE)
                .putExtra("playing", playing)
                .putExtra("title", title)
                .putExtra("artist", artist)
                .putExtra("positionMs", positionMs)
                .putExtra("durationMs", durationMs)
                .putExtra("playbackRate", playbackRate)
                .putExtra("updateSequence", updateSequence);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            context.startForegroundService(intent);
        } else {
            context.startService(intent);
        }
    }

    /** Updates only the playback timeline; position callbacks must not restart the FGS. */
    public static void updatePosition(long positionMs, long durationMs, float playbackRate) {
        GeckoMediaPlaybackService service = instance;
        synchronized (POSITION_UPDATE_LOCK) {
            pendingPositionUpdate = new PositionUpdate(
                    ++nextPositionSequence, positionMs, durationMs, playbackRate);
        }
        if (service != null) {
            service.mainHandler.post(service::applyPendingPositionUpdate);
        }
    }

    private void applyPendingPositionUpdate() {
        if (Looper.myLooper() != Looper.getMainLooper()) {
            mainHandler.post(this::applyPendingPositionUpdate);
            return;
        }
        if (instance != this || !foregroundStarted || mediaSession == null) return;

        PositionUpdate update;
        synchronized (POSITION_UPDATE_LOCK) {
            update = pendingPositionUpdate;
            if (update == null) return;
            if (update.sequence <= lastAppliedPositionSequence) {
                pendingPositionUpdate = null;
                return;
            }
            pendingPositionUpdate = null;
        }

        if (update.sequence <= lastAppliedPositionSequence) return;
        lastAppliedPositionSequence = update.sequence;
        mediaPositionMs = update.positionMs;
        boolean durationChanged = mediaDurationMs != update.durationMs;
        mediaDurationMs = update.durationMs;
        mediaPlaybackRate = update.playbackRate;
        if (durationChanged) updateMetadata();
        updatePlaybackState();

        long now = android.os.SystemClock.elapsedRealtime();
        if (now - lastPositionDiagnosticAtMs >= 30_000L) {
            lastPositionDiagnosticAtMs = now;
            Log.d("HumshriMedia", "Position-only MediaSession update; foreground service unchanged");
        }
    }

    public static void updateArtwork(Context context, Bitmap artwork) {
        if (taskRemoved) return;
        currentArtwork = artwork;
        if (serviceRunning) {
            context.startService(new Intent(context, GeckoMediaPlaybackService.class)
                    .setAction(ACTION_ARTWORK));
        }
    }

    public static void stop(Context context) {
        context.stopService(new Intent(context, GeckoMediaPlaybackService.class));
    }

    private final Handler mainHandler = new Handler(Looper.getMainLooper());
    private long lastPositionDiagnosticAtMs;
    private long lastAppliedPositionSequence;

    @Override
    public void onCreate() {
        super.onCreate();
        instance = this;
        serviceRunning = true;
        Log.i("HumshriMedia", "Media playback service created");
        createNotificationChannel();
        fallbackArtwork = createFallbackArtwork();
        mediaSession = new MediaSession(this, "Humshri GeckoView");
        mediaSession.setFlags(MediaSession.FLAG_HANDLES_MEDIA_BUTTONS
                | MediaSession.FLAG_HANDLES_TRANSPORT_CONTROLS);
        mediaSession.setCallback(new MediaSession.Callback() {
            @Override
            public void onPlay() {
                CommandListener listener = commandListener;
                if (listener != null) listener.onPlayFromSystem();
            }

            @Override
            public void onPause() {
                CommandListener listener = commandListener;
                if (listener != null) listener.onPauseFromSystem();
            }

            @Override
            public void onStop() {
                CommandListener listener = commandListener;
                if (listener != null) listener.onPauseFromSystem();
            }

            @Override
            public void onSeekTo(long positionMs) {
                CommandListener listener = commandListener;
                if (listener != null) listener.onSeekToFromSystem(positionMs);
            }
        });
        mediaSession.setActive(true);
    }

    private MediaSession mediaSession;
    private Bitmap fallbackArtwork;
    private boolean foregroundStarted;
    private boolean isPlaying;
    private String mediaTitle = "Video playback";
    private String mediaArtist = "Humshri";
    private long mediaPositionMs = PlaybackState.PLAYBACK_POSITION_UNKNOWN;
    private long mediaDurationMs = 0L;
    private float mediaPlaybackRate = 1f;

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        if (intent == null || ACTION_STOP.equals(intent.getAction())) {
            stopForeground(STOP_FOREGROUND_REMOVE);
            stopSelf(startId);
            return START_NOT_STICKY;
        }
        if (ACTION_PLAY.equals(intent.getAction())) {
            CommandListener listener = commandListener;
            if (listener != null) listener.onPlayFromSystem();
            return START_NOT_STICKY;
        }
        if (ACTION_PAUSE.equals(intent.getAction())) {
            CommandListener listener = commandListener;
            if (listener != null) listener.onPauseFromSystem();
            return START_NOT_STICKY;
        }
        if (ACTION_ARTWORK.equals(intent.getAction())) {
            updateSession(mediaTitle, mediaArtist);
            Notification notification = buildNotification(isPlaying, mediaTitle, mediaArtist);
            if (foregroundStarted) {
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                    startForeground(NOTIFICATION_ID, notification,
                            ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PLAYBACK);
                } else {
                    startForeground(NOTIFICATION_ID, notification);
                }
            } else {
                NotificationManager manager = getSystemService(NotificationManager.class);
                if (manager != null) manager.notify(NOTIFICATION_ID, notification);
            }
            return START_NOT_STICKY;
        }

        boolean playing = intent.getBooleanExtra("playing", false);
        String title = intent.getStringExtra("title");
        String artist = intent.getStringExtra("artist");
        long updateSequence = intent.getLongExtra("updateSequence", 0L);
        if (updateSequence >= lastAppliedPositionSequence) {
            lastAppliedPositionSequence = updateSequence;
            isPlaying = playing;
            mediaTitle = title == null || title.isEmpty() ? "Video playback" : title;
            mediaArtist = artist == null || artist.isEmpty() ? "Humshri" : artist;
            mediaPositionMs = intent.getLongExtra("positionMs", PlaybackState.PLAYBACK_POSITION_UNKNOWN);
            mediaDurationMs = intent.getLongExtra("durationMs", 0L);
            mediaPlaybackRate = intent.getFloatExtra("playbackRate", 1f);
            Log.d("HumshriMedia", "Full media state update action=" + intent.getAction()
                    + " sequence=" + updateSequence);
            updateSession(mediaTitle, mediaArtist);
        } else {
            Log.d("HumshriMedia", "Ignored stale full media update sequence=" + updateSequence
                    + " lastApplied=" + lastAppliedPositionSequence);
        }
        Notification notification = buildNotification(isPlaying, mediaTitle, mediaArtist);

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            startForeground(NOTIFICATION_ID, notification,
                    ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PLAYBACK);
        } else {
            startForeground(NOTIFICATION_ID, notification);
        }
        foregroundStarted = true;
        applyPendingPositionUpdate();
        return START_NOT_STICKY;
    }

    private void updateSession(String title, String artist) {
        mediaTitle = title == null || title.isEmpty() ? "Video playback" : title;
        mediaArtist = artist == null || artist.isEmpty() ? "Humshri" : artist;
        updateMetadata();
        updatePlaybackState();
        mediaSession.setActive(true);
    }

    private void updateMetadata() {
        MediaMetadata.Builder metadataBuilder = new MediaMetadata.Builder()
                .putString(MediaMetadata.METADATA_KEY_TITLE, mediaTitle)
                .putString(MediaMetadata.METADATA_KEY_ARTIST, mediaArtist);
        Bitmap artwork = currentArtwork;
        if (artwork != null) {
            metadataBuilder.putBitmap(MediaMetadata.METADATA_KEY_ART, artwork);
            metadataBuilder.putBitmap(MediaMetadata.METADATA_KEY_ALBUM_ART, artwork);
        }
        if (mediaDurationMs > 0L) {
            metadataBuilder.putLong(MediaMetadata.METADATA_KEY_DURATION, mediaDurationMs);
        }
        mediaSession.setMetadata(metadataBuilder.build());
    }

    private void updatePlaybackState() {
        long actions = PlaybackState.ACTION_PLAY | PlaybackState.ACTION_PAUSE
                | PlaybackState.ACTION_PLAY_PAUSE | PlaybackState.ACTION_STOP;
        if (mediaDurationMs > 0L) actions |= PlaybackState.ACTION_SEEK_TO;
        PlaybackState state = new PlaybackState.Builder()
                .setActions(actions)
                .setState(isPlaying ? PlaybackState.STATE_PLAYING : PlaybackState.STATE_PAUSED,
                        mediaPositionMs, isPlaying ? mediaPlaybackRate : 0f)
                .build();
        mediaSession.setPlaybackState(state);
    }

    private Notification buildNotification(boolean playing, String title, String artist) {
        Intent openIntent = new Intent(this, HumshriBrowserActivity.class)
                .setFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP | Intent.FLAG_ACTIVITY_CLEAR_TOP);
        PendingIntent contentPendingIntent = PendingIntent.getActivity(this, 0, openIntent,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);

        String action = playing ? ACTION_PAUSE : ACTION_PLAY;
        int icon = playing ? android.R.drawable.ic_media_pause : android.R.drawable.ic_media_play;
        String actionTitle = playing ? "Pause" : "Play";
        PendingIntent actionPendingIntent = PendingIntent.getService(this,
                playing ? 1 : 2,
                new Intent(this, GeckoMediaPlaybackService.class).setAction(action),
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);

        Notification.Builder builder = new Notification.Builder(this, CHANNEL_ID)
                .setSmallIcon(R.drawable.ic_notification)
                .setLargeIcon(currentArtwork != null ? currentArtwork : fallbackArtwork)
                .setContentTitle(title == null || title.isEmpty() ? "Video playback" : title)
                .setContentText(artist == null || artist.isEmpty() ? "Humshri" : artist)
                .setContentIntent(contentPendingIntent)
                .setCategory(Notification.CATEGORY_TRANSPORT)
                .setVisibility(Notification.VISIBILITY_PUBLIC)
                .setOnlyAlertOnce(true)
                .setOngoing(playing)
                .addAction(new Notification.Action.Builder(icon, actionTitle,
                        actionPendingIntent).build())
                .setStyle(new Notification.MediaStyle()
                        .setMediaSession(mediaSession.getSessionToken())
                        .setShowActionsInCompactView(0));
        return builder.build();
    }

    private Bitmap createFallbackArtwork() {
        Drawable icon = getDrawable(R.mipmap.ic_launcher);
        if (icon == null) return null;
        int size = 128;
        Bitmap bitmap = Bitmap.createBitmap(size, size, Bitmap.Config.ARGB_8888);
        Canvas canvas = new Canvas(bitmap);
        icon.setBounds(0, 0, size, size);
        icon.draw(canvas);
        return bitmap;
    }

    private void createNotificationChannel() {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O) return;
        NotificationChannel channel = new NotificationChannel(CHANNEL_ID,
                "Media playback", NotificationManager.IMPORTANCE_LOW);
        channel.setDescription("Playback controls for active browser media");
        NotificationManager manager = getSystemService(NotificationManager.class);
        if (manager != null) manager.createNotificationChannel(channel);
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }

    @Override
    public void onTaskRemoved(Intent rootIntent) {
        // A media foreground service outlives its Activity when the user dismisses
        // the browser task from Recents. Remove the system media notification and
        // release the session instead of leaving a ghost playback card behind.
        taskRemoved = true;
        isPlaying = false;
        CommandListener listener = commandListener;
        if (listener != null) {
            listener.onPauseFromSystem();
        }
        if (mediaSession != null) {
            mediaSession.setPlaybackState(new PlaybackState.Builder()
                    .setState(PlaybackState.STATE_STOPPED,
                            PlaybackState.PLAYBACK_POSITION_UNKNOWN, 0f)
                    .setActions(0)
                    .build());
            mediaSession.setActive(false);
        }
        stopForeground(STOP_FOREGROUND_REMOVE);
        commandListener = null;
        stopSelf();
        super.onTaskRemoved(rootIntent);
    }

    @Override
    public void onDestroy() {
        Log.i("HumshriMedia", "Media playback service destroyed");
        if (instance == this) instance = null;
        serviceRunning = false;
        foregroundStarted = false;
        currentArtwork = null;
        if (mediaSession != null) {
            mediaSession.setActive(false);
            mediaSession.release();
            mediaSession = null;
        }
        super.onDestroy();
    }
}
