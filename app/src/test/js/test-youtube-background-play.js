#!/usr/bin/env node
"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const scriptPath = path.resolve(
  __dirname,
  "../../main/assets/pip_diagnostics/youtube-background-play.js"
);
const source = fs.readFileSync(scriptPath, "utf8");

function runForHost(hostname) {
  let nativeHidden = true;
  let nativeVisibilityState = "hidden";

  class DocumentMock {
    get hidden() { return nativeHidden; }
    get visibilityState() { return nativeVisibilityState; }
  }
  class CustomEventMock {
    constructor(type, options = {}) {
      this.type = type;
      this.detail = options.detail;
    }
  }
  class KeyboardEventMock {
    constructor(type, options = {}) {
      this.type = type;
      Object.assign(this, options);
    }
  }

  const windowListeners = new Map();
  const dispatchedEvents = [];
  const document = new DocumentMock();
  document.dispatchEvent = (event) => {
    dispatchedEvents.push(event);
    return true;
  };

  const window = {
    location: { hostname },
    navigator: { userAgent: "Mozilla/5.0 (Android 14; Mobile)" },
    setTimeout: () => 1,
    addEventListener: (type, callback, capture) => {
      windowListeners.set(type, { callback, capture });
    }
  };
  window.top = window;

  const context = {
    window,
    document,
    Document: DocumentMock,
    CustomEvent: CustomEventMock,
    KeyboardEvent: KeyboardEventMock,
    Date,
    Math,
    Object
  };

  vm.runInNewContext(source, context);
  return { document, window, windowListeners, dispatchedEvents };
}

{
  const result = runForHost("m.youtube.com");
  assert.equal(result.document.hidden, false);
  assert.equal(result.document.visibilityState, "visible");
  assert.equal(result.window.__humshriBackgroundPlayFix, true);

  const listener = result.windowListeners.get("visibilitychange");
  assert.ok(listener, "visibilitychange capture listener is registered");
  assert.equal(listener.capture, true, "visibilitychange listener runs in capture phase");

  let stopped = false;
  let pageHandlerCalled = false;
  listener.callback({
    stopImmediatePropagation() {
      stopped = true;
    }
  });
  if (!stopped) pageHandlerCalled = true;

  assert.equal(stopped, true, "website visibility handlers are blocked");
  assert.equal(pageHandlerCalled, false, "website handler does not receive visibilitychange");

  const diagnostic = result.dispatchedEvents.find(
    (event) => event.type === "__humshri_visibilitychange_suppressed"
  );
  assert.ok(diagnostic, "Humshri diagnostic event is emitted");
  assert.equal(diagnostic.detail.actualHidden, true);
  assert.equal(diagnostic.detail.actualVisibilityState, "hidden");
  assert.equal(diagnostic.detail.visibilityOverrideInstalled, true);
  assert.equal(diagnostic.detail.frame, "top");
}

{
  const result = runForHost("www.youtube-nocookie.com");
  assert.equal(result.document.hidden, false);
  assert.equal(result.document.visibilityState, "visible");
  assert.equal(result.window.__humshriBackgroundPlayFix, true);
}

{
  const result = runForHost("example.com");
  assert.equal(result.window.__humshriBackgroundPlayFix, undefined);
  assert.equal(result.windowListeners.has("visibilitychange"), false);
}

console.log("YouTube background-play content-script tests: PASS");
