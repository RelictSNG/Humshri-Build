(() => {
  "use strict";

  const NATIVE_APP = "humshri.pip";
  const tracked = new WeakMap();
  const parents = new WeakMap();
  let nextVideoId = 1;
  let lastViewportEvent = 0;
  let lastMutationEvent = 0;

  const pagePipInterventionActive = () => {
    try {
      return window.wrappedJSObject?.__firefoxPiPFix === true;
    } catch (_) {
      return false;
    }
  };

  const pageBackgroundPlayInterventionActive = () => {
    try {
      return window.wrappedJSObject?.__humshriBackgroundPlayFix === true;
    } catch (_) {
      return false;
    }
  };

  const safeUrl = (value) => {
    if (!value) return "";
    try {
      const url = new URL(value, location.href);
      return url.origin + url.pathname;
    } catch (_) {
      return "";
    }
  };

  const send = (event, video, extra = {}) => {
    const rect = video && video.getBoundingClientRect
      ? video.getBoundingClientRect()
      : null;
    const state = video ? {
      videoId: tracked.get(video) || 0,
      connected: video.isConnected,
      paused: video.paused,
      ended: video.ended,
      fullscreen: !!document.fullscreenElement && (document.fullscreenElement === video || document.fullscreenElement.contains(video)),
      readyState: video.readyState,
      networkState: video.networkState,
      duration: Number.isFinite(video.duration) ? Math.round(video.duration * 1000) : -1,
      currentTime: Number.isFinite(video.currentTime) ? Math.round(video.currentTime * 1000) : -1,
      src: safeUrl(video.getAttribute("src") || ""),
      currentSrc: safeUrl(video.currentSrc || ""),
      width: video.videoWidth,
      height: video.videoHeight,
      rect: rect ? [Math.round(rect.x), Math.round(rect.y), Math.round(rect.width), Math.round(rect.height)] : [],
      parent: video.parentElement ? video.parentElement.tagName.toLowerCase() + (video.parentElement.id ? "#" + video.parentElement.id : "") : ""
    } : null;

    try {
      browser.runtime.sendNativeMessage(NATIVE_APP, {
        event,
        time: Date.now(),
        href: safeUrl(location.href),
        referrer: safeUrl(document.referrer),
        visibility: document.visibilityState,
        frame: window === window.top ? "top" : "frame",
        pipInterventionActive: pagePipInterventionActive(),
        backgroundPlayInterventionActive: pageBackgroundPlayInterventionActive(),
        video: state,
        extra
      }).catch(() => {});
    } catch (_) {}
  };

  // Only the top-level YouTube document owns the site's fullscreen state.
  // Keep this port in the isolated content-script world so its DOM API call is
  // not affected by youtube-pip-fix.js's MAIN-world exitFullscreen wrapper.
  if (window === window.top) {
    try {
      const controlPort = browser.runtime.connectNative(NATIVE_APP);
      controlPort.onMessage.addListener((message) => {
        if (!message) return;
        if (message.type === "probeVideoFrame") {
          const requestedVideoId = Number(message.videoId) || 0;
          const videos = Array.from(document.querySelectorAll("video"));
          let target = requestedVideoId
            ? videos.find((video) => tracked.get(video) === requestedVideoId &&
                !video.paused && !video.ended)
            : null;
          if (!target) {
            target = videos
              .filter((video) => !video.paused && !video.ended)
              .sort((a, b) => {
                const ar = a.getBoundingClientRect();
                const br = b.getBoundingClientRect();
                return (br.width * br.height) - (ar.width * ar.height);
              })[0] || null;
          }
          if (!target) {
            const pausedFrame = videos.find((video) =>
              video.readyState >= 2 && video.videoWidth > 0 && video.videoHeight > 0
            );
            if (pausedFrame) {
              send("native_video_frame_probe_unavailable", pausedFrame, {
                requestedVideoId,
                reason: "paused-frame-ready"
              });
            } else {
              send("native_video_frame_probe_waiting", null, {
                requestedVideoId,
                videoCount: videos.length
              });
            }
            return;
          }
          if (typeof target.requestVideoFrameCallback !== "function") {
            send("native_video_frame_probe_unsupported", target, { requestedVideoId });
            return;
          }
          try {
            target.requestVideoFrameCallback((now, metadata) => {
              send("native_video_frame_presented", target, {
                requestedVideoId,
                presentedFrames: metadata.presentedFrames,
                mediaTimeMs: Number.isFinite(metadata.mediaTime)
                  ? Math.round(metadata.mediaTime * 1000)
                  : -1,
                expectedDisplayTime: metadata.expectedDisplayTime
              });
            });
          } catch (error) {
            send("native_video_frame_probe_failed", target, {
              requestedVideoId,
              error: String(error && error.message || error).slice(0, 160)
            });
          }
          return;
        }
        if (message.type !== "exitFullscreen") return;
        const hadFullscreen = Boolean(document.fullscreenElement);
        if (!hadFullscreen) {
          send("native_exit_fullscreen_noop", null, { hadFullscreen: false });
          return;
        }
        try {
          const result = document.exitFullscreen();
          Promise.resolve(result).then(
            () => send("native_exit_fullscreen_complete", null, {
              hadFullscreen: true,
              fullscreenAfter: Boolean(document.fullscreenElement)
            }),
            (error) => send("native_exit_fullscreen_failed", null, {
              hadFullscreen: true,
              error: String(error && error.message || error).slice(0, 160)
            })
          );
        } catch (error) {
          send("native_exit_fullscreen_failed", null, {
            hadFullscreen: true,
            error: String(error && error.message || error).slice(0, 160)
          });
        }
      });
      send("native_control_port_connected", null, { topFrame: true });
    } catch (error) {
      send("native_control_port_failed", null, {
        error: String(error && error.message || error).slice(0, 160)
      });
    }
  }

  const trackVideo = (video, reason) => {
    if (!(video instanceof HTMLVideoElement)) return;
    const parent = video.parentElement
      ? video.parentElement.tagName.toLowerCase() + (video.parentElement.id ? "#" + video.parentElement.id : "")
      : "";
    if (!tracked.has(video)) {
      tracked.set(video, nextVideoId++);
      parents.set(video, parent);
      send("video_node_added", video, { reason });
      for (const name of ["playing", "pause", "waiting", "stalled", "ended", "emptied",
                          "loadstart", "loadedmetadata", "loadeddata", "canplay", "canplaythrough",
                          "durationchange", "error", "seeking", "seeked"]) {
        video.addEventListener(name, () => send("video_" + name, video), true);
      }
    } else if (parents.get(video) !== parent) {
      const previousParent = parents.get(video) || "";
      parents.set(video, parent);
      send("video_node_reparented", video, { reason, previousParent, parent });
    }
  };

  const scan = (root, reason) => {
    if (!root) return;
    if (root instanceof HTMLVideoElement) trackVideo(root, reason);
    if (root.querySelectorAll) root.querySelectorAll("video").forEach((video) => trackVideo(video, reason));
  };

  document.addEventListener("play", (event) => {
    if (event.target instanceof HTMLVideoElement) trackVideo(event.target, "play-capture");
  }, true);

  for (const name of ["pagehide", "pageshow", "beforeunload"]) {
    window.addEventListener(name, () => send("document_" + name, null), true);
  }
  document.addEventListener("visibilitychange", () => send("document_visibilitychange", null), true);
  document.addEventListener("__humshri_visibilitychange_suppressed", (event) => {
    send("document_visibilitychange_suppressed", null, event.detail || {});
  }, true);
  document.addEventListener("fullscreenchange", () => send("document_fullscreenchange", null), true);
  document.addEventListener("MozStopPictureInPicture", (event) => {
    send("document_moz_stop_picture_in_picture", event.target instanceof HTMLVideoElement ? event.target : null);
  }, true);
  window.addEventListener("resize", () => {
    const now = Date.now();
    if (now - lastViewportEvent < 400) return;
    lastViewportEvent = now;
    send("viewport_resize", null, { width: innerWidth, height: innerHeight });
  }, true);
  if (window.visualViewport) {
    window.visualViewport.addEventListener("resize", () => {
      const now = Date.now();
      if (now - lastViewportEvent < 400) return;
      lastViewportEvent = now;
      send("visual_viewport_resize", null, {
        width: Math.round(window.visualViewport.width),
        height: Math.round(window.visualViewport.height),
        scale: window.visualViewport.scale
      });
    }, true);
  }

  const observer = new MutationObserver((records) => {
    const now = Date.now();
    for (const record of records) {
      if (record.type === "attributes" && record.target instanceof HTMLVideoElement) {
        trackVideo(record.target, "attribute");
        if (record.attributeName === "src" || record.attributeName === "poster") {
          send("video_attribute_" + record.attributeName, record.target);
        }
      } else if (record.type === "attributes" && record.target instanceof HTMLSourceElement) {
        const video = record.target.closest("video");
        if (video) {
          trackVideo(video, "source-attribute");
          send("video_source_attribute_" + record.attributeName, video);
        }
      }
      for (const node of record.removedNodes) {
        if (node instanceof HTMLVideoElement) {
          trackVideo(node, "removed");
          send("video_node_removed", node);
        } else if (node.querySelectorAll) {
          node.querySelectorAll("video").forEach((video) => {
            trackVideo(video, "ancestor-removed");
            send("video_ancestor_removed", video);
          });
        }
      }
      for (const node of record.addedNodes) scan(node, "dom-added");
    }
    if (now - lastMutationEvent >= 1500) {
      lastMutationEvent = now;
      const videos = document.querySelectorAll("video");
      videos.forEach((video) => trackVideo(video, "mutation-scan"));
      if (videos.length) send("video_dom_snapshot", videos[0], { count: videos.length });
    }
  });

  const start = () => {
    scan(document, "initial");
    if (document.documentElement) {
      observer.observe(document.documentElement, {
        subtree: true,
        childList: true,
        attributes: true,
        attributeFilter: ["src", "poster"]
      });
    }
    send("document_observer_started", null);
  };

  if (document.documentElement) start();
  else document.addEventListener("DOMContentLoaded", start, { once: true });
})();
