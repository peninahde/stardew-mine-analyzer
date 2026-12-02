// Stardew Mine Analyzer page: upload → live log → results.

const $ = (id) => document.getElementById(id);
const views = { upload: $("view-upload"), progress: $("view-progress"), results: $("view-results") };
let jobId = null;
let result = null;

function show(name) {
  for (const [key, el] of Object.entries(views)) el.hidden = key !== name;
  window.scrollTo(0, 0);
}

function mmss(seconds) {
  const m = Math.floor(seconds / 60);
  const s = (seconds - m * 60).toFixed(1).padStart(4, "0");
  return `${String(m).padStart(2, "0")}:${s}`;
}

// ---------- 1. Upload ----------
const clipInput = $("clip");
const drop = $("drop");
clipInput.addEventListener("change", () => {
  $("drop-title").textContent = clipInput.files[0] ? clipInput.files[0].name : "Drop an iPad screen recording here";
});
drop.addEventListener("dragover", (e) => { e.preventDefault(); drop.classList.add("over"); });
drop.addEventListener("dragleave", () => drop.classList.remove("over"));
drop.addEventListener("drop", (e) => {
  e.preventDefault();
  drop.classList.remove("over");
  if (e.dataTransfer.files.length) {
    clipInput.files = e.dataTransfer.files;
    clipInput.dispatchEvent(new Event("change"));
  }
});

$("upload-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  $("form-error").textContent = "";
  const form = new FormData();
  if (clipInput.files[0]) form.append("clip", clipInput.files[0]);
  form.append("start", $("start").value);
  form.append("duration", $("duration").value);
  const button = e.submitter;
  button.disabled = true;
  button.textContent = "UPLOADING…";
  try {
    const response = await fetch("/api/jobs", { method: "POST", body: form });
    const body = await response.json();
    if (!response.ok) throw new Error(body.detail || "Upload failed.");
    jobId = body.id;
    $("meta").textContent = clipInput.files[0] ? clipInput.files[0].name : "";
    startProgress();
  } catch (error) {
    $("form-error").textContent = error.message;
  } finally {
    button.disabled = false;
    button.textContent = "ANALYZE RUN ▸";
  }
});

// ---------- 2. Live log ----------
function logLine(text) {
  const line = document.createElement("div");
  const time = document.createElement("span");
  time.className = "t-time";
  time.textContent = `[${new Date().toLocaleTimeString([], { hour12: false })}] `;
  const message = document.createElement("span");
  if (/^error/.test(text)) message.className = "t-err";
  else if (/health drop|hidden/.test(text)) message.className = "t-warn";
  else if (/ate or drank|pick-up/.test(text)) message.className = "t-ok";
  else if (/floor|done|saved/.test(text)) message.className = "t-ok";
  message.textContent = text;
  line.append(time, message);
  $("log").append(line);
  $("log").scrollTop = $("log").scrollHeight;
}

function startProgress() {
  $("log").textContent = "";
  $("progress-fill").style.width = "0%";
  $("progress-pct").textContent = "0%";
  $("progress-text").textContent = "Reading frames…";
  show("progress");
  logLine(`$ analyze ${$("meta").textContent}`);
  const events = new EventSource(`/api/jobs/${jobId}/events`);
  events.onmessage = async (message) => {
    const data = JSON.parse(message.data);
    if (data.line) logLine(data.line);
    if (data.progress !== undefined) {
      const pct = Math.round(data.progress * 100);
      $("progress-fill").style.width = `${pct}%`;
      $("progress-pct").textContent = `${pct}%`;
    }
    if (data.state) {
      events.close();
      if (data.state === "done") {
        $("progress-text").textContent = "Done";
        const response = await fetch(`/api/jobs/${jobId}`);
        result = (await response.json()).result;
        setTimeout(showResults, 600);
      } else {
        $("progress-text").textContent = "Failed";
      }
    }
  };
  events.onerror = () => {
    events.close();
    logLine("error: lost connection to the analyzer");
  };
}

// ---------- 3. Results ----------
function tile(label, value, note, cls = "") {
  return `<div class="tile"><span>${label}</span><strong class="${cls}">${value}</strong><small>${note}</small></div>`;
}

function showResults() {
  const s = result.summary;
  $("answer").textContent = s.answer;
  $("tiles").innerHTML =
    tile("Floors descended", s.floor_changes, `floor ${s.first_floor} → ${s.last_floor}`) +
    tile("Avg time per floor", s.avg_seconds_per_floor === null ? "—" : `${s.avg_seconds_per_floor}s`,
      s.complete_floors ? `${s.complete_floors} complete floor(s)` : "no complete floor in clip") +
    tile("Health lost", s.health_lost ? `−${s.health_lost}%` : "0%",
      s.most_health_lost_floor === null ? "no hits" : `${s.health_drops} hit(s) · worst on floor ${s.most_health_lost_floor}`, "neg-h") +
    tile("Energy used", s.energy_used ? `−${s.energy_used}%` : "0%", "of the energy bar", "neg-e") +
    tile("Items picked up", s.pickups, "pick-up pop-ups") +
    tile("Food/drink", s.meals,
      s.meals ? `+${s.health_gained}% health · +${s.energy_gained}% energy` : "nothing eaten");

  const video = $("video");
  $("video-error").textContent = "";
  video.onerror = () => {
    $("video-error").textContent =
      "This browser cannot play this video format (iPad recordings are HEVC). Try Safari or Chrome on a Mac. The stats and crops above are still correct.";
  };
  video.src = `/api/jobs/${jobId}/video`;
  buildTable();
  video.addEventListener("loadedmetadata", buildTimeline, { once: true });
  $("summary").innerHTML = "";
  const summary = $("summary");
  summary.append(`$ summary\n${s.answer}\n`);
  const csv = document.createElement("a");
  csv.href = `/api/jobs/${jobId}/files/results.csv`;
  csv.download = "results.csv";
  csv.textContent = "download results.csv";
  summary.append(csv);
  selectFloor(0, false);
  show("results");
}

function seek(time) {
  const video = $("video");
  video.currentTime = time;
  video.pause();
}

function buildTable() {
  const rows = $("rows");
  rows.innerHTML = "";
  result.floors.forEach((f, index) => {
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td>${f.floor}</td>
      <td><button type="button">▸ ${mmss(f.entered_at)}</button></td>
      <td>${f.seconds}s</td>
      <td class="${f.health_lost ? "neg-h" : "dim"}">${f.health_lost ? `−${f.health_lost}%` : "0%"}</td>
      <td class="${f.hits ? "" : "dim"}">${f.hits}</td>
      <td class="${f.energy_used ? "neg-e" : "dim"}">${f.energy_used ? `−${f.energy_used}%` : "0%"}</td>
      <td class="${f.pickups ? "" : "dim"}">${f.pickups}</td>
      <td class="${f.meals ? "" : "dim"}">${f.meals}</td>
      <td class="dim">${f.notes || "—"}</td>`;
    tr.querySelector("button").addEventListener("click", () => selectFloor(index, true));
    rows.append(tr);
  });
}

function setEvidence(title, evidence, lines) {
  $("evidence-title").textContent = title;
  const base = `/api/jobs/${jobId}/files/`;
  for (const [id, key] of [["crop-floor", "floor_crop"], ["crop-bars", "bars_crop"]]) {
    if (evidence[key]) $(id).src = base + evidence[key];
    else $(id).removeAttribute("src");
  }
  $("evidence-text").textContent = lines.join("\n");
}

function selectFloor(index, jump) {
  const f = result.floors[index];
  [...$("rows").children].forEach((tr, i) => tr.classList.toggle("selected", i === index));
  setEvidence(`WHAT THE PROGRAM SAW · ${mmss(f.evidence.time)}`, f.evidence, [
    `floor read ……… ${f.floor}`,
    `health bar ……… ${f.health_start ?? "?"}% → ${f.health_end ?? "?"}%`,
    `hits taken ……… ${f.hits} (−${f.health_lost}%)`,
    `energy bar ……… ${f.energy_start ?? "?"}% → ${f.energy_end ?? "?"}%`,
    `pick-ups ………… ${f.pickups} · food/drink ${f.meals}`,
  ]);
  if (jump) seek(f.entered_at);
}

function selectDrop(drop) {
  setEvidence(`HEALTH DROP · ${mmss(drop.time)}`, drop.evidence, [
    `floor ………………… ${drop.floor}`,
    `health bar ……… ${drop.before}% → ${drop.after}%`,
    `lost …………………… ${drop.amount}% of the bar`,
  ]);
  seek(drop.time);
}

function selectMeal(meal) {
  setEvidence(`ATE OR DRANK · ${mmss(meal.time)}`, meal.evidence, [
    `floor ………………… ${meal.floor}`,
    `health gained … +${meal.health_gain}%`,
    `energy gained … +${meal.energy_gain}%`,
  ]);
  seek(meal.time);
}

function buildTimeline() {
  const video = $("video");
  const timeline = $("timeline");
  const total = video.duration || result.video.duration;
  timeline.innerHTML = '<div class="played" id="played"></div>';
  const place = (time) => `${Math.min(100, (time / total) * 100)}%`;
  result.floors.forEach((f, index) => {
    const marker = document.createElement("button");
    marker.type = "button";
    marker.className = "tick";
    marker.style.left = place(f.entered_at);
    marker.title = `Floor ${f.floor} at ${mmss(f.entered_at)}`;
    marker.setAttribute("aria-label", marker.title);
    marker.addEventListener("click", (e) => { e.stopPropagation(); selectFloor(index, true); });
    timeline.append(marker);
  });
  result.health_drops.forEach((drop) => {
    const marker = document.createElement("button");
    marker.type = "button";
    marker.className = "dot";
    marker.style.left = place(drop.time);
    marker.title = `Health drop at ${mmss(drop.time)}`;
    marker.setAttribute("aria-label", marker.title);
    marker.addEventListener("click", (e) => { e.stopPropagation(); selectDrop(drop); });
    timeline.append(marker);
  });
  result.food_events.forEach((meal) => {
    const marker = document.createElement("button");
    marker.type = "button";
    marker.className = "meal";
    marker.style.left = place(meal.time);
    marker.title = `Ate or drank at ${mmss(meal.time)}`;
    marker.setAttribute("aria-label", marker.title);
    marker.addEventListener("click", (e) => { e.stopPropagation(); selectMeal(meal); });
    timeline.append(marker);
  });
  timeline.onclick = (e) => {
    const box = timeline.getBoundingClientRect();
    seek(((e.clientX - box.left) / box.width) * total);
  };
  video.ontimeupdate = () => { $("played").style.width = place(video.currentTime); };
}

for (const id of ["back-1", "back-2"]) {
  $(id).addEventListener("click", () => {
    // Stop and unload the clip, otherwise Safari keeps playing its audio in the background
    const video = $("video");
    video.pause();
    video.removeAttribute("src");
    video.load();
    $("upload-form").reset();
    $("drop-title").textContent = "Drop an iPad screen recording here";
    $("meta").textContent = "iPad layout";
    show("upload");
  });
}
