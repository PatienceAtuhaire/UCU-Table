// order.js : small helpers for the order page.
// The page WORKS without this file (the server always recalculates the real
// total). The script only makes it nicer: live total, +/- buttons, and showing
// only the form fields that matter.

(function () {
  "use strict";

  var form = document.getElementById("order-form");
  if (!form) { return; }

  var deliveryFee = parseInt(form.dataset.deliveryFee, 10) || 0;
  var qtyInputs = form.querySelectorAll(".qty-input");

  function format(n) { return n.toLocaleString("en-US"); }

  // Add up price x quantity for every menu item, plus delivery if chosen.
  function updateTotal() {
    var items = 0;
    var subtotal = 0;
    qtyInputs.forEach(function (input) {
      var qty = parseInt(input.value, 10) || 0;
      items += qty;
      subtotal += qty * (parseInt(input.dataset.price, 10) || 0);
    });
    var delivery = form.elements.order_type.value === "DELIVERY";
    var fee = (delivery && items > 0) ? deliveryFee : 0;
    document.getElementById("sum-count").textContent = items;
    document.getElementById("sum-fee").textContent = format(fee);
    document.getElementById("sum-total").textContent = format(subtotal + fee);
    document.getElementById("bar-total").textContent = format(subtotal + fee);
  }

  // Show the address box only for delivery, and the right payment fields.
  function updatePanels() {
    var delivery = form.elements.order_type.value === "DELIVERY";
    var address = document.getElementById("address-field");
    address.hidden = !delivery;
    document.getElementById("address").required = delivery;

    var cash = form.elements.payment.value === "cash";
    document.getElementById("pay-cash").hidden = !cash;
    document.getElementById("pay-momo").hidden = cash;
    document.getElementById("momo_phone").required = !cash;
    document.getElementById("momo_balance").required = !cash;
    updateTotal();
  }

  // The +/- buttons: change the number box next to them within its min/max.
  form.addEventListener("click", function (event) {
    var button = event.target.closest(".step");
    if (!button) { return; }
    var input = document.getElementById(button.dataset.target);
    var max = parseInt(input.max, 10);
    var next = (parseInt(input.value, 10) || 0) + parseInt(button.dataset.step, 10);
    next = Math.max(0, isNaN(max) ? next : Math.min(max, next));
    input.value = next;
    updateTotal();
  });

  form.addEventListener("input", updateTotal);
  form.addEventListener("change", updatePanels);
  updatePanels();
})();
