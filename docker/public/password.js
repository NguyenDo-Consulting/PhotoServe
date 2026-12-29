const $ = (id) => document.getElementById(id);
let creating = false; // No password exists yet

function showMessage(text, isError = false) {
  $("message").textContent = text;
  $("message").classList.toggle("bad", isError);
}

async function request(options) {
  const res = await fetch("/api/password", options);
  const body = await res.json();
  if (!res.ok) throw new Error(body.error || `HTTP ${res.status}`);
  return body;
}

// The verify field has to be typed, so a typo in the new password can't be copied into it.
for (const type of ["copy", "cut", "paste", "drop"]) {
  $("verify").addEventListener(type, (event) => event.preventDefault());
}
$("verify").addEventListener("beforeinput", (event) => {
  if (["insertFromPaste", "insertFromDrop"].includes(event.inputType)) event.preventDefault();
});

async function load() {
  try {
    creating = !(await request()).is_set;
    $("title").textContent = creating ? "Create a password" : "Change password";
    $("intro").textContent = creating
      ? "You'll need it to change settings. The dashboard stays open to everyone on your network."
      : "Everyone else who is signed in will have to sign in again.";
    $("tabs").hidden = creating;
    $("old-field").hidden = creating;
    $("old").required = !creating;
    $("submit").disabled = false;
    showMessage("");
  } catch (err) {
    showMessage(`Couldn't load: ${err.message}`, true);
  }
}

$("form").addEventListener("input", () => showMessage(""));

$("form").addEventListener("submit", async (event) => {
  event.preventDefault();
  if ($("new").value !== $("verify").value) {
    showMessage("The new passwords don't match", true);
    return;
  }
  $("submit").disabled = true;
  showMessage("Saving...");
  try {
    await request({
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ old: $("old").value, new: $("new").value, verify: $("verify").value }),
    });
    if (creating) {
      location.replace("/config.html");
      return;
    }
    $("form").reset();
    showMessage("Password changed");
  } catch (err) {
    showMessage(`Not saved: ${err.message}`, true);
  }
  $("submit").disabled = false;
});

load();
