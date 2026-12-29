const PAGES = ["/config.html", "/nas.html", "/password.html"];
const $ = (id) => document.getElementById(id);

function showMessage(text, isError = false) {
  $("message").textContent = text;
  $("message").classList.toggle("bad", isError);
}

$("form").addEventListener("submit", async (event) => {
  event.preventDefault();
  $("submit").disabled = true;
  showMessage("Signing in...");
  try {
    const res = await fetch("/api/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ password: $("password").value }),
    });
    const body = await res.json();
    if (!res.ok) throw new Error(body.error || `HTTP ${res.status}`);
    // Only go to a page on this list, so a crafted link can't send people elsewhere.
    const next = new URLSearchParams(location.search).get("next");
    location.replace(PAGES.includes(next) ? next : PAGES[0]);
  } catch (err) {
    showMessage(err.message, true);
    $("submit").disabled = false;
    $("password").select();
  }
});
