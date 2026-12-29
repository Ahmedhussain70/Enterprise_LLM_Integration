(() => {
  const AUTH_TOKEN_KEY = "accounting_ai_auth_token";
  const form = document.getElementById("login-form");
  const emailEl = document.getElementById("login-email");
  const passwordEl = document.getElementById("login-password");
  const { bindForm } = window.AdminFormUtils;

  const loginValidator = bindForm(form, {
    email: { required: true, email: true, maxLength: 254, label: "Email" },
    password: { required: true, minLength: 1, maxLength: 256, label: "Password" },
  });

  function redirectByRole(role) {
    const params = new URLSearchParams(window.location.search);
    const nextUrl = params.get("next");
    if (role === "admin") {
      window.location.replace(nextUrl === "/" ? "/" : "/admin");
      return;
    }
    window.location.replace("/");
  }

  async function checkExistingSession() {
    const token = (sessionStorage.getItem(AUTH_TOKEN_KEY) || "").trim();
    const headers = token ? { Authorization: `Bearer ${token}` } : {};
    try {
      const res = await fetch("/api/v1/auth/me", {
        headers,
        credentials: "same-origin",
      });
      if (!res.ok) return;
      const user = await res.json().catch(() => null);
      if (user && user.role) {
        redirectByRole(user.role);
      }
    } catch (_err) {
      // Remain on login screen
    }
  }

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!loginValidator.validate()) return;
    loginValidator.setSubmitting(true, "Signing in...");

    try {
      const res = await fetch("/api/v1/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "same-origin",
        body: JSON.stringify({
          email: emailEl.value.trim(),
          password: passwordEl.value,
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        loginValidator.applyBackendError({
          message: data.detail || `Sign in failed (HTTP ${res.status})`,
          payload: data,
        });
        return;
      }
      if (data.access_token) {
        sessionStorage.setItem(AUTH_TOKEN_KEY, data.access_token);
      }
      redirectByRole(data.user && data.user.role ? data.user.role : "user");
    } catch (err) {
      loginValidator.applyBackendError({ message: `Network error: ${err.message}` });
    } finally {
      loginValidator.setSubmitting(false);
    }
  });

  checkExistingSession();
})();
