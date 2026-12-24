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

// The symbol and the money available follow the currency that pays.
function showCurrency(select) {
  const { symbol, available } = select.selectedOptions[0].dataset;
  select.form.querySelector("span[data-symbol]").textContent = symbol;
  document.querySelector("#amount-available").textContent = `Available: ${available}`;
}

document.addEventListener("change", (event) => {
  if (event.target.matches("[data-pays]")) showCurrency(event.target);
});

// After Back, the browser puts the old choice in place without a change event.
window.addEventListener("pageshow", () => {
  document.querySelectorAll("[data-pays]").forEach(showCurrency);
});

// After an answer, take the user to what needs attention.
function focusProblem(page) {
  const root = page.querySelector("dialog[open]") || page; // What is behind it cannot take the focus.
  const problem =
    root.querySelector('[aria-invalid="true"]') ||
    root.querySelector('[role="alert"]:not([hidden])');
  if (problem) problem.focus();
}

// The control that was used is gone: go on from what it brought, not from the top of the page.
let lastRow = null;

document.addEventListener("htmx:beforeSwap", (event) => {
  const source = event.detail.requestConfig.elt;
  lastRow = source.matches("[data-load-older]") ? source.closest("tr").previousElementSibling : null;
});

function focusResult(source) {
  if (source.matches('[hx-post="/deposits"]')) document.querySelector("#deposit [role=status]")?.focus();
  const row = lastRow?.nextElementSibling;
  lastRow = null;
  if (!row) return;
  row.tabIndex = -1;
  row.focus();
}

document.addEventListener("htmx:afterSettle", (event) => {
  const review = document.querySelector("#review dialog:not([open])");
  if (review) openReview(review);
  if (event.detail.failed) focusProblem(document);
  else focusResult(event.detail.requestConfig.elt);
});

document.addEventListener("DOMContentLoaded", () => focusProblem(document));

function sending(dialog) {
  return dialog.querySelector(".htmx-request") !== null;
}

// The review is a native dialog: the browser keeps the focus inside and handles Esc.
function openReview(dialog) {
  dialog.showModal();
  dialog.addEventListener("cancel", (event) => {
    if (sending(dialog)) event.preventDefault();
  });
  dialog.addEventListener("close", () => {
    if (sending(dialog)) {
      // Browsers let a repeated Esc close it anyway. While the money is moving there is
      // nothing to go back to, and the form behind would pay again.
      dialog.showModal();
      return;
    }
    if ("uncertain" in dialog.dataset) {
      // Money may have moved: show the activity, not a form that would pay again.
      window.location.assign(dialog.dataset.activity);
      return;
    }
    dialog.remove();
    document.querySelector("[data-opens-review]")?.focus();
  });
}

document.addEventListener("click", (event) => {
  event.target.closest("[data-close]")?.closest("dialog").close();
});

// No answer we can trust. The request may have been processed, so never say that it was not.
function reportSilence(form) {
  const notice = form.querySelector?.("[data-network-failure]");
  if (!notice) return;
  notice.hidden = false;
  notice.focus();
  if (!form.elements.idempotency_key) return; // Only the review: nothing was sent.
  form.querySelector("[type=submit]").lastChild.textContent = "Check again";
  const dialog = form.closest("dialog");
  if (!dialog) return;
  form.elements.doubt.value = "1";
  dialog.dataset.uncertain = "";
  dialog.querySelector("[data-close]").textContent = "See activity";
}

// "Load older" only reads: say that it failed, in place of the button.
function reportStatementFailure(button) {
  const failure = document.querySelector("[data-statement-failure]").content.cloneNode(true);
  const alert = failure.querySelector('[role="alert"]');
  button.closest("tr").replaceWith(failure);
  alert.focus();
}

function reportNoAnswer(event) {
  const source = event.detail.elt;
  if (source.matches("[data-load-older]")) reportStatementFailure(source);
  else reportSilence(source);
}

document.addEventListener("htmx:sendError", reportNoAnswer);
document.addEventListener("htmx:timeout", reportNoAnswer);

// Our own refusal (422) is already a table row. Any other error is a whole page, or a proxy's.
document.addEventListener("htmx:beforeSwap", (event) => {
  const source = event.detail.requestConfig.elt;
  if (!source.matches("[data-load-older]")) return;
  if (event.detail.xhr.status < 400 || event.detail.xhr.status === 422) return;
  event.detail.shouldSwap = false;
  reportStatementFailure(source);
});

// The money forms only believe answers that their own routes marked. A proxy's 502, or a crash
// before the route, must not replace the dialog: its key is what prevents a second payment.
document.addEventListener("htmx:beforeSwap", (event) => {
  const form = event.detail.requestConfig.elt;
  if (!form.querySelector?.("[data-network-failure]")) return;
  if (event.detail.xhr.getResponseHeader("Wallet-Answer")) return;
  event.detail.shouldSwap = false;
  reportSilence(form);
});
