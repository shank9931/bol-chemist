/* Bol Chemist Counter UI. Vanilla JS, no build step. */
(() => {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const FOOD = { before_food: "Before food", after_food: "After food", with_food: "With food", unspecified: "As directed" };
  const SLOT = { morning: "M", afternoon: "A", evening: "E", night: "N" };
  let S = null;            // last server state
  let view = "slip";
  let lang = localGet("bol.lang", "en");
  let promptLang = localGet("bol.promptLang", "hi");

  function localGet(k, d) { try { return localStorage.getItem(k) || d; } catch { return d; } }
  function localSet(k, v) { try { localStorage.setItem(k, v); } catch { /* ignore */ } }

  async function api(path, body) {
    const res = await fetch(path, body === undefined ? {} : {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    });
    const data = await res.json().catch(() => ({ error: "Bad server response" }));
    if (data.session) render(data);
    if (data.error) showMsg(data.error, true);
    if (data.stt_error) showMsg(data.session.message, true);
    return data;
  }

  function showMsg(text, err) { const m = $("message"); m.textContent = text; m.classList.toggle("err", !!err); }

  // ------------------------------------------------------------------ render
  function render(state) {
    S = state;
    const ses = state.session;
    $("statePill").textContent = ses.state;
    $("statePill").className = "pill " + ses.state;
    $("engines").textContent = "Speech: " + state.engines.join(" → ");
    showMsg(ses.message, false);
    const hasStt = state.engines.length > 1;
    $("ptt").disabled = !hasStt;
    $("ptt").title = hasStt ? "" : "No speech engine configured. Set WISPRFLOW_API_KEY or pip install SpeechRecognition. Typed text and samples still work.";
    if (!hasStt) $("pttLabel").textContent = "Voice off";

    renderSamples(state.samples);
    renderStock(state.stockData);
    renderShortages(state.shortageFlags);
    renderLedger(state.dispensingLedger);
    renderReview(ses);
    renderOutput(ses);
    renderPrompts(state);
  }

  let samplesDone = false;
  function renderSamples(samples) {
    if (samplesDone) return;
    samplesDone = true;
    $("samples").innerHTML = samples.map((s, i) => `<button type="button" data-i="${i}">${esc(s)}</button>`).join("");
    $("samples").onclick = (e) => {
      const b = e.target.closest("button"); if (!b) return;
      api("/api/utterance", { text: samples[+b.dataset.i] });
    };
  }

  function renderStock(stock) {
    $("stockBody").innerHTML = Object.values(stock).map((d) => {
      const q = d.available_qty, cls = q === 0 ? "lvl-0" : q < 10 ? "lvl-low" : "";
      return `<tr><td><b>${esc(d.drug_name)}</b> ${esc(d.strength)}<div class="al">${esc(d.aliases.join(", "))}</div></td>
        <td class="num ${cls}">${q === 0 ? "OUT" : q}</td></tr>`;
    }).join("");
  }

  function renderShortages(flags) {
    $("shortCount").textContent = flags.length || "";
    $("shortList").innerHTML = flags.length ? flags.map((f) =>
      `<li><b>${esc(f.drug_name)} ${esc(f.strength)}</b> · ${esc(f.token)}<br>
        needed ${f.required_qty}, gave ${f.dispensed_qty}, <b style="color:var(--danger)">short ${f.shortfall_qty}</b>
        <span class="muted">(${f.reason === "out_of_stock" ? "out of stock" : "partial"})</span></li>`).join("")
      : `<li class="muted">No shortages flagged.</li>`;
  }

  function renderLedger(ledger) {
    $("ledgerList").innerHTML = ledger.length ? ledger.map((r) =>
      `<li><b>${esc(r.token)}</b> <span class="muted">${esc(r.confirmed_at_iso.replace("T", " ").slice(0, 19))}</span><br>
        ${r.items.map((i) => `${esc(i.drug_name)} ${i.dispensed_qty}/${i.required_qty}`).join(" · ")}<br>
        <a href="/slip/${r.id}?lang=${lang}" target="_blank" rel="noopener">slip</a> ·
        <a href="/intermediary/${r.id}?lang=${lang}" target="_blank" rel="noopener">counter view</a></li>`).join("")
      : `<li class="muted">Nothing dispensed yet.</li>`;
  }

  function renderReview(ses) {
    const p = ses.parsed;
    // While listening for the next token, don't resurface the one that was just committed.
    const show = p && (ses.state === "REVIEW_READOUT"
      || ((ses.state === "LISTENING" || ses.state === "PARSING") && !ses.last_record_id));
    $("reviewCard").classList.toggle("hidden", !show);
    if (!show) return;
    $("tokenLabel").textContent = p.token + (p.token_assumed ? " (assumed)" : "");
    $("transcript").textContent = "“" + p.transcript + "”";
    $("readout").textContent = ses.readout;
    $("notes").innerHTML = p.notes.map((n) => `<li>${esc(n)}</li>`).join("");

    $("itemsBody").innerHTML = p.items.map((it, i) => {
      const flagged = it.confidence < 0.8 || it.required_qty === null;
      const num = (k, v) => flagged
        ? `<input type="number" min="0" step="${k === "dose_units" ? "0.5" : "1"}" data-i="${i}" data-k="${k}" value="${v ?? ""}">`
        : esc(v);
      const food = flagged
        ? `<select data-i="${i}" data-k="food_relation">${Object.keys(FOOD).map((k) =>
            `<option value="${k}" ${k === it.food_relation ? "selected" : ""}>${FOOD[k]}</option>`).join("")}</select>`
        : esc(FOOD[it.food_relation]);
      return `<tr class="${flagged ? "flag" : ""} ${it.shortfall_qty ? "short" : ""}">
        <td><b>${esc(it.drug_name)}</b> ${esc(it.strength)}
          ${it.issues.length ? `<div class="issues">${it.issues.map(esc).join("<br>")}</div>` : ""}</td>
        <td>${num("dose_units", it.dose_units)}</td><td>${num("frequency_per_day", it.frequency_per_day)}</td>
        <td>${num("days", it.days)}</td>
        <td>${it.timing_slots.map((s) => SLOT[s]).join("-") || "—"}</td><td>${food}</td>
        <td class="num">${it.required_qty ?? "?"}</td><td class="num">${it.available_qty}</td>
        <td class="num short">${it.shortfall_qty ?? "?"}</td>
        <td class="conf ${it.confidence < 0.8 ? "low" : ""}">${Math.round(it.confidence * 100)}%</td>
        <td>${flagged ? `<button class="small" data-fix="${i}">Save</button>` : ""}
            <button class="small ghost" data-rm="${i}" title="Remove item">✕</button></td></tr>`;
    }).join("");

    const canCommit = ses.can_commit;
    $("confirmBtn").disabled = !canCommit;
    $("confirmBtn").title = canCommit ? "" : "Resolve flagged items first";
    const shortItems = p.items.filter((it) => it.shortfall_qty);
    const giveItems = shortItems.length ? shortItems : p.items;
    $("giveDrug").innerHTML = giveItems.map((it) => `<option value="${esc(it.stock_id)}">${esc(it.drug_name)}</option>`).join("");
    $("giveQtyWrap").classList.toggle("hidden", !p.items.length);
    $("giveQtyBtn").disabled = !canCommit;
  }

  $("itemsBody").addEventListener("click", (e) => {
    const fix = e.target.closest("[data-fix]");
    if (fix) {
      const i = +fix.dataset.fix, fields = {};
      document.querySelectorAll(`#itemsBody [data-i="${i}"]`).forEach((el) => { fields[el.dataset.k] = el.value; });
      api("/api/resolve", { index: i, fields });
    }
    const rm = e.target.closest("[data-rm]");
    if (rm) api("/api/remove_item", { index: +rm.dataset.rm });
  });

  function renderOutput(ses) {
    const show = ses.state === "COMMITTED" && ses.last_record_id;
    $("outputCard").classList.toggle("hidden", !show);
    if (!show) { $("outFrame").removeAttribute("src"); return; }
    const rec = S.dispensingLedger.find((r) => r.id === ses.last_record_id);
    $("outToken").textContent = rec ? rec.token : "";
    const src = `/${view}/${ses.last_record_id}?lang=${lang}`;
    if ($("outFrame").getAttribute("src") !== src) $("outFrame").setAttribute("src", src);
  }

  let promptsDone = false;
  function renderPrompts(state) {
    const opts = Object.entries(state.languages).map(([k, v]) => `<option value="${k}">${esc(v)}</option>`).join("");
    if (!promptsDone) {
      promptsDone = true;
      $("langSel").innerHTML = opts; $("langSel").value = lang;
      $("promptLang").innerHTML = opts; $("promptLang").value = promptLang;
      $("prompts").innerHTML = Object.entries(state.counterPrompts).map(([id, p]) =>
        `<button type="button" data-p="${id}"><span class="ic">${p.icon}</span><b>${esc(p.use)}</b><span class="t">${esc(p.en)}</span></button>`).join("");
    }
  }

  $("prompts").addEventListener("click", (e) => {
    const b = e.target.closest("[data-p]"); if (!b) return;
    window.open(`/prompt/${b.dataset.p}?lang=${promptLang}`, "bolCounterCard");
  });
  $("promptLang").onchange = (e) => { promptLang = e.target.value; localSet("bol.promptLang", promptLang); };
  $("langSel").onchange = (e) => { lang = e.target.value; localSet("bol.lang", lang); render(S); };
  document.querySelectorAll(".tab").forEach((t) => t.addEventListener("click", () => {
    view = t.dataset.view;
    document.querySelectorAll(".tab").forEach((x) => x.classList.toggle("active", x === t));
    render(S);
  }));
  $("printBtn").onclick = () => {
    const w = window.open(`/slip/${S.session.last_record_id}?lang=${lang}`, "_blank");
    if (w) w.addEventListener("load", () => w.print());
  };
  $("fullBtn").onclick = () => window.open(`/${view}/${S.session.last_record_id}?lang=${lang}`, "_blank");

  // ------------------------------------------------------------------ actions
  $("textForm").addEventListener("submit", (e) => {
    e.preventDefault();
    const t = $("textInput").value.trim(); if (!t) return;
    api("/api/utterance", { text: t }).then((d) => { if (!d.error) $("textInput").value = ""; });
  });
  $("confirmBtn").onclick = () => api("/api/confirm", { mode: "available" });
  $("giveQtyBtn").onclick = () => api("/api/confirm", { mode: "qty", qty: $("giveQty").value, stock_id: $("giveDrug").value });
  $("respeakBtn").onclick = () => api("/api/respeak", {}).then(() => {
    if (S && S.session.last_transcript) $("textInput").value = S.session.last_transcript;
  });
  $("clearBtn").onclick = () => api("/api/clear", {});
  $("resetDemo").onclick = () => { if (confirm("Reseed stock and wipe the ledger and shortage flags?")) api("/api/reset_demo", {}); };
  $("readBack").onclick = () => {
    const text = S.session.readout; if (!text) return;
    if (S.server_tts) return api("/api/readback", {});
    if ("speechSynthesis" in window) {
      const u = new SpeechSynthesisUtterance(text); u.lang = "en-IN"; speechSynthesis.cancel(); speechSynthesis.speak(u);
    }
  };

  // ------------------------------------------------------------------ push-to-talk
  // Records only while held. Audio is downsampled to 16 kHz mono WAV in memory,
  // posted once, and never stored.
  const rec = { ctx: null, stream: null, node: null, chunks: [], rate: 48000, active: false };

  async function pttDown() {
    if (rec.active || $("ptt").disabled) return;
    rec.active = true;
    $("ptt").classList.add("live"); $("ptt").setAttribute("aria-pressed", "true"); $("pttLabel").textContent = "Listening…";
    try {
      rec.stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true } });
      if (!rec.active) return stopTracks(); // released before mic opened
      await api("/api/ptt/start", {});
      rec.ctx = new (window.AudioContext || window.webkitAudioContext)();
      rec.rate = rec.ctx.sampleRate;
      const src = rec.ctx.createMediaStreamSource(rec.stream);
      rec.node = rec.ctx.createScriptProcessor(4096, 1, 1);
      rec.chunks = [];
      rec.node.onaudioprocess = (ev) => { if (rec.active) rec.chunks.push(new Float32Array(ev.inputBuffer.getChannelData(0))); };
      src.connect(rec.node); rec.node.connect(rec.ctx.destination);
    } catch (err) {
      rec.active = false; resetPtt(); stopTracks();
      showMsg("Microphone unavailable (" + err.message + "). Type the prescription or tap a sample.", true);
      api("/api/ptt/cancel", {});
    }
  }

  async function pttUp() {
    if (!rec.active) return;
    rec.active = false;
    resetPtt();
    const chunks = rec.chunks; rec.chunks = [];
    const rate = rec.rate;
    stopTracks();
    const samples = chunks.reduce((n, c) => n + c.length, 0);
    if (samples < rate * 0.3) { showMsg("Too short. Hold the button while speaking.", true); return api("/api/ptt/cancel", {}); }
    showMsg("Transcribing…");
    const wav = encodeWav(downsample(chunks, rate, 16000), 16000);
    await api("/api/ptt/stop", { audio_wav_b64: wav });
  }

  function resetPtt() {
    $("ptt").classList.remove("live"); $("ptt").setAttribute("aria-pressed", "false"); $("pttLabel").textContent = "Hold to talk";
  }
  function stopTracks() {
    try { rec.node && rec.node.disconnect(); } catch { /* ignore */ }
    try { rec.ctx && rec.ctx.close(); } catch { /* ignore */ }
    if (rec.stream) rec.stream.getTracks().forEach((t) => t.stop());
    rec.node = rec.ctx = rec.stream = null;
  }

  function downsample(chunks, inRate, outRate) {
    const len = chunks.reduce((n, c) => n + c.length, 0);
    const all = new Float32Array(len); let o = 0;
    for (const c of chunks) { all.set(c, o); o += c.length; }
    if (inRate === outRate) return all;
    const ratio = inRate / outRate, outLen = Math.floor(len / ratio), out = new Float32Array(outLen);
    for (let i = 0; i < outLen; i++) {
      const start = Math.floor(i * ratio), end = Math.min(len, Math.floor((i + 1) * ratio));
      let sum = 0; for (let j = start; j < end; j++) sum += all[j];
      out[i] = sum / Math.max(1, end - start);
    }
    return out;
  }

  function encodeWav(samples, rate) {
    const buf = new ArrayBuffer(44 + samples.length * 2), v = new DataView(buf);
    const w = (o, s) => { for (let i = 0; i < s.length; i++) v.setUint8(o + i, s.charCodeAt(i)); };
    w(0, "RIFF"); v.setUint32(4, 36 + samples.length * 2, true); w(8, "WAVE"); w(12, "fmt ");
    v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true); v.setUint32(24, rate, true);
    v.setUint32(28, rate * 2, true); v.setUint16(32, 2, true); v.setUint16(34, 16, true); w(36, "data");
    v.setUint32(40, samples.length * 2, true);
    for (let i = 0; i < samples.length; i++) {
      const s = Math.max(-1, Math.min(1, samples[i])); v.setInt16(44 + i * 2, s < 0 ? s * 0x8000 : s * 0x7fff, true);
    }
    const bytes = new Uint8Array(buf); let bin = "";
    for (let i = 0; i < bytes.length; i += 0x8000) bin += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));
    return btoa(bin);
  }

  const ptt = $("ptt");
  ptt.addEventListener("pointerdown", (e) => { e.preventDefault(); ptt.setPointerCapture(e.pointerId); pttDown(); });
  ptt.addEventListener("pointerup", pttUp);
  ptt.addEventListener("pointercancel", pttUp);
  ptt.addEventListener("lostpointercapture", pttUp);
  const typing = () => ["INPUT", "SELECT", "TEXTAREA"].includes(document.activeElement?.tagName);
  window.addEventListener("keydown", (e) => { if (e.code === "Space" && !e.repeat && !typing()) { e.preventDefault(); pttDown(); } });
  window.addEventListener("keyup", (e) => { if (e.code === "Space" && !typing()) { e.preventDefault(); pttUp(); } });
  window.addEventListener("blur", pttUp);

  api("/api/state");
})();
