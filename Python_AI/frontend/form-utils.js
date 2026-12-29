(() => {
  const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;
  const PHONE_RE = /^\+?[0-9\s\-().]{7,20}$/;

  function ensureToastContainer() {
    let container = document.getElementById("toast-container");
    if (!container) {
      container = document.createElement("div");
      container.id = "toast-container";
      container.className = "toast-container";
      container.setAttribute("aria-live", "polite");
      document.body.appendChild(container);
    }
    return container;
  }

  function showToast(message, type = "info", durationMs = 4200) {
    const container = ensureToastContainer();
    const toast = document.createElement("div");
    toast.className = `toast toast-${type}`;
    toast.setAttribute("role", "status");

    const text = document.createElement("span");
    text.textContent = message;
    toast.appendChild(text);

    const closeBtn = document.createElement("button");
    closeBtn.type = "button";
    closeBtn.className = "toast-close";
    closeBtn.setAttribute("aria-label", "Dismiss");
    closeBtn.textContent = "×";
    closeBtn.onclick = () => toast.remove();
    toast.appendChild(closeBtn);

    container.appendChild(toast);
    if (durationMs > 0) {
      setTimeout(() => toast.remove(), durationMs);
    }
  }

  function getFieldWrapper(field) {
    return field.closest(".form-field") || field.parentElement;
  }

  function ensureErrorElement(field) {
    const wrapper = getFieldWrapper(field);
    if (!wrapper) return null;
    let errEl = wrapper.querySelector(".field-error");
    if (!errEl) {
      errEl = document.createElement("div");
      errEl.className = "field-error";
      errEl.setAttribute("aria-live", "polite");
      wrapper.appendChild(errEl);
    }
    return errEl;
  }

  function setFieldError(field, message) {
    if (!field) return;
    const wrapper = getFieldWrapper(field);
    const errEl = ensureErrorElement(field);
    field.classList.add("is-invalid");
    field.setAttribute("aria-invalid", "true");
    if (wrapper) wrapper.classList.add("has-error");
    if (errEl) {
      errEl.textContent = message;
      errEl.hidden = false;
    }
  }

  function clearFieldError(field) {
    if (!field) return;
    const wrapper = getFieldWrapper(field);
    field.classList.remove("is-invalid");
    field.removeAttribute("aria-invalid");
    if (wrapper) {
      wrapper.classList.remove("has-error");
      const errEl = wrapper.querySelector(".field-error");
      if (errEl) {
        errEl.textContent = "";
        errEl.hidden = true;
      }
    }
  }

  function setFormAlert(form, message, type = "error") {
    let alertEl = form.querySelector(".form-alert");
    if (!alertEl) {
      alertEl = document.createElement("div");
      alertEl.className = "form-alert";
      form.prepend(alertEl);
    }
    if (!message) {
      alertEl.hidden = true;
      alertEl.textContent = "";
      return;
    }
    alertEl.className = `form-alert form-alert-${type}`;
    alertEl.textContent = message;
    alertEl.hidden = false;
  }

  function clearFormErrors(form) {
    setFormAlert(form, "");
    form.querySelectorAll("input, select, textarea").forEach(clearFieldError);
  }

  function isValidHttpUrl(value) {
    try {
      const parsed = new URL(value);
      return parsed.protocol === "http:" || parsed.protocol === "https:";
    } catch {
      return false;
    }
  }

  function validateRuleSet(field, rules = {}, form = null) {
    const raw = field.type === "checkbox" ? field.checked : String(field.value || "");
    const value = typeof raw === "string" ? raw.trim() : raw;
    const label = rules.label || field.getAttribute("data-label") || field.name || "This field";

    if (rules.required && (value === "" || value === false)) {
      return `${label} is required.`;
    }
    if (value === "" || value === false) {
      return "";
    }

    if (rules.select && !value) {
      return `Please select a valid ${label.toLowerCase()}.`;
    }
    if (rules.minLength !== undefined && String(value).length < rules.minLength) {
      return `${label} must be at least ${rules.minLength} characters.`;
    }
    if (rules.maxLength !== undefined && String(value).length > rules.maxLength) {
      return `${label} must be at most ${rules.maxLength} characters.`;
    }
    if (rules.email && !EMAIL_RE.test(String(value))) {
      return `Enter a valid email address.`;
    }
    if (rules.phone && !PHONE_RE.test(String(value))) {
      return `Enter a valid phone number.`;
    }
    if (rules.url && !isValidHttpUrl(String(value))) {
      return `Enter a valid http:// or https:// URL.`;
    }
    if (rules.pattern && !rules.pattern.test(String(value))) {
      return rules.patternMessage || `${label} format is invalid.`;
    }
    if (rules.number || rules.integer || rules.min !== undefined || rules.max !== undefined) {
      const num = Number(value);
      if (Number.isNaN(num)) {
        return `${label} must be a valid number.`;
      }
      if (rules.integer && !Number.isInteger(num)) {
        return `${label} must be a whole number.`;
      }
      if (rules.min !== undefined && num < rules.min) {
        return `${label} must be at least ${rules.min}.`;
      }
      if (rules.max !== undefined && num > rules.max) {
        return `${label} must be at most ${rules.max}.`;
      }
    }
    if (rules.date) {
      const parsedDate = Date.parse(String(value));
      if (Number.isNaN(parsedDate)) {
        return `Enter a valid date for ${label}.`;
      }
    }
    if (rules.dateAfterField && form) {
      const startEl = form.elements[rules.dateAfterField];
      if (startEl && startEl.value && Date.parse(String(value)) < Date.parse(startEl.value)) {
        return `${label} must be on or after ${rules.dateAfterLabel || rules.dateAfterField}.`;
      }
    }
    if (typeof rules.custom === "function") {
      return rules.custom(value, form) || "";
    }
    return "";
  }

  function bindForm(form, schema = {}) {
    if (!form) return null;
    form.setAttribute("novalidate", "novalidate");

    const validateOne = (field) => {
      if (!field || !field.name) return true;
      const rules = schema[field.name];
      if (!rules) {
        clearFieldError(field);
        return true;
      }
      const err = validateRuleSet(field, rules, form);
      if (err) {
        setFieldError(field, err);
        return false;
      }
      clearFieldError(field);
      return true;
    };

    const handleChange = (event) => {
      const target = event.target;
      if (target && (target.matches("input, select, textarea"))) {
        setFormAlert(form, "");
        validateOne(target);
      }
    };

    form.addEventListener("input", handleChange);
    form.addEventListener("change", handleChange);
    form.addEventListener("reset", () => {
      requestAnimationFrame(() => clearFormErrors(form));
    });

    return {
      validate() {
        let valid = true;
        let firstInvalid = null;
        setFormAlert(form, "");

        Object.keys(schema).forEach((name) => {
          const field = form.elements[name];
          if (!field) return;
          const ok = validateOne(field);
          if (!ok && valid) {
            valid = false;
            firstInvalid = field;
          }
        });

        if (!valid && firstInvalid && typeof firstInvalid.focus === "function") {
          firstInvalid.focus();
        }
        return valid;
      },
      clear() {
        clearFormErrors(form);
      },
      applyBackendError(err) {
        const payload = err && err.payload ? err.payload : null;
        if (payload && Array.isArray(payload.detail)) {
          let mappedAny = false;
          payload.detail.forEach((item) => {
            const loc = Array.isArray(item.loc) ? item.loc : [];
            const fieldName = String(loc[loc.length - 1] || "");
            const field = form.elements[fieldName];
            if (field && item.msg) {
              setFieldError(field, String(item.msg));
              mappedAny = true;
            }
          });
          if (mappedAny) {
            setFormAlert(form, "Please fix the highlighted fields below.", "error");
            return;
          }
        }
        setFormAlert(form, (err && err.message) || "Request failed.", "error");
      },
      setSubmitting(submitting, busyText = "Saving...") {
        const submitBtn = form.querySelector('button[type="submit"]');
        form.querySelectorAll("button").forEach((btn) => {
          btn.disabled = Boolean(submitting);
        });
        if (submitBtn) {
          if (!submitBtn.dataset.defaultLabel) {
            submitBtn.dataset.defaultLabel = submitBtn.textContent.trim();
          }
          submitBtn.classList.toggle("is-loading", Boolean(submitting));
          submitBtn.setAttribute("aria-busy", submitting ? "true" : "false");
          const labelSpan = submitBtn.querySelector(".btn-label");
          const nextLabel = submitting ? busyText : submitBtn.dataset.defaultLabel;
          if (labelSpan) {
            labelSpan.textContent = nextLabel;
          } else {
            submitBtn.textContent = nextLabel;
          }
        }
      },
    };
  }

  window.AdminFormUtils = {
    bindForm,
    clearFormErrors,
    setFieldError,
    clearFieldError,
    setFormAlert,
    showToast,
  };
})();
