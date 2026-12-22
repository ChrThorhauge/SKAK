/* Game page. Draws the board and side panel the way vibecode_ui.py does in
   pygame (same colours, highlights, dots/rings, check glow, drag, promotion
   column, move list, captured pieces, sounds, M / F keys).

   The server (= your engine via adapter.py) is the only source of truth:
   legal moves come from it, every move is POSTed and checked there, and the
   board is redrawn from its answer. Polls the state every ~1 s. */
(function () {
  "use strict";

  var root = document.getElementById("game");
  var STATE_URL = root.dataset.stateUrl;
  var MOVE_URL = root.dataset.moveUrl;
  var CHAT_URL = root.dataset.chatUrl;
  var REMATCH_URL = root.dataset.rematchUrl;
  var RESIGN_URL = root.dataset.resignUrl;
  var GAME_URL = root.dataset.gameUrl;     // "/game/CODE"
  var BUBBLE_MS = 6000;   // how long a chat message stays on the player card
  var PIECE_URL = root.dataset.pieceUrl;
  var MENU_URL = root.dataset.menuUrl;
  var POLL_MS = parseInt(root.dataset.pollMs, 10) || 1000;
  var PIECE_SETS = JSON.parse(root.dataset.pieceSets);
  var SOUNDS = JSON.parse(root.dataset.sounds);

  var FILES = "abcdefgh";
  var PIECE_VALUES = { p: 1, n: 3, b: 3, r: 5, q: 9, k: 0 };   // vibecode_ui.PIECE_VALUES
  var CAPTURE_ORDER = { p: 0, n: 1, b: 2, r: 3, q: 4 };        // vibecode_ui.CAPTURE_ORDER
  var PROMO_OPTIONS = ["q", "r", "b", "n"];

  var boardEl = document.getElementById("board");
  var state = null;       // last state from the server
  var view = null;        // what is drawn (state, or state + my move while it is sent)
  var ply = null;         // browsing history: show the position after this many moves (null = live)
  var selected = null;    // square name, e.g. "e2"
  var drag = null;        // {from, wasSelected, x, y, over, id}
  var promo = null;       // {from, to} while the promotion column is open
  var sending = false;    // a move is on its way to the server
  var holding = false;    // briefly showing my move before the computer's reply
  var heard = 0;          // number of moves whose sound has been played
  var statusError = null;
  var sq = 80;            // square size in px
  var flipped = false;
  var flipToggle = false; // F pressed: show the board from the other side
  var clockAt = 0;        // performance.now() when state.clock arrived
  var clockEls = {};      // colour -> clock element in the player card
  var lastClockPoll = 0;
  var chatAt = 0;         // performance.now() when state.chat arrived
  var bubbleEls = {};     // colour -> speech bubble on the player card

  // ---------------------------------------------------------------- prefs (P / M)
  function loadPref(key, fallback) {
    try { var v = localStorage.getItem("skak." + key); return v === null ? fallback : v; }
    catch (e) { return fallback; }
  }
  function savePref(key, value) {
    try { localStorage.setItem("skak." + key, value); } catch (e) { /* private mode */ }
  }
  var pieceSet = PIECE_SETS[0];      // always the first set in config.PIECE_SETS
  var soundOn = loadPref("sound", "on") !== "off";

  // ---------------------------------------------------------------- helpers
  function nameOf(r, c) { return FILES[c] + (8 - r); }
  function rcOf(name) { return [8 - parseInt(name[1], 10), FILES.indexOf(name[0])]; }
  function pieceAt(board, name) { var p = rcOf(name); return board[p[0]][p[1]]; }
  function colorOf(letter) {
    if (!letter || letter === ".") { return null; }
    return letter === letter.toUpperCase() ? "white" : "black";
  }
  function other(color) { return color === "white" ? "black" : "white"; }
  function cap(s) { return s.charAt(0).toUpperCase() + s.slice(1); }
  function imageName(letter) {               // "N" -> "wN", "p" -> "bp" (your file names)
    var l = letter.toLowerCase();
    return (colorOf(letter) === "white" ? "w" : "b") + (l === "p" ? "p" : l.toUpperCase());
  }
  function pieceUrl(letter) {
    return PIECE_URL.replace("SET", pieceSet).replace("PIECE", imageName(letter));
  }
  function viewToName(vr, vc) {
    return flipped ? nameOf(7 - vr, 7 - vc) : nameOf(vr, vc);
  }
  function nameToView(name) {
    var p = rcOf(name);
    return flipped ? [7 - p[0], 7 - p[1]] : p;
  }
  function nameAtPoint(x, y) {
    var rect = boardEl.getBoundingClientRect();
    var vc = Math.floor((x - rect.left) / sq), vr = Math.floor((y - rect.top) / sq);
    if (vr < 0 || vr > 7 || vc < 0 || vc > 7) { return null; }
    return viewToName(vr, vc);
  }
  function el(tag, cls, parent) {
    var e = document.createElement(tag);
    if (cls) { e.className = cls; }
    if (parent) { parent.appendChild(e); }
    return e;
  }
  function api(url, options) {
    return fetch(url, Object.assign({ credentials: "same-origin" }, options || {}))
      .then(function (r) {
        return r.json().catch(function () { return {}; }).then(function (body) {
          if (!r.ok) { throw new Error(body.error || ("HTTP " + r.status)); }
          return body;
        });
      });
  }

  // ---------------------------------------------------------------- sounds
  var audio = {};
  Object.keys(SOUNDS).forEach(function (name) {
    var a = new Audio(SOUNDS[name].url);
    a.preload = "auto";
    audio[name] = a;
  });
  function play(name) {
    if (!soundOn || !audio[name]) { return; }
    var a = audio[name].cloneNode();
    var p = a.play();
    if (p && p.catch) { p.catch(function () { /* browser blocks sound until the first click */ }); }
  }
  function playMoveSound(h) {               // same rules as vibecode_ui.on_position_changed
    var base = h.capture ? "capture" : h.castle ? "castle" : "move";
    var extra = null;
    if (h.status === "checkmate") { extra = "game_end"; }
    else if (h.status === "stalemate" || h.status === "repetition") { extra = "draw"; }
    else if (h.check) { extra = "check"; }
    if (extra && SOUNDS[extra] && SOUNDS[extra].builtin) { play(extra); }
    else { play(base); if (extra) { play(extra); } }
  }
  function playNewMoves(history) {
    var fresh = history.slice(Math.max(heard, history.length - 2));
    heard = history.length;
    fresh.forEach(function (h, i) { setTimeout(function () { playMoveSound(h); }, i * 300); });
  }

  // ---------------------------------------------------------------- board DOM (built once)
  var cells = [];
  for (var vr = 0; vr < 8; vr++) {
    cells.push([]);
    for (var vc = 0; vc < 8; vc++) {
      var cell = { el: el("div", "sq " + ((vr + vc) % 2 === 0 ? "light" : "dark"), boardEl) };
      cell.el.style.left = "calc(var(--sq) * " + vc + ")";
      cell.el.style.top = "calc(var(--sq) * " + vr + ")";
      cell.tint = el("div", "tint", cell.el);
      if (vc === 0) { cell.rank = el("span", "coord rank", cell.el); }
      if (vr === 7) { cell.file = el("span", "coord file", cell.el); }
      cell.glow = el("div", "glow hidden", cell.el);
      cell.img = el("img", "piece hidden", cell.el);
      cell.img.alt = "";
      cell.img.draggable = false;
      cell.mark = el("div", "mark", cell.el);
      cell.hover = el("div", "hover hidden", cell.el);
      cells[vr].push(cell);
    }
  }
  var overEl = el("div", "board-over hidden", boardEl);
  var overCard = el("div", "over-card", overEl);
  var overTitle = el("div", "over-title", overCard);
  var overSub = el("div", "over-sub", overCard);
  var overNote = el("div", "over-note hidden", overCard);
  var overRematch = el("button", "over-btn hidden", overCard);
  overRematch.type = "button";
  overRematch.addEventListener("pointerdown", function (e) { e.stopPropagation(); });
  overRematch.addEventListener("click", askRematch);
  var overHint = el("a", "over-hint", overCard);
  overHint.href = MENU_URL;
  overHint.textContent = "Back to menu";

  var promoDim = el("div", "promo-dim hidden", boardEl);
  var promoCol = el("div", "promo-col hidden", boardEl);
  var promoOpts = PROMO_OPTIONS.map(function (letter) {
    var opt = el("div", "promo-opt", promoCol);
    var img = el("img", "", opt);
    img.alt = letter;
    img.draggable = false;
    opt.addEventListener("pointerdown", function (e) {
      e.stopPropagation();
      e.preventDefault();
      if (!promo) { return; }
      var move = promo.from + promo.to + letter;
      promo = null;
      sendMove(move);
    });
    return { el: opt, img: img, letter: letter };
  });

  var dragImg = el("img", "drag-piece hidden", document.body);
  dragImg.alt = "";
  dragImg.draggable = false;

  // ---------------------------------------------------------------- render
  function ownSelected() {
    if (!selected || !view) { return null; }
    var p = pieceAt(view.board, selected);
    return colorOf(p) === state.you && view.turn === state.you ? selected : null;
  }

  function render() {
    if (!view) { return; }
    var board = view.board;
    var last = view.last_move;
    var lastFrom = last ? last.slice(0, 2) : null, lastTo = last ? last.slice(2, 4) : null;
    var sel = promo ? null : ownSelected();
    var targets = {};
    if (sel && state.your_turn && !sending) {
      state.legal_moves.forEach(function (m) { if (m.slice(0, 2) === sel) { targets[m.slice(2, 4)] = true; } });
    }

    for (var r = 0; r < 8; r++) {
      for (var c = 0; c < 8; c++) {
        var cell = cells[r][c], name = viewToName(r, c), p = pieceAt(board, name);
        var isLast = name === lastFrom || name === lastTo;
        cell.tint.className = "tint" + (isLast ? " last" : "") + (name === sel ? " selected" : "");
        cell.glow.classList.toggle("hidden", view.check_square !== name);
        if (p === ".") {
          cell.img.classList.add("hidden");
        } else {
          var src = pieceUrl(p);
          if (cell.img.dataset.src !== src) { cell.img.src = src; cell.img.dataset.src = src; }
          cell.img.classList.remove("hidden");
          cell.img.classList.toggle("ghost", !!drag && drag.from === name);
        }
        cell.mark.className = "mark" + (targets[name] ? (p !== "." ? " ring" : " dot") : "");
        cell.hover.classList.toggle("hidden", !(drag && drag.over === name));
        if (cell.rank) { cell.rank.textContent = name[1]; }
        if (cell.file) { cell.file.textContent = name[0]; }
      }
    }

    renderGameOver();
    renderPromotion();
    renderPanel();
  }

  function renderGameOver() {
    var status = view.status;
    overEl.classList.toggle("hidden", status === "ongoing");
    if (status === "checkmate") {
      overTitle.textContent = "Checkmate";
      overSub.textContent = cap(view.winner) + " wins";
    } else if (status === "stalemate") {
      overTitle.textContent = "Stalemate";
      overSub.textContent = "Draw";
    } else if (status === "resigned") {
      overTitle.textContent = cap(state.resigned) + " resigned";
      overSub.textContent = cap(view.winner) + " wins";
    } else if (status === "timeout") {
      overTitle.textContent = "Time out";
      overSub.textContent = view.winner ? cap(view.winner) + " wins" : "Draw";
    } else {
      overTitle.textContent = "Draw";
      overSub.textContent = "Threefold repetition";
    }
    overSub.classList.toggle("win", !!view.winner);
    renderRematch();
  }

  // ---------------------------------------------------------------- rematch
  // Players get a button on the game-over card. PvP: both have to press it,
  // then the server starts a new game with the colours swapped and every page
  // on this game (players and spectators) moves over to it.
  function renderRematch() {
    var r = state.rematch || { offered: [] };
    var show = view.status !== "ongoing" && !!state.you && !r.code;
    overRematch.classList.toggle("hidden", !show);
    overNote.classList.add("hidden");
    if (!show) { return; }
    var mine = r.offered.indexOf(state.you) !== -1;
    var theirs = r.offered.indexOf(other(state.you)) !== -1;
    overRematch.disabled = mine;
    if (state.mode === "ai") {
      overRematch.textContent = "Play again as " + other(state.you);
    } else if (mine) {
      overRematch.textContent = "Rematch offered…";
    } else if (theirs) {
      overRematch.textContent = "Accept rematch";
      overNote.textContent = state.players[other(state.you)] + " wants a rematch";
      overNote.classList.remove("hidden");
    } else {
      overRematch.textContent = "Rematch";
    }
  }

  function askRematch() {
    overRematch.disabled = true;
    api(REMATCH_URL, { method: "POST" }).then(applyState).catch(function (err) {
      overRematch.disabled = false;
      statusError = err.message;
      render();
    });
  }

  function renderPromotion() {
    promoDim.classList.toggle("hidden", !promo);
    promoCol.classList.toggle("hidden", !promo);
    if (!promo) { return; }
    var v = nameToView(promo.to);
    var step = v[0] === 0 ? 1 : -1;                 // column grows towards the middle
    var topRow = step === 1 ? v[0] : v[0] - 3;
    promoCol.style.left = "calc(var(--sq) * " + v[1] + ")";
    promoCol.style.top = "calc(var(--sq) * " + topRow + ")";
    var colorPrefix = state.you === "white";
    promoOpts.forEach(function (o, i) {
      var row = v[0] + i * step - topRow;
      o.el.style.top = "calc(var(--sq) * " + row + ")";
      var letter = colorPrefix ? o.letter.toUpperCase() : o.letter;
      var src = pieceUrl(letter);
      if (o.img.dataset.src !== src) { o.img.src = src; o.img.dataset.src = src; }
    });
  }

  function material(board) {
    var m = { white: 0, black: 0 };
    board.forEach(function (row) {
      row.forEach(function (p) { if (p !== ".") { m[colorOf(p)] += PIECE_VALUES[p.toLowerCase()]; } });
    });
    return m;
  }

  function renderPlayerCard(card, color, lead) {
    var over = view.status !== "ongoing";
    card.className = "player-card" + (state.ready && !over && view.turn === color ? " active" : "");
    card.innerHTML = "";
    el("span", "disc " + color[0], card);
    var name = el("span", "name", card);
    name.textContent = state.players[color] || "Waiting…";
    var rating = state.ratings && state.ratings[color];
    if (rating) {
      var r = el("span", "rating", card);
      r.textContent = "(" + rating;
      var change = state.rating_change && state.rating_change[color];   // set once a PvP game ends
      if (change) {
        var diff = change[1] - change[0];
        el("span", "elo " + (diff > 0 ? "up" : diff < 0 ? "down" : "same"), r).textContent =
          " " + (diff > 0 ? "+" : diff < 0 ? "−" : "±") + Math.abs(diff);
      }
      r.appendChild(document.createTextNode(")"));
    }
    if (state.ai_color === color && state.ai_version) {           // which computer version
      el("span", "rating", card).textContent = "(" + state.ai_version + ")";
    }
    if (state.you === color) { el("span", "you", card).textContent = "(you)"; }

    var taken = (state.captured[color] || []).slice().sort(function (a, b) {
      return CAPTURE_ORDER[a.toLowerCase()] - CAPTURE_ORDER[b.toLowerCase()];
    });
    var right = el("span", "taken", card);
    if (taken.length) {
      var icons = el("span", "icons" + (colorOf(taken[0]) === "black" ? " backing" : ""), right);
      var prev = null;
      taken.forEach(function (p) {
        var img = el("img", "", icons);
        img.src = pieceUrl(p);
        img.alt = p;
        if (prev !== null) { img.style.marginLeft = (p === prev ? -11 : 2) + "px"; }  // 13 / 26 px steps
        prev = p;
      });
    }
    if (lead > 0) { el("span", "lead", right).textContent = "+" + lead; }
    clockEls[color] = state.clock ? el("span", "clock", card) : null;
    // speech bubble: hangs below the top card, above the bottom one
    bubbleEls[color] = el("div", "bubble " + (card.id === "card-top" ? "below" : "above"), card);
  }

  // ---------------------------------------------------------------- chat
  // The newest message from each player shows as a bubble for BUBBLE_MS.
  // Always textContent, never innerHTML: a message can't inject HTML/scripts.
  function updateBubbles() {
    if (!state) { return; }
    var since = performance.now() - chatAt;
    ["white", "black"].forEach(function (color) {
      var box = bubbleEls[color];
      if (!box) { return; }
      var mine = (state.chat || []).filter(function (m) { return m.color === color; });
      var last = mine[mine.length - 1];
      var show = !!last && last.age_ms + since < BUBBLE_MS;
      if (show && box.textContent !== last.text) { box.textContent = last.text; }
      box.classList.toggle("show", show);
    });
  }

  function renderChatBar() {
    document.getElementById("chat-bar").classList.toggle("hidden", !state.chat_open);
  }

  function sendChat(text) {
    text = (text || "").trim();
    if (!text) { return; }
    api(CHAT_URL, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text: text })
    }).then(function (s) {
      chatInput.value = "";
      if (!sending && !holding && !drag && !promo) { applyState(s); }
    }).catch(function (err) {
      var msg = err.message;
      statusError = msg;
      render();
      setTimeout(function () { if (statusError === msg) { statusError = null; render(); } }, 3000);
    });
  }

  var chatInput = document.getElementById("chat-input");
  document.getElementById("chat-bar").addEventListener("submit", function (e) {
    e.preventDefault();
    sendChat(chatInput.value);
  });
  chatInput.addEventListener("keydown", function (e) {
    if (e.key === "Escape") { chatInput.blur(); }
  });
  Array.prototype.forEach.call(document.querySelectorAll("#chat-bar .quick"), function (b) {
    b.addEventListener("click", function () { sendChat(b.dataset.text); });
  });

  // ---------------------------------------------------------------- clock
  // The server keeps the real time and sends what was left when it answered;
  // here we only count down from that between polls.
  function clockLeft(color) {
    var c = state.clock;
    var ms = c[color];
    // Keeps ticking while my move is on its way: the server counts that time too.
    if (c.running === color && state.status === "ongoing") {
      ms -= performance.now() - clockAt;
    }
    return Math.max(0, ms);
  }
  function formatClock(ms) {
    var s = Math.floor(ms / 1000), m = Math.floor(s / 60), rest = s % 60;
    var text = m + ":" + (rest < 10 ? "0" : "") + rest;
    if (ms < 10000) { text += "." + Math.floor((ms % 1000) / 100); }   // tenths under 10 s
    return text;
  }
  function updateClocks() {
    if (!state || !state.clock) { return; }
    var ongoing = state.status === "ongoing";
    ["white", "black"].forEach(function (color) {
      var box = clockEls[color];
      if (!box) { return; }
      var ms = clockLeft(color), running = ongoing && state.clock.running === color;
      box.textContent = formatClock(ms);
      box.className = "clock" + (running ? (ms < 20000 ? " low" : " running") : "")
        + (state.flagged === color ? " out" : "");
      // Hit zero here: ask the server now instead of waiting for the next poll.
      if (running && ms === 0 && performance.now() - lastClockPoll > 300) {
        lastClockPoll = performance.now();
        poll();
      }
    });
  }

  function renderPanel() {
    var mat = material(view.board);
    var bottom = flipped ? "black" : "white", top = other(bottom);
    renderPlayerCard(document.getElementById("card-top"), top, mat[top] - mat[bottom]);
    renderPlayerCard(document.getElementById("card-bottom"), bottom, mat[bottom] - mat[top]);
    var myRating = document.getElementById("my-rating");                // top bar, after Elo
    if (myRating && state.you && state.ratings && state.ratings[state.you]) {
      myRating.textContent = "(" + state.ratings[state.you] + ")";
    }

    // status pill
    var pill = document.getElementById("status");
    var text, tone = "";
    if (statusError) { text = statusError; tone = "muted"; }
    else if (ply !== null) {
      text = (ply === 0 ? "Start position"
        : "Viewing " + Math.ceil(ply / 2) + (ply % 2 === 1 ? ". " : "... ") + state.san[ply - 1]) +
        "  ·  End = live";
      tone = "muted";
    }
    else if (view.status === "checkmate") { text = "Checkmate  ·  " + cap(view.winner) + " wins"; tone = "accent"; }
    else if (view.status === "stalemate") { text = "Stalemate  ·  draw"; tone = "muted"; }
    else if (view.status === "repetition") { text = "Draw  ·  repetition"; tone = "muted"; }
    else if (view.status === "resigned") {
      text = cap(state.resigned) + " resigned  ·  " + cap(view.winner) + " wins"; tone = "accent";
    }
    else if (view.status === "timeout") {
      text = "Time out  ·  " + (view.winner ? cap(view.winner) + " wins" : "draw");
      tone = view.winner ? "accent" : "muted";
    }
    else if (!state.ready) { text = "Waiting for opponent"; tone = "muted"; }
    else if (sending && state.mode === "ai") { text = "Computer is thinking…"; tone = "muted"; }
    else { text = cap(view.turn) + " to move"; }
    pill.className = "status-pill" + (tone ? " " + tone : "");
    pill.querySelector(".status-text").textContent = text;
    pill.querySelector(".move-no").textContent = "Move " + (Math.floor(state.san.length / 2) + 1);

    // move list (standard notation, last move on a green chip)
    var waiting = state.mode === "pvp" && !state.ready;
    document.getElementById("share").classList.toggle("hidden", !(waiting && state.you));
    var list = document.getElementById("moves");
    list.classList.toggle("hidden", waiting && !!state.you);
    var shown = ply === null ? state.san.length : ply;      // number of moves in the position drawn
    var key = state.san.join(" ") + "|" + shown;
    if (list.dataset.key !== key) {
      var follow = ply === null && list.scrollTop + list.clientHeight >= list.scrollHeight - 30;
      list.dataset.key = key;
      list.innerHTML = "";
      if (!state.san.length) {
        el("div", "empty", list).textContent = "No moves yet";
      }
      var current = null;
      for (var i = 0; i < state.san.length; i += 2) {
        var row = el("div", "row", list);
        el("span", "num", row).textContent = (i / 2 + 1) + ".";
        for (var j = 0; j < 2; j++) {
          var cellEl = el("span", "mv", row);
          if (state.san[i + j] !== undefined) {
            var chip = el("span", i + j === shown - 1 ? "last" : "", cellEl);
            chip.textContent = state.san[i + j];
            chip.dataset.ply = i + j + 1;                    // click = show the position after this move
            if (i + j === shown - 1) { current = row; }
          }
        }
      }
      if (follow) { list.scrollTop = list.scrollHeight; }
      else if (ply !== null && current) {                   // keep the move being viewed visible
        var lr = list.getBoundingClientRect(), rr = current.getBoundingClientRect();
        if (rr.top < lr.top) { list.scrollTop -= lr.top - rr.top; }
        else if (rr.bottom > lr.bottom) { list.scrollTop += rr.bottom - lr.bottom; }
      }
    }

    renderResign();
    document.getElementById("sound-label").textContent = soundOn ? "Sound on" : "Sound off";
    renderWatchers();
    renderChatBar();
    updateBubbles();
    updateClocks();
  }

  // ---------------------------------------------------------------- resign
  // Only the players see it, and only while the game is on. Asks first, so a
  // stray click doesn't throw the game away.
  var resignBtn = document.getElementById("resign");
  function renderResign() {
    resignBtn.classList.toggle("hidden", !(state.you && state.ready && state.status === "ongoing"));
  }
  resignBtn.addEventListener("click", function () {
    if (!state || !window.confirm("Resign this game?")) { return; }
    resignBtn.disabled = true;
    api(RESIGN_URL, { method: "POST" }).then(function (s) {
      resignBtn.disabled = false;
      sending = holding = false;
      promo = null;
      applyState(s);
    }).catch(function (err) {
      resignBtn.disabled = false;
      statusError = err.message;
      render();
    });
  });

  // Spectators: "Spectating" label; players: who is watching their game.
  function renderWatchers() {
    var box = document.getElementById("watchers");
    var others = (state.spectators || []).filter(function (n) { return n !== state.viewer; });
    if (state.spectating) {
      box.textContent = "Spectating" + (others.length ? "  ·  " + others.length + " other"
        + (others.length > 1 ? "s" : "") + " watching" : "");
    } else {
      box.textContent = others.length ? "Watching: " + others.join(", ") : "";
    }
    box.title = others.join(", ");
    box.className = "watchers" + (state.spectating ? " spectating" : "");
  }

  // ---------------------------------------------------------------- input (mirrors main.py)
  function canInput() {
    return state && state.your_turn && ply === null && !sending && !holding && !promo &&
      view.status === "ongoing";
  }

  function tryMove(from, to) {
    var uci = from + to, legal = state.legal_moves;
    if (legal.indexOf(uci) !== -1) { sendMove(uci); return true; }
    if (legal.indexOf(uci + "q") !== -1) { promo = { from: from, to: to }; return true; }
    return false;
  }

  function placeDragImg(x, y) {
    dragImg.style.left = (x - sq / 2) + "px";
    dragImg.style.top = (y - sq / 2) + "px";
  }

  boardEl.addEventListener("pointerdown", function (e) {
    if (e.pointerType === "mouse" && e.button !== 0) { return; }
    if (ply !== null) { e.preventDefault(); showPly(Infinity); return; }   // browsing: a click goes back to live
    if (!canInput()) { startFreeDrag(e); return; }
    var name = nameAtPoint(e.clientX, e.clientY);
    if (!name) { return; }
    e.preventDefault();
    var before = selected;
    if (before && before !== name && tryMove(before, name)) {   // 2nd click = the move
      selected = null;
      render();
      return;
    }
    selected = name;
    var p = pieceAt(view.board, name);
    if (colorOf(p) === state.you) {                              // pick the piece up
      drag = { from: name, wasSelected: before === name, over: name, id: e.pointerId };
      try { boardEl.setPointerCapture(e.pointerId); } catch (err) { /* old browser */ }
      dragImg.src = pieceUrl(p);
      placeDragImg(e.clientX, e.clientY);
      dragImg.classList.remove("hidden");
    }
    render();
  });

  boardEl.addEventListener("pointermove", function (e) {
    if (!drag || e.pointerId !== drag.id) { return; }
    placeDragImg(e.clientX, e.clientY);
    var over = nameAtPoint(e.clientX, e.clientY);
    if (over !== drag.over) { drag.over = over; render(); }
  });

  // Not my turn (or the computer is thinking): my pieces can still be picked up
  // and moved around, with no legal-move dots, and fly back when dropped.
  function startFreeDrag(e) {
    if (!state || !state.you || promo || view.status !== "ongoing") { return; }
    var name = nameAtPoint(e.clientX, e.clientY);
    if (!name) { return; }
    var p = pieceAt(view.board, name);
    if (colorOf(p) !== state.you) { return; }
    e.preventDefault();
    selected = null;
    drag = { from: name, wasSelected: false, over: name, id: e.pointerId, free: true };
    try { boardEl.setPointerCapture(e.pointerId); } catch (err) { /* old browser */ }
    dragImg.src = pieceUrl(p);
    placeDragImg(e.clientX, e.clientY);
    dragImg.classList.remove("hidden");
    render();
  }

  function endDrag(e, cancelled) {
    if (!drag || e.pointerId !== drag.id) { return; }
    var d = drag;
    drag = null;
    dragImg.classList.add("hidden");
    var name = cancelled ? null : nameAtPoint(e.clientX, e.clientY);
    if (d.free) {
      // Picked up while it wasn't my turn. If the opponent has moved in the
      // meantime and the drop is a legal move now, play it; otherwise fly back.
      selected = null;
      if (name && name !== d.from && canInput()) { tryMove(d.from, name); }
    } else if (name && name !== d.from) {          // dropped on another square
      selected = tryMove(d.from, name) ? null : name;
    } else if (name === d.from && d.wasSelected) { // click on the selected piece = deselect
      selected = null;
    }                                              // dropped off the board: keep the selection
    render();
  }
  boardEl.addEventListener("pointerup", function (e) { endDrag(e, false); });
  boardEl.addEventListener("pointercancel", function (e) { endDrag(e, true); });

  document.addEventListener("keydown", function (e) {
    if (e.target && /INPUT|TEXTAREA/.test(e.target.tagName)) { return; }
    if (e.key === "m" || e.key === "M") { toggleSound(); }
    else if (e.key === "f" || e.key === "F") { flipBoard(); }
    else if (e.key === "ArrowLeft") { e.preventDefault(); stepHistory(-1); }
    else if (e.key === "ArrowRight") { e.preventDefault(); stepHistory(1); }
    else if (e.key === "Home") { e.preventDefault(); showPly(0); }
    else if (e.key === "End") { e.preventDefault(); showPly(Infinity); }
  });
  document.getElementById("hint-back").addEventListener("click", function () { stepHistory(-1); });
  document.getElementById("hint-forward").addEventListener("click", function () { stepHistory(1); });
  document.getElementById("moves").addEventListener("click", function (e) {
    var chip = e.target.closest ? e.target.closest("[data-ply]") : null;
    if (chip) { showPly(parseInt(chip.dataset.ply, 10)); }
  });
  function flipBoard() {
    if (!state) { return; }
    flipToggle = !flipToggle;
    flipped = (state.you === "black") !== flipToggle;
    render();
  }
  function toggleSound() {
    soundOn = !soundOn;
    savePref("sound", soundOn ? "on" : "off");
    render();
  }
  document.getElementById("hint-sound").addEventListener("click", toggleSound);
  document.getElementById("hint-flip").addEventListener("click", flipBoard);

  // ---------------------------------------------------------------- moves + server state
  function withLocalMove(s, uci) {
    // Show my move right away while the server checks it. Only a preview:
    // the server's answer replaces it.
    var board = s.board.map(function (row) { return row.slice(); });
    var f = rcOf(uci.slice(0, 2)), t = rcOf(uci.slice(2, 4));
    var p = board[f[0]][f[1]];
    var target = board[t[0]][t[1]];
    board[t[0]][t[1]] = uci.length > 4 ? (colorOf(p) === "white" ? uci[4].toUpperCase() : uci[4]) : p;
    board[f[0]][f[1]] = ".";
    if (p.toLowerCase() === "k" && Math.abs(t[1] - f[1]) === 2) {          // castling: rook too
      var rookFrom = t[1] > f[1] ? 7 : 0, rookTo = t[1] > f[1] ? 5 : 3;
      board[f[0]][rookTo] = board[f[0]][rookFrom];
      board[f[0]][rookFrom] = ".";
    }
    if (p.toLowerCase() === "p" && f[1] !== t[1] && target === ".") {      // en passant
      board[f[0]][t[1]] = ".";
    }
    return Object.assign({}, s, {
      board: board, last_move: uci, turn: other(s.turn), check_square: null, your_turn: false
    });
  }

  function sendMove(uci) {
    sending = true;
    selected = null;
    statusError = null;
    var before = state.history.length;
    view = withLocalMove(state, uci);
    render();
    api(MOVE_URL, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ move: uci })
    }).then(function (s) {
      sending = false;
      if (s.history.length > before + 1) {
        // The computer answered in the same response: play my move's sound now,
        // show its reply a moment later instead of both at once.
        playMoveSound(s.history[before]);
        heard = before + 1;
        holding = true;
        setTimeout(function () { holding = false; applyState(s); }, 400);
      } else {
        applyState(s);
      }
    }).catch(function (err) {
      sending = false;
      statusError = err.message;
      view = state;                                  // back to the real position
      render();
    });
  }

  // ---------------------------------------------------------------- browsing history (← → Home End)
  // Only changes what is drawn; the game itself is untouched. A new move from
  // the server (opponent or computer) jumps back to the live position.
  function historyView(s, n) {
    if (n === 0) {
      return Object.assign({}, s, {
        board: s.start_board, last_move: null, check_square: null,
        status: "ongoing", winner: null, turn: "white", your_turn: false
      });
    }
    var h = s.history[n - 1];
    return Object.assign({}, s, {
      board: h.board, last_move: h.uci, check_square: h.check_square,
      status: h.status, winner: h.status === "ongoing" ? null : s.winner,
      turn: n % 2 === 1 ? "black" : "white", your_turn: false
    });
  }

  function viewFor(s) { return ply === null ? s : historyView(s, ply); }

  function showPly(n) {
    if (!state || sending || holding || drag || promo) { return; }
    var len = state.history.length;
    ply = n >= len ? null : Math.max(0, n);
    selected = null;
    view = viewFor(state);
    render();
  }

  function stepHistory(delta) {
    if (!state) { return; }
    showPly((ply === null ? state.history.length : ply) + delta);
  }

  function applyState(s) {
    if (s.rematch && s.rematch.code) {               // both said yes: go to the new game
      window.location.href = GAME_URL.replace("CODE", s.rematch.code);
      return;
    }
    var first = state === null;
    if (!first && (s.status === "timeout" || s.status === "resigned") && state.status !== s.status) {
      play("game_end");
    }
    if (first || s.history.length !== state.history.length || s.status !== state.status) {
      ply = null;                                    // new move (or time ran out): back to live
    }
    state = s;
    clockAt = chatAt = performance.now();
    view = viewFor(s);
    flipped = (s.you === "black") !== flipToggle;    // black plays from the bottom
    statusError = null;
    if (first) { heard = s.history.length; } else { playNewMoves(s.history); }
    if (selected && colorOf(pieceAt(s.board, selected)) !== s.you) { selected = null; }
    render();
  }

  function poll() {
    if (sending || holding || drag || promo) { return; }
    api(STATE_URL).then(function (s) {
      if (sending || holding || drag || promo) { return; }
      if (!state || s.version !== state.version) { applyState(s); }
      else {                    // these change without a move: who's watching, chat window
        state.spectators = s.spectators;
        state.chat = s.chat;
        state.chat_open = s.chat_open;
        chatAt = performance.now();
        renderWatchers();
        renderChatBar();
        updateBubbles();
      }
    }).catch(function () { /* network blip: next tick */ });
  }

  // ---------------------------------------------------------------- size + start
  function resize() {
    var vw = document.documentElement.clientWidth, vh = window.innerHeight;
    var header = document.querySelector(".topbar").offsetHeight;
    var wide = vw > 900;
    var maxW = wide ? vw - 452 - 28 - 32 - 12 : vw - 32 - 12;
    var strips = 2 * (50 + 8);                       // player strips above and below (--strip)
    var maxH = wide ? vh - header - 12 - 12 - strips : maxW;   // 12 = space under the board (.game-page main)
    sq = Math.max(32, Math.min(112, Math.floor(Math.min(maxW, maxH) / 8)));
    document.documentElement.style.setProperty("--sq", sq + "px");
    dragImg.style.width = dragImg.style.height = sq + "px";
  }
  window.addEventListener("resize", resize);
  resize();

  var link = document.getElementById("share-link");   // filled in by the server (LAN address)
  document.getElementById("copy").addEventListener("click", function () {
    link.select();
    if (navigator.clipboard && window.isSecureContext) { navigator.clipboard.writeText(link.value); }
    else { document.execCommand("copy"); }       // plain http on the LAN isn't a "secure context"
  });

  api(STATE_URL).then(applyState).catch(function (e) {
    var pill = document.getElementById("status");
    pill.querySelector(".status-text").textContent = e.message;
  });
  setInterval(poll, POLL_MS);
  setInterval(function () { updateClocks(); updateBubbles(); }, 100);
})();
