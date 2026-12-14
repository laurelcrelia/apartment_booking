// "/bookings" - all bookings with filters (from the page's query string) and a booking form.
loadPage(async () => {
  const query = new URLSearchParams(window.location.search);
  const filters = {
    apartment_id: /^\d+$/.test(query.get("apartment_id") || "") ? query.get("apartment_id") : "",
    guest: (query.get("guest") || "").trim(),
    include_cancelled: query.get("include_cancelled") === "true",
  };
  const params = new URLSearchParams();
  if (filters.apartment_id) params.set("apartment_id", filters.apartment_id);
  if (filters.guest) params.set("guest", filters.guest);
  if (filters.include_cancelled) params.set("include_cancelled", "true");
  const [apartments, bookings] = await Promise.all([
    optional(api("/api/apartments")), api(`/api/bookings?${params}`)]);
  if (!apartments) showOutage("Apartments are unavailable right now, so their names and prices are missing.");

  const filterForm = document.querySelector("form.filters");
  const select = filterForm.elements.apartment_id;
  const all = el("option", "", apartments ? `All apartments (${apartments.length})` : "All apartments");
  all.value = "";
  // Without the list, keep an apartment that is already chosen as a filter.
  const choices = apartments || (filters.apartment_id
    ? [{ id: filters.apartment_id, name: `Apartment ${filters.apartment_id}` }] : []);
  select.replaceChildren(all, ...choices.map((a) => {
    const option = el("option", "", a.name);
    option.value = a.id;
    option.selected = String(a.id) === filters.apartment_id;
    return option;
  }));
  filterForm.elements.guest.value = filters.guest;
  filterForm.elements.include_cancelled.checked = filters.include_cancelled;
  document.getElementById("clear-filters").hidden = !(filters.apartment_id || filters.guest || filters.include_cancelled);

  document.getElementById("booking-count").textContent = `${bookings.length} shown`;
  document.getElementById("booking-list").replaceChildren(bookingsTable(bookings, {
    apartmentsById: new Map((apartments || []).map((a) => [a.id, a])),
    missingApartment: apartments ? "removed" : "details unavailable",
    emptyHint: "Try different filters, or create a booking.",
  }));
  document.getElementById("cancelled-hint").hidden = filters.include_cancelled;

  const create = document.querySelector("#create-booking form");
  if (apartments && apartments.length) {
    fillApartmentSelect(create.elements.apartment_id, apartments, null);
  } else {
    create.hidden = true;
    const reason = document.getElementById("no-apartments");
    if (!apartments) reason.textContent = "New bookings need the list of apartments, which is unavailable right now.";
    reason.hidden = false;
    document.getElementById("new-booking-link").hidden = true;
  }
});
