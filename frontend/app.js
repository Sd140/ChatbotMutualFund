// HDFC MF FAQ Assistant — chat client.
// All server text is rendered with textContent (never innerHTML) to avoid XSS.
(() => {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const chat = $("chat");
  const welcome = $("welcome");
  const messages = $("messages");
  const examples = $("examples");
  const form = $("ask-form");
  const input = $("question");
  const sendBtn = $("send");
  const newChatBtn = $("new-chat");
  const warning = $("input-warning");

  const SVG_NS = "http://www.w3.org/2000/svg";
  const ICONS = {
    logo: ["M8 21l5-5 4 3 7-8"],
    arrow: ["M5 12h14", "M13 6l6 6-6 6"],
    link: ["M10 14a4 4 0 0 0 5.66 0l3-3a4 4 0 0 0-5.66-5.66l-1 1", "M14 10a4 4 0 0 0-5.66 0l-3 3a4 4 0 0 0 5.66 5.66l1-1"],
    shield: ["M12 3l7 3v5c0 4.5-3 8.3-7 10-4-1.7-7-5.5-7-10V6l7-3z"],
    info: ["M12 11v5", "M12 8h.01", "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z"],
    chart: ["M4 19h16", "M7 15v-4", "M12 15V7", "M17 15v-6"],
    lock: ["M7 11V8a5 5 0 0 1 10 0v3", "M5 11h14v10H5z"],
    search: ["M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14z", "M20 20l-4-4"],
  };

  // Mirrors src/phase5_generation/guardrails.py. The server check is authoritative.
  const PII_PATTERNS = [
    ["PAN", /\b[A-Z]{5}[0-9]{4}[A-Z]\b/i],
    ["Aadhaar", /\b\d{4}[\s-]?\d{4}[\s-]?\d{4}\b/],
    ["phone number", /(?:\+91[\s-]?|\b0)?\b[6-9]\d{4}[\s-]?\d{5}\b/],
    ["email", /\b[\w.+-]+@[\w-]+\.[\w.-]+\b/],
    ["OTP", /\b(?:otp|one[\s-]?time[\s-]?password|verification code)\b\D{0,15}\d{4,8}\b/i],
    ["account number", /\b\d{9,18}\b/],
  ];

  const CALLOUTS = {
    refusal: { label: "Not investment advice", icon: "shield", cls: "" },
    performance: { label: "Performance", icon: "chart", cls: "" },
    no_info: { label: "Not in sources", icon: "search", cls: "" },
    clarify: { label: "Need more detail", icon: "info", cls: "" },
    pii_blocked: { label: "Privacy", icon: "lock", cls: "callout--privacy" },
  };

  let sourceNames = {};
  let busy = false;

  // ---------- helpers ----------
  function icon(name) {
    const svg = document.createElementNS(SVG_NS, "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("aria-hidden", "true");
    for (const d of ICONS[name] || []) {
      const p = document.createElementNS(SVG_NS, "path");
      p.setAttribute("d", d);
      svg.appendChild(p);
    }
    return svg;
  }

  function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text != null) node.textContent = text;
    return node;
  }

  function scrollToBottom() {
    requestAnimationFrame(() => { chat.scrollTop = chat.scrollHeight; });
  }

  function findPii(text) {
    return PII_PATTERNS.filter(([, re]) => re.test(text)).map(([name]) => name);
  }

  function showWarning(text) {
    warning.textContent = text;
    warning.hidden = !text;
  }

  function autoGrow() {
    input.style.height = "auto";
    input.style.height = Math.min(input.scrollHeight, 160) + "px";
  }

  function updateSendState() {
    sendBtn.disabled = busy || input.value.trim().length === 0;
  }

  function setStarted(started) {
    welcome.hidden = started;
    newChatBtn.hidden = !started;
  }

  function sourceLabel(url) {
    if (sourceNames[url]) return sourceNames[url];
    try { return new URL(url).hostname; } catch { return url; }
  }

  // ---------- rendering ----------
  function addUserMessage(text) {
    const row = el("div", "msg msg--user");
    row.appendChild(el("div", "bubble", text));
    messages.appendChild(row);
    scrollToBottom();
  }

  function addBotShell() {
    const row = el("div", "msg msg--bot");
    const avatar = el("div", "avatar");
    avatar.appendChild(icon("logo"));
    const content = el("div", "content");
    const typing = el("div", "typing");
    typing.setAttribute("aria-label", "Assistant is typing");
    typing.append(el("span"), el("span"), el("span"));
    content.appendChild(typing);
    row.append(avatar, content);
    messages.appendChild(row);
    scrollToBottom();
    return content;
  }

  function renderAnswer(content, data) {
    content.textContent = "";
    const callout = CALLOUTS[data.type];

    if (callout) {
      const box = el("div", `callout ${callout.cls}`.trim());
      const ic = el("div", "callout__icon");
      ic.appendChild(icon(callout.icon));
      const body = el("div");
      body.append(el("div", "callout__label", callout.label), el("p", "answer", data.answer));
      box.append(ic, body);
      content.appendChild(box);
    } else {
      content.appendChild(el("p", "answer", data.answer));
    }

    if (data.source_url || data.last_updated) {
      const meta = el("div", "meta");
      if (data.source_url) {
        const a = el("a", "source");
        a.href = data.source_url;
        a.target = "_blank";
        a.rel = "noopener noreferrer";
        a.title = data.source_url;
        a.appendChild(icon("link"));
        a.append(el("span", "source__label", "Source:"), el("span", "source__name", sourceLabel(data.source_url)));
        meta.appendChild(a);
      }
      if (data.last_updated) meta.appendChild(el("span", "updated", data.last_updated));
      content.appendChild(meta);
    }
    scrollToBottom();
  }

  function renderError(content, text) {
    content.textContent = "";
    content.appendChild(el("p", "answer error-text", text));
  }

  // ---------- actions ----------
  async function ask(question) {
    const q = question.trim();
    if (!q || busy) return;

    const pii = findPii(q);
    if (pii.length) {
      showWarning(`Please remove personal details (${pii.join(", ")}) before sending. ` +
                  "This assistant never needs your PAN, Aadhaar, account numbers, OTPs, email or phone.");
      return;
    }
    showWarning("");

    busy = true;
    setStarted(true);
    input.value = "";
    autoGrow();
    updateSendState();
    addUserMessage(q);
    const content = addBotShell();

    try {
      const res = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question: q }),
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      renderAnswer(content, await res.json());
    } catch (err) {
      renderError(content, "Sorry, something went wrong. Please try again.");
      console.error(err);
    } finally {
      busy = false;
      updateSendState();
      input.focus();
    }
  }

  function renderExamples(list) {
    examples.textContent = "";
    for (const q of list) {
      const btn = el("button", "example");
      btn.type = "button";
      btn.setAttribute("role", "listitem");
      const cta = el("span", "example__cta", "Ask");
      cta.appendChild(icon("arrow"));
      btn.append(el("span", "example__q", q), cta);
      btn.addEventListener("click", () => ask(q));
      examples.appendChild(btn);
    }
  }

  function newChat() {
    if (busy) return;
    messages.textContent = "";
    showWarning("");
    setStarted(false);
    input.focus();
  }

  async function loadMeta() {
    const fallback = [
      "What is the expense ratio of HDFC Large Cap Fund?",
      "What is the lock-in period of HDFC ELSS Tax Saver Fund?",
      "What is the minimum SIP amount for HDFC Mid Cap Fund?",
    ];
    try {
      const res = await fetch("/api/meta");
      const meta = await res.json();
      sourceNames = Object.fromEntries((meta.sources || []).map((s) => [s.url, s.name]));
      if (meta.max_question_length) input.maxLength = meta.max_question_length;
      renderExamples(meta.examples?.length ? meta.examples : fallback);
    } catch {
      renderExamples(fallback);
    }
  }

  // ---------- events ----------
  form.addEventListener("submit", (e) => { e.preventDefault(); ask(input.value); });
  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
      e.preventDefault();
      ask(input.value);
    }
  });
  input.addEventListener("input", () => {
    autoGrow();
    updateSendState();
    if (!warning.hidden && findPii(input.value).length === 0) showWarning("");
  });
  newChatBtn.addEventListener("click", newChat);

  loadMeta();
  input.focus();
})();
