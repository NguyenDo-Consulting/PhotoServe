const REFRESH_MS = 15000;
const PREPARING_REFRESH_MS = 1000;
const $ = (id) => document.getElementById(id);
let status = {};
let timer;

function renderPhoto(name, id, path) {
  const box = $(name);
  box.hidden = !id;
  $(`${name}-empty`).hidden = Boolean(id);
  // Only reload the picture when it has changed.
  if (!id || box.dataset.id === id) return;
  box.dataset.id = id;
  const query = `?id=${encodeURIComponent(id)}`;
  box.querySelector("img").src = `/preview.jpg${query}`;
  box.querySelector("a").href = `/original${query}`;
  box.querySelector(".path").textContent = path;
}

function renderLike(name, enabled, liked) {
  const button = $(`${name}-like`);
  button.disabled = !enabled;
  button.title = liked ? "Unlike" : "Like";
  button.setAttribute("aria-pressed", liked);
}

function showMessage(section, text, isError = false) {
  $(`${section}-message`).textContent = text;
  $(`${section}-message`).classList.toggle("bad", isError);
}

function nextMessage() {
  if (status.preparing) return "Getting another photo...";
  if (status.next_error) return status.next_error;
  if (status.show_next) return "Will show the next time the frame checks in, usually within a minute or two.";
  return "Will show at the next scheduled change.";
}

function render(newStatus) {
  status = newStatus;
  $("device").textContent = `(${status.device_id})`;
  $("battery").textContent = status.battery !== null ? `${status.battery}%` : "Waiting for heartbeat...";
  $("wifi").textContent = status.wifi_rssi !== null ? `${status.wifi_rssi} dBm` : "—";
  $("last-image").textContent = status.last_image_change;
  $("last-heartbeat").textContent = status.last_heartbeat;
  $("sleeping").hidden = !status.sleeping_until;
  $("sleeping").textContent = `Sleeping until ${status.sleeping_until}`;

  renderPhoto("current", status.image_id, status.original_path);
  $("location").hidden = !status.location;
  if (status.location) {
    $("map-link").textContent = status.place || status.location.join(", ");
    $("map-link").href = `https://www.google.com/maps/search/?api=1&query=${status.location.join("%2C")}`;
  }
  renderPhoto("next", status.next_id, status.next_path);
  renderLike("current", status.image_id, status.image_liked);
  renderLike("next", status.next_id && !status.preparing, status.next_liked);
  showMessage("current", "");
  $("next").classList.toggle("loading", status.preparing);
  $("next-empty").textContent = status.preparing ? "Preparing a photo..." : "No photo ready";
  $("another").disabled = status.preparing;
  $("show").disabled = status.preparing || !status.next_id;
  $("show").textContent = status.show_next ? "Cancel" : "Show this one";
  showMessage("next", nextMessage(), Boolean(status.next_error) && !status.preparing);
}

async function request(url, options) {
  const res = await fetch(url, options);
  const body = await res.json();
  if (!res.ok) throw new Error(body.error || `HTTP ${res.status}`);
  return body;
}

async function refresh() {
  clearTimeout(timer);
  try {
    render(await request("/api/status"));
    $("error").hidden = true;
  } catch (err) {
    console.error(err);
    $("error").hidden = false;
  }
  clearTimeout(timer);
  timer = setTimeout(refresh, status.preparing ? PREPARING_REFRESH_MS : REFRESH_MS);
}

// Send an action, then show any problem under the photo it was about.
async function act(url, data = {}, section = "next") {
  document.querySelectorAll(".photos button").forEach((b) => { b.disabled = true; });
  let problem = "";
  try {
    await request(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data),
    });
  } catch (err) {
    problem = err.message;
  }
  await refresh();
  if (problem) showMessage(section, problem, true);
}

$("another").addEventListener("click", () => act("/api/next/another"));
$("show").addEventListener("click", () => {
  if (status.show_next) act("/api/next/cancel");
  else act("/api/next/show", { id: status.next_id });
});
$("current-like").addEventListener("click", () => {
  act("/api/like", { id: status.image_id, liked: !status.image_liked }, "current");
});
$("next-like").addEventListener("click", () => {
  act("/api/like", { id: status.next_id, liked: !status.next_liked });
});

// Phones pause apps in the background, so update as soon as this one is reopened.
document.addEventListener("visibilitychange", () => {
  if (!document.hidden) refresh();
});

refresh();
