(function () {
  "use strict";

  function makeButton(text, cls) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "btn btn-sm " + cls;
    button.textContent = text;
    return button;
  }

  window.renderAssignmentSchedule = function (container, employeeId, days) {
    container.replaceChildren();
    if (!days.length) {
      container.textContent = "No working dates in this task.";
      return;
    }

    const details = document.createElement("details");
    details.className = "schedule-details";
    const summary = document.createElement("summary");
    summary.className = "schedule-summary";
    summary.textContent = "Working-day hours";
    details.append(summary);

    const bulk = document.createElement("div");
    bulk.className = "schedule-bulk";
    const available = makeButton("Use available hours", "btn-outline-primary");
    const full = makeButton("Use full day", "btn-outline-primary");
    const custom = document.createElement("input");
    custom.type = "number";
    custom.min = "0";
    custom.max = "8";
    custom.step = "0.01";
    custom.value = "8";
    custom.className = "form-control form-control-sm schedule-custom";
    custom.setAttribute("aria-label", "Hours for all working dates");
    const customButton = makeButton("Apply custom hours", "btn-outline-primary");
    bulk.append(available, full, custom, customButton);
    details.append(bulk);

    const table = document.createElement("table");
    table.className = "table table-sm schedule-table mb-0";
    const head = document.createElement("thead");
    head.innerHTML = "<tr><th>Date</th><th>Available</th><th>Assign hours</th></tr>";
    table.append(head);
    const body = document.createElement("tbody");

    function inputs() {
      return Array.from(body.querySelectorAll("input[data-hours]"));
    }

    available.addEventListener("click", function () {
      inputs().forEach(function (input) {
        input.value = input.dataset.available;
      });
    });
    full.addEventListener("click", function () {
      inputs().forEach(function (input) {
        input.value = input.dataset.fullOff === "true" ? "0" : "8";
      });
    });
    customButton.addEventListener("click", function () {
      inputs().forEach(function (input) { input.value = custom.value; });
    });

    days.forEach(function (day) {
      const row = document.createElement("tr");
      const date = new Date(day.date + "T00:00:00");
      const dateText = date.toLocaleDateString("en-GB");
      const input = document.createElement("input");
      input.type = "number";
      input.name = "schedule_" + employeeId + "_" + day.date;
      input.min = "0";
      input.max = "8";
      input.step = "0.01";
      input.value = day.available_hours;
      input.dataset.available = day.available_hours;
      input.dataset.fullOff = day.full_off ? "true" : "false";
      input.dataset.hours = "true";
      input.className = "form-control form-control-sm schedule-hours";
      input.setAttribute("aria-label", "Hours for " + dateText);
      row.innerHTML = "<td>" + dateText + "</td><td>" +
        Number(day.available_hours).toFixed(1) + " h</td>";
      const cell = document.createElement("td");
      cell.append(input);
      row.append(cell);
      body.append(row);
    });

    table.append(body);
    details.append(table);
    container.append(details);
  };
})();
