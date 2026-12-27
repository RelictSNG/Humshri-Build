import test from "node:test";
import assert from "node:assert/strict";
import worker from "../src/index.js";

const SECRET = "guardian-worker-test-secret";

async function signedRequest(payload, event = "issues", secret = SECRET) {
  const body = new TextEncoder().encode(JSON.stringify(payload));
  const key = await crypto.subtle.importKey(
    "raw",
    new TextEncoder().encode(secret),
    { name: "HMAC", hash: "SHA-256" },
    false,
    ["sign"],
  );
  const digest = new Uint8Array(await crypto.subtle.sign("HMAC", key, body));
  const signature = [...digest].map((byte) => byte.toString(16).padStart(2, "0")).join("");
  return new Request("https://guardian.test/github/webhook", {
    method: "POST",
    headers: {
      "content-type": "application/json",
      "x-github-event": event,
      "x-github-delivery": "unit-test-delivery",
      "x-hub-signature-256": `sha256=${signature}`,
    },
    body,
  });
}

function issuePayload(repository) {
  return {
    repository: { full_name: repository, default_branch: "main" },
    action: "opened",
    issue: { number: 42, title: "must not leave the Worker", body: "private issue text" },
  };
}

test("rejects an invalid signature before dispatch", async () => {
  const originalFetch = globalThis.fetch;
  let dispatches = 0;
  globalThis.fetch = async () => {
    dispatches += 1;
    return new Response(null, { status: 204 });
  };
  try {
    const request = new Request("https://guardian.test/github/webhook", {
      method: "POST",
      headers: {
        "x-github-event": "issues",
        "x-hub-signature-256": `sha256=${"0".repeat(64)}`,
      },
      body: JSON.stringify(issuePayload("RelictSNG/Humshri-GPT")),
    });
    const response = await worker.fetch(request, { GITHUB_WEBHOOK_SECRET: SECRET });
    assert.equal(response.status, 401);
    assert.equal((await response.json()).error, "Invalid signature");
    assert.equal(dispatches, 0);
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("ignores a validly signed event from a non-allowlisted repository", async () => {
  const originalFetch = globalThis.fetch;
  let dispatches = 0;
  globalThis.fetch = async () => {
    dispatches += 1;
    return new Response(null, { status: 204 });
  };
  try {
    const request = await signedRequest(issuePayload("attacker/other-repository"));
    const response = await worker.fetch(request, {
      GITHUB_WEBHOOK_SECRET: SECRET,
      GITHUB_DISPATCH_TOKEN: "test-token",
    });
    assert.equal(response.status, 200);
    assert.deepEqual(await response.json(), { accepted: true, ignored: true });
    assert.equal(dispatches, 0);
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("dispatches an allowlisted issue event with sanitized metadata only", async () => {
  const originalFetch = globalThis.fetch;
  const calls = [];
  globalThis.fetch = async (url, options) => {
    calls.push({ url, options });
    return new Response(null, { status: 204 });
  };
  try {
    const request = await signedRequest(issuePayload("RelictSNG/Humshri-GPT"));
    const response = await worker.fetch(request, {
      GITHUB_WEBHOOK_SECRET: SECRET,
      GITHUB_DISPATCH_TOKEN: "test-token",
    });
    assert.equal(response.status, 202);
    assert.deepEqual(await response.json(), { accepted: true, dispatched: true });
    assert.equal(calls.length, 1);
    assert.equal(calls[0].url, "https://api.github.com/repos/RelictSNG/Humshri-Build/dispatches");
    const dispatch = JSON.parse(calls[0].options.body);
    assert.equal(dispatch.event_type, "repository_guardian_event");
    assert.deepEqual(dispatch.client_payload, {
      source_repository: "RelictSNG/Humshri-GPT",
      source_event: "issues",
      default_branch: "main",
      delivery_id: "unit-test-delivery",
      action: "opened",
      number: 42,
    });
    assert.equal(JSON.stringify(dispatch).includes("private issue text"), false);
    assert.equal(JSON.stringify(dispatch).includes("must not leave"), false);
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("fails closed when the webhook secret is absent", async () => {
  const request = await signedRequest(issuePayload("RelictSNG/Humshri-GPT"));
  const response = await worker.fetch(request, {});
  assert.equal(response.status, 503);
  assert.equal((await response.json()).error, "Webhook secret is not configured");
});
