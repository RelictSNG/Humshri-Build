/*
 * Humshri adaptation of Mozilla's Video Background Play Fix.
 *
 * Original project: https://github.com/mozilla/video-bg-play
 * Copyright (c) 2017 Mozilla Corporation.
 * Licensed under the MIT License; see LICENSE-video-bg-play.txt.
 *
 * The original add-on is specifically intended to prevent YouTube and Vimeo
 * from pausing Firefox for Android playback after the page becomes hidden.
 * Humshri applies the YouTube behavior in MAIN world so the page sees the
 * overridden Page Visibility API values directly.
 */
(() => {
  "use strict";

  const hostname = window.location.hostname.toLowerCase();
  const isYouTube =
    /(^|\.)youtube\.com$/.test(hostname) ||
    /(^|\.)youtube-nocookie\.com$/.test(hostname);

  if (!isYouTube || window.__humshriBackgroundPlayFix === true) return;

  let visibilityOverrideInstalled = false;
  try {
    Object.defineProperties(document, {
      hidden: {
        configurable: true,
        enumerable: true,
        get: () => false
      },
      visibilityState: {
        configurable: true,
        enumerable: true,
        get: () => "visible"
      }
    });
    visibilityOverrideInstalled = true;
  } catch (_) {
    // Still block the event below. The diagnostic event records whether the
    // property override itself was accepted by this document.
  }

  window.addEventListener("visibilitychange", (event) => {
    const hiddenDescriptor = Object.getOwnPropertyDescriptor(Document.prototype, "hidden");
    const stateDescriptor = Object.getOwnPropertyDescriptor(Document.prototype, "visibilityState");
    const actualHidden = typeof hiddenDescriptor?.get === "function"
      ? hiddenDescriptor.get.call(document)
      : null;
    const actualVisibilityState = typeof stateDescriptor?.get === "function"
      ? stateDescriptor.get.call(document)
      : null;

    // Preserve native visibility diagnostics for Humshri's isolated content
    // script before preventing the website from reacting to this event.
    try {
      document.dispatchEvent(new CustomEvent("__humshri_visibilitychange_suppressed", {
        detail: {
          actualHidden,
          actualVisibilityState,
          visibilityOverrideInstalled,
          frame: window === window.top ? "top" : "frame",
          time: Date.now()
        }
      }));
    } catch (_) {}

    event.stopImmediatePropagation();
  }, true);

  // The upstream add-on also refreshes YouTube's user-activity timestamp.
  // Keep the original cadence and key choice rather than inventing a new one.
  if (isYouTube) {
    loop(pressKey, 60 * 1000, 10 * 1000);
  }

  Object.defineProperty(window, "__humshriBackgroundPlayFix", {
    configurable: false,
    value: true
  });

  function pressKey() {
    const keyCodes = [18];
    const key = keyCodes[getRandomInt(0, keyCodes.length)];
    sendKeyEvent("keydown", key);
    sendKeyEvent("keyup", key);
  }

  function sendKeyEvent(type, key) {
    document.dispatchEvent(new KeyboardEvent(type, {
      bubbles: true,
      cancelable: true,
      keyCode: key,
      which: key
    }));
  }

  function loop(callback, delay, jitter) {
    const offset = getRandomInt(-jitter / 2, jitter / 2);
    window.setTimeout(() => {
      callback();
      loop(callback, delay, jitter);
    }, Math.max(delay + offset, 0));
  }

  function getRandomInt(minValue, maxValue) {
    const min = Math.ceil(minValue);
    const max = Math.floor(maxValue);
    return Math.floor(Math.random() * (max - min)) + min;
  }
})();
