// kitchen.js : keeps the kitchen board fresh without reloading the page.
// Every 15 seconds it asks the server for the board's HTML (/kitchen/board)
// and swaps it in. It skips a refresh while someone is using a dropdown, so
// a rider choice is never wiped out mid-click.

(function () {
  "use strict";

  var board = document.getElementById("board");
  var status = document.getElementById("board-status");
  if (!board) { return; }

  function refresh() {
    var active = document.activeElement;
    if (active && (active.tagName === "SELECT" || active.tagName === "INPUT")) { return; }
    if (document.hidden) { return; }          // tab not visible: save data

    fetch(board.dataset.url, { credentials: "same-origin" })
      .then(function (response) {
        if (!response.ok) { throw new Error("HTTP " + response.status); }
        return response.text();
      })
      .then(function (html) {
        board.innerHTML = html;
        status.textContent = "Updated " + new Date().toLocaleTimeString();
      })
      .catch(function () {
        status.textContent = "Could not refresh. Will retry.";
      });
  }

  setInterval(refresh, 15000);
})();
