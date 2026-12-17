(() => {
  const input = document.getElementById("reset-token");
  const form = document.getElementById("reset-form");
  const fragment = window.location.hash.slice(1);
  if (fragment) {
    input.value = fragment;
    history.replaceState(null, "", window.location.pathname);
  }
  if (/^\d+\.\d+\.[A-Za-z0-9_-]{43}\.[a-f0-9]{64}$/.test(input.value)) {
    form.hidden = false;
    document.getElementById("reset-help").hidden = true;
  }
})();
