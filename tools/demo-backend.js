// A pretend agent-sync backend for the online demo: made-up chats, nothing leaves the page.
(() => {
  const now = Date.now(), ago = (min) => new Date(now - min * 60000).toISOString();
  const uid = () => crypto.randomUUID ? crypto.randomUUID() : String(Math.random()).slice(2);
  const hhmm = (d = new Date()) => d.toTimeString().slice(0, 5);
  // folder, title, started in, last message in, minutes ago, in Claude sidebar, in Codex sidebar, waiting to sync
  const rows = [
    ["billing-api", "Retry failed Stripe webhooks", "claude", "claude", 1, true, true, true],
    ["billing-api", "Move invoices to Postgres", "codex", "claude", 64, true, true],
    ["billing-api", "Rate-limit the public endpoints", "codex", "codex", 1500, false, true],
    ["billing-api", "Add idempotency keys to payments", "claude", "codex", 4400, true, false],
    ["weather-app", "Add an hourly forecast chart", "codex", "claude", 6, true, true],
    ["weather-app", "Fix the location permission prompt", "codex", "codex", 38, true, true],
    ["weather-app", "Cache API responses for offline use", "claude", "claude", 140, true, true],
    ["weather-app", "Animate the radar map", "codex", "codex", 2900, false, true],
    ["mobile-app", "Crash when resuming on Android 14", "codex", "claude", 180, true, true],
    ["mobile-app", "Notification settings screen", "codex", "codex", 4300, false, true],
    ["mobile-app", "Deep links from email campaigns", "claude", "claude", 7300, true, true],
    ["docs-site", "Rewrite the getting started guide", "claude", "codex", 300, true, true],
    ["docs-site", "Dark mode for code blocks", "codex", "codex", 2950, true, true],
    ["docs-site", "Search with keyboard shortcuts", "codex", "claude", 10100, false, true],
    ["data-pipeline", "Backfill events from last quarter", "codex", "codex", 900, true, true],
    ["data-pipeline", "Speed up the nightly export", "claude", "claude", 5800, true, false, true],
  ];
  const items = rows.map(([folder, title, started, lastIn, min, desk, cside, waiting]) => ({
    id: uid(), path: "", title, source: started === "codex" ? "Codex" : "Claude", origin: started, startedIn: started,
    lastIn, status: waiting ? "pending" : "synced", cwd: "/Users/you/code/" + folder, folder, last: ago(min),
    codexId: uid(), inCodex: true, inClaude: true, inDesktop: desk, desktopId: desk ? uid() : null,
    inCodexSidebar: cside, continued: false, codexReplied: false,
  }));
  const event = (text, kind, min = 0) => ({ day: new Date(now - min * 60000).toISOString().slice(0, 10), time: hhmm(new Date(now - min * 60000)), text, kind });
  const state = { items, appName: "agent-sync", lastSync: hhmm(), generatedAt: now / 1000, events: [
    event("Updated 2 chats from Codex in Claude", "claude", 1),
    event("Sent 1 chat to Codex", "codex", 6),
    event("Added “Fix the location permission prompt” to the Claude sidebar", "claude", 38),
    event("Gave Codex an up-to-date copy of “Move invoices to Postgres”; the old one is archived", "codex", 64),
  ] };
  const jobs = [];
  const byId = (id) => items.find((i) => i.id === id);
  function startJob(kind, ids) {
    const job = { id: uid(), kind, status: "running", done: 0, total: ids.length || 1, lines: [], ids, started: Date.now() };
    jobs.unshift(job);
    return job;
  }
  function advance() {
    for (const j of jobs) {
      if (j.status !== "running" || Date.now() - j.started < 700 * (j.done + 1)) continue;
      if (j.kind === "sync") {
        const waiting = items.filter((i) => i.status === "pending");
        waiting.forEach((i) => (i.status = "synced"));
        j.lines.push(waiting.length ? `Sent ${waiting.length} chat${waiting.length > 1 ? "s" : ""} to Codex` : "Everything was already in sync");
        state.events.unshift(event(waiting.length ? `Sent ${waiting.length} chat${waiting.length > 1 ? "s" : ""} to Codex` : "Checked both apps: nothing new", "codex"));
        state.lastSync = hhmm(); j.done = 1; j.status = "done";
        continue;
      }
      const i = byId(j.ids[j.done]);
      if (i && j.kind === "to-desktop") { i.inDesktop = true; i.desktopId = uid(); j.lines.push("added to Claude sidebar: " + i.id); state.events.unshift(event(`Added “${i.title}” to the Claude sidebar`, "claude")); }
      if (i && j.kind === "to-codex") { i.inCodexSidebar = true; j.lines.push(`Restored “${i.title}” in Codex`); state.events.unshift(event(`Added “${i.title}” to the Codex sidebar`, "codex")); }
      j.done += 1;
      if (j.done >= j.total) j.status = "done";
    }
  }
  const reply = (data) => Promise.resolve({ ok: true, status: 200, statusText: "OK", json: () => Promise.resolve(JSON.parse(JSON.stringify(data))) });
  const fail = (message) => Promise.resolve({ ok: false, status: 400, statusText: message, json: () => Promise.resolve({ error: message }) });
  window.fetch = (path, opt = {}) => {
    path = String(path);
    const body = opt.body ? JSON.parse(opt.body) : {};
    advance();
    if (path.includes("/api/state")) return reply(state);
    if (path.includes("/api/jobs")) return reply({ jobs });
    if (path.includes("/api/sync")) return reply(startJob("sync", []));
    if (path.includes("/api/to-desktop")) return reply(startJob("to-desktop", body.ids || []));
    if (path.includes("/api/to-codex")) return reply(startJob("to-codex", body.ids || []));
    if (path.includes("/api/open")) return fail(`In the real dashboard, this opens the chat in ${body.target === "claude" ? "Claude" : "Codex"}.`);
    return fail("Not available in the demo");
  };
})();
