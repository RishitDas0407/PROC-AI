for (const input of document.querySelectorAll("input[data-slot]")) {
  const error = document.createElement("span");
  error.setAttribute("role", "alert");
  error.className = "file-error";
  input.after(error);
  input.addEventListener("invalid", () => {
    error.textContent = "Attach the mandatory file for " + input.dataset.slot + ".";
  });
  input.addEventListener("change", () => { error.textContent = ""; });
}
document.addEventListener("submit", event => {
  if (event.submitter) {
    event.submitter.disabled = true;
    event.submitter.textContent = "Working…";
  }
});
