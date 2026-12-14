// "/apartments/{id}" - one apartment: its bookings, edit and remove, and a booking form.
loadPage(async () => {
  const id = pathId();
  const [apt, bookings] = await Promise.all([
    api(`/api/apartments/${id}`),
    optional(api(`/api/bookings?apartment_id=${id}&include_cancelled=true`)),
  ]);
  if (bookings) showBookings(apt, bookings);
  else showBookingsOutage();

  document.title = `${apt.name} · Apartment Booking`;
  for (const node of document.querySelectorAll("[data-field=name]")) node.textContent = apt.name;
  document.getElementById("apartment-id").textContent = `#${apt.id}`;
  document.getElementById("apartment-address").textContent = apt.address || "No address";
  document.getElementById("apartment-rooms").textContent = plural(apt.rooms, "room");
  document.getElementById("apartment-rate").textContent = `${euro(apt.price)} / night`;

  const edit = document.getElementById("edit-form");
  edit.dataset.api = `/api/apartments/${apt.id}`;
  setField(edit, "name", apt.name);
  setField(edit, "address", apt.address);
  setField(edit, "rooms", apt.rooms);
  setField(edit, "price", apt.price);

  const remove = document.getElementById("remove-form");
  remove.dataset.api = `/api/apartments/${apt.id}`;
  remove.dataset.confirm = `Remove ${apt.name}? This cannot be undone.`;

  // Coming from availability search, the stay is already chosen.
  const book = document.getElementById("book-form");
  const query = new URLSearchParams(window.location.search);
  book.dataset.price = apt.price;
  setField(book, "apartment_id", apt.id);
  setField(book, "check_in", query.get("from") || "");
  setField(book, "check_out", query.get("to") || "");
});

// The numbers, the list and, while bookings are active, the block on removing.
function showBookings(apt, bookings) {
  const active = bookings.filter((b) => b.status === "active");
  const activeNights = active.reduce((sum, b) => sum + bookingNights(b), 0);
  document.getElementById("stat-bookings").textContent = bookings.length;
  document.getElementById("stat-active").textContent = active.length;
  document.getElementById("stat-nights").textContent = `${activeNights} nights booked`;
  document.getElementById("stat-value").textContent = euro(apt.price * activeNights);
  document.getElementById("booking-count").textContent = plural(bookings.length, "record");
  document.getElementById("booking-list").replaceChildren(
    bookingsTable(bookings, { apartment: apt, emptyHint: "Use the form to book this apartment." }));
  if (active.length) {
    const notice = document.getElementById("active-notice");
    notice.append(`This apartment has ${plural(active.length, "active booking")} (`);
    active.forEach((b, i) => notice.append(...(i ? [", "] : []), link(`/bookings/${b.id}`, "", `#${b.id}`)));
    notice.append(`). Cancel ${active.length === 1 ? "it" : "them"} first.`);
    notice.hidden = false;
    document.querySelector("#remove-form button[type=submit]").disabled = true;
  }
}

// The booking service is down: the apartment can still be viewed and edited.
// Booking and removing need that service; the API refuses them with a message.
function showBookingsOutage() {
  showOutage("Bookings are unavailable right now. You can still edit this apartment.");
  for (const id of ["stat-bookings", "stat-active", "stat-value"]) document.getElementById(id).textContent = "–";
  const box = el("div", "empty-state");
  box.append(el("h3", "", "Bookings unavailable"), el("p", "", "Try again later."));
  document.getElementById("booking-list").replaceChildren(box);
}
