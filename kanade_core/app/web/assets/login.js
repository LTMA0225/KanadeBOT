(() => {
  const $ = (sel) => document.querySelector(sel);
  const form = $("#loginForm");
  const error = $("#loginError");
  const button = $("#loginBtn");

  fetch("/api/me", { credentials: "same-origin" })
    .then((res) => { if (res.ok) location.href = "/"; })
    .catch(() => {});

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    error.textContent = "";
    button.disabled = true;
    button.textContent = "authenticating…";
    try {
      const res = await fetch("/api/login", {
        method: "POST",
        credentials: "same-origin",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          username: $("#username").value.trim(),
          password: $("#password").value
        })
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || "登录失败");
      location.href = "/";
    } catch (err) {
      error.textContent = err.message || "login failed";
      button.disabled = false;
      button.textContent = "❯ enter";
    }
  });
})();
