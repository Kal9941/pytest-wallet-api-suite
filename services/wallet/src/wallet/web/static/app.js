// Small behaviors the HTML cannot express. No inline code: the CSP forbids it.
"use strict";

// Quick amounts only fill the field; the user still submits.
document.addEventListener("click", (event) => {
  const button = event.target.closest("[data-fill]");
  if (!button) return;
  const input = button.form.elements[button.dataset.fill];
  input.value = button.dataset.value;
  input.focus();
});

// After an answer, take the user to what needs attention.
function focusProblem(root) {
  const problem =
    root.querySelector('[aria-invalid="true"]') ||
    root.querySelector('[role="alert"]:not([hidden])');
  if (problem) problem.focus();
}

document.addEventListener("htmx:afterSettle", (event) => {
  if (event.detail.failed) focusProblem(document);
});

document.addEventListener("DOMContentLoaded", () => focusProblem(document));

// No answer arrived. The request may have been processed, so never say that it was not.
function reportSilence(event) {
  const notice = event.target.querySelector?.("[data-network-failure]");
  if (!notice) return;
  notice.hidden = false;
  notice.focus();
  const submit = event.target.querySelector("[type=submit]");
  if (submit) submit.lastChild.textContent = "Check again";
}

document.addEventListener("htmx:sendError", reportSilence);
document.addEventListener("htmx:timeout", reportSilence);
