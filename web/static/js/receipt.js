// receipt.js : makes the Print button work.
// (Inline onclick="..." is blocked by our Content-Security-Policy, so the
// handler lives in this file instead.)
(function () {
  "use strict";
  var button = document.getElementById("print-btn");
  if (button) {
    button.addEventListener("click", function () { window.print(); });
  }
})();
