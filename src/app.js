document.documentElement.classList.add("js");

for (const year of document.querySelectorAll("[data-year]")) {
  year.textContent = String(new Date().getFullYear());
}

const clientIdKey = "dilan-story-reader-id";

function getClientId() {
  let clientId = localStorage.getItem(clientIdKey);
  if (!clientId) {
    clientId = crypto.randomUUID();
    localStorage.setItem(clientIdKey, clientId);
  }
  return clientId;
}

function updateStoryCounts(panel, payload) {
  const readCount = document.querySelector("[data-read-count]");
  const readLabel = document.querySelector("[data-read-label]");
  const reads = payload.counts?.reads ?? 0;
  if (readCount) {
    readCount.textContent = String(reads);
  }
  if (readLabel) {
    readLabel.textContent = reads === 1 ? "read" : "reads";
  }
  for (const reaction of ["thumbsUp", "heart"]) {
    const button = panel.querySelector(`[data-reaction="${reaction}"]`);
    const count = panel.querySelector(`[data-reaction-count="${reaction}"]`);
    button.setAttribute("aria-pressed", String(Boolean(payload.selected?.[reaction])));
    button.disabled = Boolean(payload.selected?.[reaction]);
    count.textContent = String(payload.counts?.[reaction] ?? 0);
  }
}

async function storyRequest(panel, clientId, path = "", body) {
  const response = await fetch(
    `/api/reactions/${encodeURIComponent(panel.dataset.storySlug)}${path}`,
    {
      method: body ? "POST" : "GET",
      headers: {
        "X-Reaction-Client": clientId,
        ...(body ? { "Content-Type": "application/json" } : {}),
      },
      body: body ? JSON.stringify(body) : undefined,
    },
  );
  if (!response.ok) {
    throw new Error(`Story API returned ${response.status}`);
  }
  return response.json();
}

async function recordRead(panel, clientId) {
  try {
    updateStoryCounts(panel, await storyRequest(panel, clientId, "/read", {}));
  } catch (error) {
    console.error("Unable to record story read", error);
  }
}

async function loadReactions(panel, clientId) {
  const status = panel.querySelector(".reaction-status");
  try {
    updateStoryCounts(panel, await storyRequest(panel, clientId));
    status.textContent = "Thanks for cheering Dilan on!";
    await recordRead(panel, clientId);
  } catch (error) {
    console.error("Unable to load story reactions", error);
    for (const button of panel.querySelectorAll("[data-reaction]")) {
      button.disabled = true;
    }
    status.textContent = "Reactions are unavailable right now.";
  }
}

for (const panel of document.querySelectorAll("[data-story-slug]")) {
  let clientId;
  try {
    clientId = getClientId();
  } catch (error) {
    console.error("Unable to create a browser reaction profile", error);
    panel.querySelector(".reaction-status").textContent = "Reactions require browser storage.";
    for (const button of panel.querySelectorAll("[data-reaction]")) {
      button.disabled = true;
    }
    continue;
  }

  loadReactions(panel, clientId);
  for (const button of panel.querySelectorAll("[data-reaction]")) {
    button.addEventListener("click", async () => {
      const status = panel.querySelector(".reaction-status");
      button.disabled = true;
      status.textContent = "Sending your encouragement…";
      try {
        updateStoryCounts(
          panel,
          await storyRequest(panel, clientId, "", { reaction: button.dataset.reaction }),
        );
        status.textContent = "Your encouragement reached Dilan!";
      } catch (error) {
        console.error("Unable to send story reaction", error);
        button.disabled = false;
        status.textContent = "That reaction could not be sent. Please try again.";
      }
    });
  }
}

