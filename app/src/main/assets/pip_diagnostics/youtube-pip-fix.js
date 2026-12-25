/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/. */

/*
 * Adapted from Mozilla WebCompat Bug 1956165:
 * https://bugzilla.mozilla.org/show_bug.cgi?id=1956165
 *
 * Mobile YouTube cancels Gecko PiP when its viewport shrinks. It interprets
 * the Android PiP window as a fullscreen exit. While the window is PiP-sized,
 * report the device dimensions and suppress YouTube's exitFullscreen call.
 */
(() => {
  "use strict";

  if (window.__firefoxPiPFix) return;

  const outerWidthDesc = Object.getOwnPropertyDescriptor(window, "outerWidth");
  const outerHeightDesc = Object.getOwnPropertyDescriptor(window, "outerHeight");
  if (!outerWidthDesc?.get || !outerHeightDesc?.get) return;

  const originalOuterWidth = outerWidthDesc.get;
  const originalOuterHeight = outerHeightDesc.get;

  const getRatio = (() => {
    let cachedRatio;
    return () => {
      if (cachedRatio === undefined) {
        const cfg = window.ytcfg?.get?.("WEB_PLAYER_CONTEXT_CONFIGS");
        const experiment =
          cfg?.WEB_PLAYER_CONTEXT_CONFIG_ID_MWEB_WATCH?.serializedExperimentFlags
            ?.match(/html5_picture_in_picture_logging_onresize_ratio=(\d+(\.\d+)?)/)?.[1];
        cachedRatio = Number.parseFloat(experiment) || 0.33;
      }
      return cachedRatio;
    };
  })();

  const inPipMode = (() => {
    let largestWindowArea = 0;
    return () => {
      const screenArea = window.screen.width * window.screen.height;
      const outerArea = originalOuterWidth() * originalOuterHeight();
      largestWindowArea = Math.max(largestWindowArea, screenArea, outerArea);
      return outerArea / largestWindowArea < getRatio();
    };
  })();

  outerWidthDesc.get = () =>
    inPipMode() ? window.screen.width : originalOuterWidth();
  outerHeightDesc.get = () =>
    inPipMode() ? window.screen.height : originalOuterHeight();
  Object.defineProperty(window, "outerWidth", outerWidthDesc);
  Object.defineProperty(window, "outerHeight", outerHeightDesc);

  const originalExitFullscreen = window.Document.prototype.exitFullscreen;
  Object.defineProperty(window.Document.prototype, "exitFullscreen", {
    configurable: true,
    writable: true,
    value: function () {
      if (inPipMode()) return undefined;
      return originalExitFullscreen.apply(this, arguments);
    }
  });

  // YouTube may call exitFullscreen while Android PiP is active. The wrapper
  // above intentionally suppresses that call to keep Gecko PiP alive. Replay
  // the exit after the viewport has returned to its normal size, otherwise
  // the restored browser remains stuck in site fullscreen.
  let wasInPipMode = inPipMode();
  let fullscreenExitGeneration = 0;
  const checkPipExit = () => {
    const currentlyInPipMode = inPipMode();
    const exitedPip = wasInPipMode && !currentlyInPipMode;
    wasInPipMode = currentlyInPipMode;
    if (!exitedPip) return;

    const generation = ++fullscreenExitGeneration;
    const exitIfStillFullscreen = () => {
      if (generation !== fullscreenExitGeneration || inPipMode()) return;
      if (!document.fullscreenElement) return;
      try {
        const result = originalExitFullscreen.call(document);
        if (result && typeof result.catch === "function") {
          result.catch(() => {});
        }
      } catch (_) {}
    };

    requestAnimationFrame(() => {
      requestAnimationFrame(() => {
        window.setTimeout(exitIfStillFullscreen, 180);
      });
    });
  };

  window.addEventListener("resize", checkPipExit, { passive: true });
  window.visualViewport?.addEventListener("resize", checkPipExit, { passive: true });

  Object.defineProperty(window, "__firefoxPiPFix", {
    configurable: false,
    value: true
  });
})();
