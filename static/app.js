const form = document.querySelector("#form");
const formError = document.querySelector("#form-error");
const submit = document.querySelector("#submit");
const result = document.querySelector("#result");
const historyEl = document.querySelector("#history");
const empty = document.querySelector("#empty");

function showError(message) {
  formError.hidden = !message;
  formError.textContent = message || "";
}

function resizeFile(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = () => reject(new Error("Could not read a photo."));
    reader.onload = () => {
      const img = new Image();
      img.onload = () => {
        const maxEdge = 1600;
        const scale = Math.min(1, maxEdge / Math.max(img.width, img.height));
        const canvas = document.createElement("canvas");
        canvas.width = Math.round(img.width * scale);
        canvas.height = Math.round(img.height * scale);
        canvas.getContext("2d").drawImage(img, 0, 0, canvas.width, canvas.height);
        const type = file.type === "image/png" ? "image/png" : "image/jpeg";
        resolve(canvas.toDataURL(type, 0.85));
      };
      img.onerror = () => reject(new Error("That file is not a readable photo."));
      img.src = reader.result;
    };
    reader.readAsDataURL(file);
  });
}

document.querySelectorAll(".photo input").forEach((input) => {
  input.addEventListener("change", () => {
    const img = input.parentElement.querySelector("img");
    const file = input.files[0];
    if (!file) {
      img.hidden = true;
      return;
    }
    img.src = URL.createObjectURL(file);
    img.hidden = false;
  });
});

function renderResult(row) {
  result.hidden = false;
  document.querySelector("#range").textContent = `${row.low}% – ${row.high}%`;
  document.querySelector("#confidence").textContent =
    `Midpoint ${row.midpoint}%. Confidence: ${row.confidence}.`;
  fillList("#cues", row.cues);
  fillList("#limits", row.limitations);
}

function fillList(selector, items) {
  const list = document.querySelector(selector);
  list.replaceChildren();
  for (const item of items) {
    const li = document.createElement("li");
    li.textContent = item;
    list.append(li);
  }
}

function renderHistory(rows) {
  historyEl.replaceChildren();
  empty.hidden = rows.length > 0;
  for (const row of rows) {
    const li = document.createElement("li");
    const text = document.createElement("div");
    const when = new Date(row.created_at).toLocaleString();
    text.innerHTML = `<strong>${row.low}% – ${row.high}%</strong>`;
    const meta = document.createElement("small");
    meta.textContent = `${when} · ${row.confidence}${row.note ? " · " + row.note : ""}`;
    text.append(meta);
    const button = document.createElement("button");
    button.type = "button";
    button.className = "ghost";
    button.textContent = "Delete";
    button.addEventListener("click", async () => {
      const response = await fetch(`/api/history/${row.id}`, { method: "DELETE" });
      if (!response.ok) {
        showError("Could not delete that estimate.");
        return;
      }
      loadHistory();
    });
    li.append(text, button);
    historyEl.append(li);
  }
}

async function loadHistory() {
  const response = await fetch("/api/history");
  if (!response.ok) return;
  renderHistory(await response.json());
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  showError("");
  if (!document.querySelector("#ack").checked) {
    showError("Confirm the disclaimer before estimating.");
    return;
  }
  const data = new FormData(form);
  const feet = Number(data.get("feet"));
  const inches = Number(data.get("inches"));
  submit.disabled = true;
  submit.textContent = "Estimating…";
  try {
    const [front, side] = await Promise.all([
      resizeFile(data.get("front")),
      resizeFile(data.get("side")),
    ]);
    const response = await fetch("/api/estimate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        sex: data.get("sex"),
        age: Number(data.get("age")),
        height_in: feet * 12 + inches,
        weight_lb: Number(data.get("weight")),
        note: data.get("note"),
        front,
        side,
      }),
    });
    const payload = await response.json();
    if (!response.ok) {
      showError(payload.error || "The estimate failed.");
      return;
    }
    renderResult(payload);
    loadHistory();
  } catch (error) {
    showError(error.message || "The estimate failed.");
  } finally {
    submit.disabled = false;
    submit.textContent = "Estimate";
  }
});

loadHistory();
