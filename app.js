(function () {
  "use strict";

  const data = window.FM_DB;
  if (!data) return;

  const grid = document.getElementById("grid");
  const empty = document.getElementById("empty");
  const search = document.getElementById("search");
  const program = document.getElementById("program");
  const sort = document.getElementById("sort");
  const count = document.getElementById("count");
  const modal = document.getElementById("modal");
  const modalContent = document.getElementById("modal-content");

  const byId = new Map(data.players.map(function (p) { return [p.id, p]; }));

  data.programs.forEach(function (p) {
    const option = document.createElement("option");
    option.value = p.key;
    option.textContent = p.name;
    program.appendChild(option);
  });

  function escapeHtml(value) {
    return String(value == null ? "" : value).replace(/[&<>"']/g, function (ch) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch];
    });
  }

  function cardHtml(player) {
    const img = function (src, cls, alt) {
      return src
        ? '<img class="' + cls + '" src="' + escapeHtml(src) + '" alt="' + alt + '" loading="lazy">'
        : "";
    };
    return (
      '<article class="card" data-id="' + player.id + '" tabindex="0" role="button" ' +
      'aria-label="View ' + escapeHtml(player.name) + '">' +
      img(player.background, "bg", "Card background") +
      (player.background_anim
        ? '<div class="anim" style="background-image:url(&quot;' + escapeHtml(player.background_anim) + '&quot;)"></div>'
        : "") +
      img(player.render, "render", "Player render") +
      img(player.badge, "badge", "Club or program badge") +
      img(player.flag, "flag", "Nation flag") +
      '<span class="rating" style="color:' + escapeHtml(player.text_color || "#fff") + '">' +
      escapeHtml(player.ovr) + "</span>" +
      '<span class="position">' + escapeHtml(player.position) + "</span>" +
      '<span class="name">' + escapeHtml(player.name) + "</span>" +
      "</article>"
    );
  }

  function currentPlayers() {
    const query = search.value.trim().toLowerCase();
    const selected = program.value;
    const rows = data.players.filter(function (p) {
      if (selected !== "all" && p.program !== selected) return false;
      if (!query) return true;
      return (
        p.name.toLowerCase().indexOf(query) !== -1 ||
        (p.club || "").toLowerCase().indexOf(query) !== -1 ||
        (p.nation || "").toLowerCase().indexOf(query) !== -1
      );
    });

    const mode = sort.value;
    rows.sort(function (a, b) {
      if (mode === "name") return a.name.localeCompare(b.name);
      if (mode === "id") return a.id - b.id;
      if (mode === "ovr-asc") return a.ovr - b.ovr || a.name.localeCompare(b.name);
      return b.ovr - a.ovr || a.name.localeCompare(b.name);
    });
    return rows;
  }

  function render() {
    const rows = currentPlayers();
    grid.innerHTML = rows.map(cardHtml).join("");
    empty.hidden = rows.length !== 0;
    count.textContent = rows.length + " of " + data.players.length + " players";
  }

  function openPlayer(id) {
    const p = byId.get(Number(id));
    if (!p) return;
    const labels = {
      ACC: "Acceleration", FIN: "Finishing", LSA: "Long shots", PEN: "Penalties",
      SPA: "Short passing", VIS: "Vision", CUR: "Curve", DRI: "Dribbling",
      AGI: "Agility", BAL: "Balance", STT: "Shot power", AWR: "Awareness",
      STR: "Strength", JMP: "Jumping", SPD: "Sprint speed", SHO: "Shooting",
      POS: "Positioning", VOL: "Volleys", LPA: "Long passing", CRO: "Crossing",
      FRK: "Free kick", BAC: "Ball control", REA: "Reactions", MRK: "Marking",
      SLT: "Sliding tackle", HEA: "Heading", AGG: "Aggression"
    };
    const codes = Object.keys(labels).filter(function (code) {
      return p.stats && p.stats[code] !== undefined;
    });
    const half = Math.ceil(codes.length / 2);
    const table = function (slice) {
      return "<table class=\"stat-table\"><tbody>" + slice.map(function (code) {
        return "<tr><th>" + escapeHtml(labels[code]) + "</th><td>" +
          escapeHtml(p.stats[code]) + "</td></tr>";
      }).join("") + "</tbody></table>";
    };

    modalContent.innerHTML =
      '<div class="detail">' +
      cardHtml(p) +
      "<div>" +
      '<div class="tag">' + escapeHtml(p.program) + " · " + escapeHtml(p.position) + "</div>" +
      "<h2>" + escapeHtml(p.name) + "</h2>" +
      "<dl>" +
      "<dt>OVR</dt><dd>" + escapeHtml(p.ovr) + "</dd>" +
      "<dt>Club</dt><dd>" + escapeHtml(p.club || "—") + "</dd>" +
      "<dt>Nation</dt><dd>" + escapeHtml(p.nation || "—") + "</dd>" +
      "<dt>Skill boost</dt><dd>" + escapeHtml(p.skill_boost || "—") + "</dd>" +
      "</dl>" +
      "</div></div>" +
      '<div class="stat-cols">' + table(codes.slice(0, half)) + table(codes.slice(half)) + "</div>";

    modal.hidden = false;
    document.body.style.overflow = "hidden";
  }

  function closeModal() {
    modal.hidden = true;
    modalContent.innerHTML = "";
    document.body.style.overflow = "";
  }

  [search, program, sort].forEach(function (el) {
    el.addEventListener("input", render);
    el.addEventListener("change", render);
  });

  grid.addEventListener("click", function (event) {
    const card = event.target.closest(".card");
    if (card) openPlayer(card.dataset.id);
  });

  grid.addEventListener("keydown", function (event) {
    if (event.key !== "Enter" && event.key !== " ") return;
    const card = event.target.closest(".card");
    if (card) {
      event.preventDefault();
      openPlayer(card.dataset.id);
    }
  });

  modal.addEventListener("click", function (event) {
    if (event.target.hasAttribute("data-close")) closeModal();
  });

  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape" && !modal.hidden) closeModal();
  });

  render();
})();
