const ALLOWED_REPOSITORIES = new Set([
  "RelictSNG/Humshri-GPT",
  "RelictSNG/Humshri-Build",
]);

const ALLOWED_EVENTS = new Set([
  "push",
  "pull_request",
  "issues",
  "release",
  "workflow_run",
]);

function hexToBytes(value) {
  if (!/^[0-9a-f]{64}$/i.test(value)) return null;
  const bytes = new Uint8Array(32);
  for (let i = 0; i < bytes.length; i += 1) {
    bytes[i] = Number.parseInt(value.slice(i * 2, i * 2 + 2), 16);
  }
  return bytes;
}

function constantTimeEqual(left, right) {
  if (!(left instanceof Uint8Array) || !(right instanceof Uint8Array)) return false;
  let difference = left.length ^ right.length;
  const length = Math.max(left.length, right.length);
  for (let i = 0; i < length; i += 1) {
    difference |= (left[i % left.length] || 0) ^ (right[i % right.length] || 0);
  }
  return difference === 0;
}

async function verifySignature(body, header, secret) {
  if (!header?.startsWith("sha256=") || !secret) return false;
  const supplied = hexToBytes(header.slice(7));
  if (!supplied) return false;

  const key = await crypto.subtle.importKey(
    "raw",
    new TextEncoder().encode(secret),
    { name: "HMAC", hash: "SHA-256" },
    false,
    ["sign"],
  );
  const digest = new Uint8Array(await crypto.subtle.sign("HMAC", key, body));
  return constantTimeEqual(digest, supplied);
}

function safeEventPayload(eventName, payload, deliveryId) {
  const repository = payload?.repository?.full_name;
  if (!ALLOWED_REPOSITORIES.has(repository)) return null;

  const defaultBranch = payload.repository.default_branch;
  const result = {
    source_repository: repository,
    source_event: eventName,
    default_branch: typeof defaultBranch === "string" ? defaultBranch : "main",
    delivery_id: typeof deliveryId === "string" ? deliveryId.slice(0, 100) : "",
  };

  if (eventName === "push") {
    if (payload.ref !== `refs/heads/${defaultBranch}`) return null;
    result.ref = payload.ref;
    result.after = typeof payload.after === "string" && /^[0-9a-f]{40}$/.test(payload.after)
      ? payload.after
      : "";
  } else if (eventName === "pull_request") {
    if (payload.pull_request?.base?.ref !== defaultBranch) return null;
    const action = payload.action;
    if (!["opened", "reopened", "synchronize", "closed", "ready_for_review"].includes(action)) return null;
    result.action = action;
    result.number = Number.isSafeInteger(payload.pull_request?.number) ? payload.pull_request.number : 0;
    result.head_sha = typeof payload.pull_request?.head?.sha === "string" ? payload.pull_request.head.sha : "";
  } else if (eventName === "issues") {
    if (!["opened", "edited", "labeled", "unlabeled", "reopened", "closed"].includes(payload.action)) return null;
    result.action = payload.action;
    result.number = Number.isSafeInteger(payload.issue?.number) ? payload.issue.number : 0;
  } else if (eventName === "release") {
    if (!["published", "prereleased", "released"].includes(payload.action)) return null;
    result.action = payload.action;
  } else if (eventName === "workflow_run") {
    if (payload.action !== "completed" || payload.workflow_run?.head_branch !== defaultBranch) return null;
    result.action = payload.action;
    result.workflow_name = typeof payload.workflow?.name === "string" ? payload.workflow.name.slice(0, 120) : "";
    result.workflow_conclusion = typeof payload.workflow_run?.conclusion === "string"
      ? payload.workflow_run.conclusion
      : "unknown";
  }

  return result;
}

async function dispatchAudit(env, clientPayload) {
  const response = await fetch(
    "https://api.github.com/repos/RelictSNG/Humshri-Build/dispatches",
    {
      method: "POST",
      headers: {
        Authorization: `Bearer ${env.GITHUB_DISPATCH_TOKEN}`,
        Accept: "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "Content-Type": "application/json",
        "User-Agent": "Humshri-Repository-Guardian",
      },
      body: JSON.stringify({
        event_type: "repository_guardian_event",
        client_payload: clientPayload,
      }),
    },
  );

  if (response.status !== 204) {
    // Never log tokens or webhook bodies. The status code is sufficient for operations.
    throw new Error(`GitHub dispatch failed with HTTP ${response.status}`);
  }
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);

    if (request.method === "GET" && url.pathname === "/health") {
      return Response.json({ service: "humshri-repository-guardian", status: "ok" });
    }

    if (request.method !== "POST" || url.pathname !== "/github/webhook") {
      return new Response("Not found", { status: 404 });
    }

    const declaredLength = Number(request.headers.get("content-length") || "0");
    if (declaredLength > 2_000_000) {
      return new Response("Payload too large", { status: 413 });
    }

    const body = await request.arrayBuffer();
    if (body.byteLength > 2_000_000) {
      return new Response("Payload too large", { status: 413 });
    }

    const valid = await verifySignature(
      body,
      request.headers.get("x-hub-signature-256"),
      env.GITHUB_WEBHOOK_SECRET,
    );
    if (!valid) return new Response("Invalid signature", { status: 401 });

    const eventName = request.headers.get("x-github-event") || "";
    if (eventName === "ping") return new Response("pong", { status: 200 });
    if (!ALLOWED_EVENTS.has(eventName)) return Response.json({ accepted: true, ignored: true });

    let payload;
    try {
      payload = JSON.parse(new TextDecoder().decode(body));
    } catch {
      return new Response("Invalid JSON", { status: 400 });
    }

    const safePayload = safeEventPayload(
      eventName,
      payload,
      request.headers.get("x-github-delivery"),
    );
    if (!safePayload) return Response.json({ accepted: true, ignored: true });

    try {
      await dispatchAudit(env, safePayload);
    } catch (error) {
      return Response.json(
        { accepted: false, error: error instanceof Error ? error.message : "Dispatch failed" },
        { status: 502 },
      );
    }

    return Response.json({ accepted: true, dispatched: true }, { status: 202 });
  },

  async scheduled(_controller, env, context) {
    context.waitUntil(dispatchAudit(env, {
      source_repository: "scheduled-reconciliation",
      source_event: "scheduled_reconciliation",
      default_branch: "main",
      delivery_id: "",
    }));
  },
};
