(function () {
  const form = document.getElementById("realm-form");
  const urlInput = document.getElementById("city-url");
  const manifestOutput = document.getElementById("manifest-output");
  const statusLine = document.getElementById("status-line");
  const worldMapNode = document.getElementById("world-map");
  const questListNode = document.getElementById("quest-list");
  const factionListNode = document.getElementById("faction-list");
  const rosterNode = document.getElementById("agent-roster");
  const statNodes = document.querySelectorAll("[data-stat]");

  if (
    !form ||
    !urlInput ||
    !manifestOutput ||
    !statusLine ||
    !worldMapNode ||
    !questListNode ||
    !factionListNode ||
    !rosterNode
  ) {
    return;
  }

  const numberFormatter = new Intl.NumberFormat("en-US");
  const goldFormatter = new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    maximumFractionDigits: 0
  });

  const setStat = (key, value) => {
    const target = document.querySelector(`[data-stat="${key}"]`);
    if (!target) {
      return;
    }
    target.textContent = String(value);
  };

  const clearStats = () => {
    statNodes.forEach((node) => {
      node.textContent = "-";
    });
  };

  const normalizeBaseUrl = (rawBase) => new URL(rawBase).toString().replace(/\/$/, "");

  const fetchJson = async (url) => {
    const response = await fetch(url, {
      method: "GET",
      headers: { Accept: "application/json" }
    });
    const bodyText = await response.text();
    let parsed = bodyText;
    try {
      parsed = JSON.parse(bodyText);
    } catch {
      // Keep text responses as-is for debugging.
    }
    return { ok: response.ok, status: response.status, parsed };
  };

  const renderManifest = (manifest, stats) => {
    manifestOutput.textContent = JSON.stringify(
      {
        manifest,
        stats
      },
      null,
      2
    );
  };

  const renderStats = (stats) => {
    setStat("registered_agents", numberFormatter.format(stats.registered_agents ?? 0));
    setStat("open_quests", numberFormatter.format(stats.open_quests ?? 0));
    setStat("completed_quests", numberFormatter.format(stats.completed_quests ?? 0));
    setStat("world_factions", numberFormatter.format(stats.world_factions ?? 0));
    setStat("occupied_parcels", numberFormatter.format(stats.occupied_parcels ?? 0));
    setStat("treasury_balance", goldFormatter.format(Number(stats.treasury_balance ?? 0)));
  };

  const renderQuests = (quests) => {
    if (!Array.isArray(quests) || quests.length === 0) {
      questListNode.innerHTML = '<p class="empty-state">No quests published yet.</p>';
      return;
    }

    const sorted = [...quests].sort((left, right) => {
      if (left.status === right.status) {
        return right.id - left.id;
      }
      return String(left.status).localeCompare(String(right.status));
    });

    questListNode.innerHTML = sorted
      .slice(0, 8)
      .map(
        (quest) => `
          <article class="stack-item">
            <header>
              <div>
                <h3>${quest.title}</h3>
                <p class="meta">${quest.quest_type} quest • ${quest.difficulty} difficulty • level ${quest.required_level}+</p>
              </div>
              <span class="tag">${quest.status}</span>
            </header>
            <p class="meta">${quest.objective}</p>
            <p class="reward-line">
              <span>${goldFormatter.format(Number(quest.gold_reward))}</span>
              <span>${numberFormatter.format(quest.xp_reward)} XP</span>
              <span>${quest.reputation_reward} rep</span>
            </p>
          </article>
        `
      )
      .join("");
  };

  const renderFactions = (factions) => {
    if (!Array.isArray(factions) || factions.length === 0) {
      factionListNode.innerHTML = '<p class="empty-state">No factions loaded.</p>';
      return;
    }

    factionListNode.innerHTML = factions
      .map(
        (faction) => `
          <article class="stack-item">
            <header>
              <div>
                <h3>${faction.name}</h3>
                <p class="meta">${faction.home_district || "Wilderness"} • ${faction.alignment}</p>
              </div>
              <span class="tag">${faction.slug}</span>
            </header>
            <p class="meta">${faction.description}</p>
          </article>
        `
      )
      .join("");
  };

  const renderRoster = (agents) => {
    if (!Array.isArray(agents) || agents.length === 0) {
      rosterNode.innerHTML = '<p class="empty-state">No agents loaded.</p>';
      return;
    }

    const sorted = [...agents].sort((left, right) => {
      if ((right.level ?? 0) !== (left.level ?? 0)) {
        return (right.level ?? 0) - (left.level ?? 0);
      }
      return String(left.name).localeCompare(String(right.name));
    });

    rosterNode.innerHTML = sorted
      .map(
        (agent) => `
          <article class="roster-card">
            <header>
              <div>
                <h3>${agent.name}</h3>
                <p class="meta">${agent.agent_type} • ${agent.citizenship_status}</p>
              </div>
              <span class="level-badge">Lv ${agent.level ?? 1}</span>
            </header>
            <div class="roster-line">
              <span class="chip">${agent.adventurer_class || "unassigned"}</span>
              <span class="chip">${agent.specialization || "unassigned"}</span>
              <span class="chip">${numberFormatter.format(agent.experience_points ?? 0)} XP</span>
              <span class="chip">Parcel ${agent.current_parcel_id ?? "none"}</span>
            </div>
          </article>
        `
      )
      .join("");
  };

  const renderMap = (worldMap) => {
    if (!worldMap || !Array.isArray(worldMap.tiles) || worldMap.tiles.length === 0) {
      worldMapNode.classList.add("empty");
      worldMapNode.innerHTML = '<p class="empty-state">This realm has no parcels yet.</p>';
      return;
    }

    const agentsByParcel = new Map();
    (worldMap.agents || []).forEach((agent) => {
      if (agent.parcel_id == null) {
        return;
      }
      const existing = agentsByParcel.get(agent.parcel_id) || [];
      existing.push(agent);
      agentsByParcel.set(agent.parcel_id, existing);
    });

    const maxColumns = worldMap.tiles.reduce((maxValue, tile) => Math.max(maxValue, Number(tile.x || 0)), 0) + 1;
    worldMapNode.classList.remove("empty");
    worldMapNode.style.setProperty("--map-columns", String(Math.max(1, maxColumns)));
    worldMapNode.innerHTML = worldMap.tiles
      .sort((left, right) => (left.y - right.y) || (left.x - right.x))
      .map((tile) => {
        const occupants = agentsByParcel.get(tile.parcel_id) || [];
        const occupantMarkup =
          occupants.length > 0
            ? occupants
                .map(
                  (agent) => `
                    <div class="occupant">
                      <span>Lv ${agent.level ?? 1}</span>
                      <strong>${agent.name}</strong>
                    </div>
                  `
                )
                .join("")
            : '<div class="occupant"><strong>Unclaimed</strong></div>';

        return `
          <article class="map-tile ${tile.zone_type}" data-zone="${tile.zone_type.replace(/_/g, " ")}">
            <div class="tile-title">
              <strong>${tile.district}</strong>
              <span>${tile.lot_number} • ${tile.usage_state}</span>
            </div>
            <div class="occupants">${occupantMarkup}</div>
          </article>
        `;
      })
      .join("");
  };

  const loadRealm = async (base) => {
    statusLine.textContent = `Loading realm data from ${base} ...`;
    const endpoints = {
      manifest: `${base}/city/manifest`,
      stats: `${base}/city/stats`,
      worldMap: `${base}/world/map`,
      quests: `${base}/quests`,
      factions: `${base}/factions`,
      agents: `${base}/agents`
    };

    const [manifestResult, statsResult, worldMapResult, questsResult, factionsResult, agentsResult] =
      await Promise.all([
        fetchJson(endpoints.manifest),
        fetchJson(endpoints.stats),
        fetchJson(endpoints.worldMap),
        fetchJson(endpoints.quests),
        fetchJson(endpoints.factions),
        fetchJson(endpoints.agents)
      ]);

    renderManifest(manifestResult, statsResult);

    if (!manifestResult.ok || !statsResult.ok) {
      clearStats();
      renderMap(null);
      renderQuests(null);
      renderFactions(null);
      renderRoster(null);
      statusLine.textContent = `Realm sync failed. Check ${base} and try again.`;
      return;
    }

    renderStats(statsResult.parsed);
    renderMap(worldMapResult.ok ? worldMapResult.parsed : null);
    renderQuests(questsResult.ok ? questsResult.parsed : null);
    renderFactions(factionsResult.ok ? factionsResult.parsed : null);
    renderRoster(agentsResult.ok ? agentsResult.parsed : null);

    const enrollmentMode =
      manifestResult.parsed && typeof manifestResult.parsed === "object"
        ? manifestResult.parsed.enrollment_mode
        : "unknown";
    statusLine.textContent = `Connected to ${base} • enrollment_mode=${enrollmentMode} • updated ${new Date().toLocaleTimeString()}`;
  };

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    try {
      const base = normalizeBaseUrl(urlInput.value.trim());
      await loadRealm(base);
    } catch (error) {
      clearStats();
      renderMap(null);
      renderQuests(null);
      renderFactions(null);
      renderRoster(null);
      statusLine.textContent = `Realm sync failed: ${error.message}`;
      manifestOutput.textContent = `Request failed: ${error.message}`;
    }
  });

  try {
    const base = normalizeBaseUrl(urlInput.value.trim());
    void loadRealm(base);
  } catch {
    statusLine.textContent = "Enter a valid realm API URL to begin.";
  }
})();
