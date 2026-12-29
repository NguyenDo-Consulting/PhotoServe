const DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
const DAY_MINUTES = 1440;
const MIN_AWAKE = 60; // Keeps the two handles from sitting on top of each other
const $ = (id) => document.getElementById(id);
let rows = [];

// Slider values are minutes after midnight.
function formatTime(value) {
  if (value % DAY_MINUTES === 0) return "Midnight";
  const hour = Math.floor(value / 60);
  return `${hour % 12 || 12}:${String(value % 60).padStart(2, "0")} ${hour < 12 ? "AM" : "PM"}`;
}

function describe(enabled, start, end) {
  if (!enabled) return "Asleep all day";
  if (start === 0 && end === DAY_MINUTES) return "Awake all day";
  return `${formatTime(start)} to ${formatTime(end)}`;
}

function addDay(day, index) {
  const row = $("day-template").content.cloneNode(true).firstElementChild;
  const [enabled, start, end] = ["enabled", "start", "end"].map((c) => row.querySelector(`.${c}`));

  const update = () => {
    const [from, to] = [Number(start.value), Number(end.value)];
    row.querySelector(".times").textContent = describe(enabled.checked, from, to);
    start.setAttribute("aria-valuetext", formatTime(from));
    end.setAttribute("aria-valuetext", formatTime(to));
    start.disabled = end.disabled = !enabled.checked;
    row.classList.toggle("off", !enabled.checked);
    const fill = row.querySelector(".fill");
    fill.style.left = `${(start.value / DAY_MINUTES) * 100}%`;
    fill.style.right = `${100 - (end.value / DAY_MINUTES) * 100}%`;
  };

  row.querySelector(".name").textContent = DAYS[index];
  start.setAttribute("aria-label", `${DAYS[index]} wake time`);
  end.setAttribute("aria-label", `${DAYS[index]} bedtime`);
  enabled.checked = day.enabled;
  start.value = day.start;
  end.value = day.end;

  start.addEventListener("input", () => {
    start.value = Math.min(start.value, end.value - MIN_AWAKE);
  });
  end.addEventListener("input", () => {
    end.value = Math.max(end.value, Number(start.value) + MIN_AWAKE);
  });
  row.addEventListener("input", () => {
    update();
    showMessage("Unsaved changes");
  });

  update();
  $("days").append(row);
  rows.push({ enabled, start, end });
}

function showMessage(text, isError = false) {
  $("message").textContent = text;
  $("message").classList.toggle("bad", isError);
}

async function request(options) {
  const res = await fetch("/api/settings", options);
  const body = await res.json();
  if (!res.ok) throw new Error(body.error || `HTTP ${res.status}`);
  return body;
}

async function load() {
  try {
    const settings = await request();
    settings.wake.forEach(addDay);
    $("save").disabled = false;
    showMessage("");
  } catch (err) {
    showMessage(`Couldn't load settings: ${err.message}`, true);
  }
}

$("form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const wake = rows.map((r) => ({
    enabled: r.enabled.checked,
    start: Number(r.start.value),
    end: Number(r.end.value),
  }));
  $("save").disabled = true;
  showMessage("Saving...");
  try {
    await request({
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ wake }),
    });
    showMessage("Saved");
  } catch (err) {
    showMessage(`Couldn't save: ${err.message}`, true);
  }
  $("save").disabled = false;
});

load();
