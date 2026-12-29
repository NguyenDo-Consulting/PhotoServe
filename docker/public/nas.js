const $ = (id) => document.getElementById(id);
let hasPassword = false;
let peeking = false;
let peekedSaved = false; // The field is showing the saved password, not a typed one

function showMessage(text, isError = false) {
  $("message").textContent = text;
  $("message").classList.toggle("bad", isError);
}

async function request(url, method, data) {
  const res = await fetch(url, method && {
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
  const body = await res.json();
  if (!res.ok) throw new Error(body.error || `HTTP ${res.status}`);
  return body;
}

function setBusy(busy) {
  for (const field of $("form").elements) field.disabled = busy;
}

function readForm() {
  return {
    host: $("host").value,
    share: $("share").value,
    user: $("user").value,
    password: $("password").value,
    folders: $("folders").value.split("\n").filter((f) => f.trim()),
  };
}

function fill(nas) {
  for (const name of ["host", "share", "user"]) $(name).value = nas[name];
  $("folders").value = nas.folders.join("\n");
  // The field stays empty, with dots standing in for a saved password until it's peeked at.
  hasPassword = nas.has_password;
  $("password").value = "";
  $("password").placeholder = hasPassword ? "••••••••" : "";
  $("password-hint").textContent = hasPassword ? "Type a new one to replace it." : "No password saved.";
}

async function load() {
  try {
    fill(await request("/api/nas"));
    setBusy(false);
    showMessage("");
  } catch (err) {
    showMessage(`Couldn't load settings: ${err.message}`, true);
  }
}

async function startPeek() {
  if (peeking) return;
  peeking = true;
  if (!$("password").value && hasPassword) {
    try {
      const { password } = await request("/api/nas/password");
      if (!peeking) return; // Let go before it arrived
      $("password").value = password;
      peekedSaved = true;
    } catch (err) {
      showMessage(err.message, true);
      return;
    }
  }
  $("password").type = "text";
}

function stopPeek() {
  peeking = false;
  $("password").type = "password";
  if (peekedSaved) $("password").value = "";
  peekedSaved = false;
}

$("peek").addEventListener("pointerdown", (event) => {
  if (event.button !== 0) return;
  $("peek").setPointerCapture(event.pointerId); // Still notice letting go outside the button
  startPeek();
});
for (const type of ["pointerup", "pointercancel", "lostpointercapture", "blur"]) {
  $("peek").addEventListener(type, stopPeek);
}
$("peek").addEventListener("keydown", (event) => {
  if (event.key === " " || event.key === "Enter") startPeek();
});
$("peek").addEventListener("keyup", stopPeek);
$("peek").addEventListener("contextmenu", (event) => event.preventDefault()); // Long press on phones
window.addEventListener("blur", stopPeek);

$("form").addEventListener("input", () => showMessage("Unsaved changes"));

$("form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const data = readForm();
  setBusy(true);
  showMessage("Checking the NAS...");
  try {
    fill(await request("/api/nas", "PUT", data));
    showMessage("Saved. Getting a new photo for Up next.");
  } catch (err) {
    showMessage(`Not saved: ${err.message}`, true);
  }
  setBusy(false);
});

$("test").addEventListener("click", async () => {
  if (!$("form").reportValidity()) return;
  const data = readForm();
  setBusy(true);
  showMessage("Testing...");
  try {
    const { protocol } = await request("/api/nas/test", "POST", data);
    showMessage(`Connected using ${protocol}, and all folders opened. Nothing saved yet.`);
  } catch (err) {
    showMessage(`Test failed: ${err.message}`, true);
  }
  setBusy(false);
});

load();
