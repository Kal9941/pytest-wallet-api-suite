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
  const review = document.querySelector("#review dialog:not([open])");
  if (review) openReview(review);
  if (event.detail.failed) focusProblem(document);
});

document.addEventListener("DOMContentLoaded", () => focusProblem(document));

// The review is a native dialog: the browser keeps the focus inside and handles Esc.
function openReview(dialog) {
  dialog.showModal();
  dialog.addEventListener("cancel", (event) => {
    // While the money is moving there is nothing to go back to.
    if (dialog.querySelector(".htmx-request")) event.preventDefault();
  });
  dialog.addEventListener("close", () => {
    if ("uncertain" in dialog.dataset) {
      // Money may have moved: show the activity, not a form that would pay again.
      window.location.assign("/");
      return;
    }
    dialog.remove();
    document.querySelector('[data-testid="transfer-review"]')?.focus();
  });
}

document.addEventListener("click", (event) => {
  event.target.closest("[data-close]")?.closest("dialog").close();
});

// No answer arrived. The request may have been processed, so never say that it was not.
function reportSilence(event) {
  const notice = event.target.querySelector?.("[data-network-failure]");
  if (!notice) return;
  notice.hidden = false;
  notice.focus();
  const submit = event.target.querySelector("[type=submit]");
  const dialog = event.target.closest("dialog");
  if (!dialog) {
    if (submit) submit.lastChild.textContent = "Check again";
    return;
  }
  submit.lastChild.textContent = "Check again";
  dialog.dataset.uncertain = "";
  dialog.querySelector("[data-close]").textContent = "See activity";
}

document.addEventListener("htmx:sendError", reportSilence);
document.addEventListener("htmx:timeout", reportSilence);
