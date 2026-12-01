/* Board page: chessboard.js for drag & drop, server is the source of truth.
   Polls the state every ~1s; moves are POSTed and validated on the server. */
(function () {
  "use strict";

  var root = document.getElementById("game");
  var STATE_URL = root.dataset.stateUrl;
  var MOVE_URL = root.dataset.moveUrl;
  var PIECE_URL = root.dataset.pieceUrl;
  var POLL_MS = parseInt(root.dataset.pollMs, 10) || 1000;

  var state = null;       // last state from the server
  var board = null;
  var sending = false;    // a move is in flight: ignore polls, block dragging

  function placement(fen) { return fen.split(" ")[0]; }

  function api(url, options) {
    return fetch(url, Object.assign({ credentials: "same-origin" }, options || {}))
      .then(function (r) {
        return r.json().catch(function () { return {}; }).then(function (body) {
          if (!r.ok) { throw new Error(body.error || ("HTTP " + r.status)); }
          return body;
        });
      });
  }

  // ---------------------------------------------------------------- board

  function onDragStart(source, piece) {
    if (!state || sending || !state.your_turn) { return false; }
    return piece.charAt(0) === state.you.charAt(0);   // only your own pieces
  }

  function onDrop(source, target) {
    if (target === "offboard" || source === target) { return "snapback"; }
    var move = source + target;
    var legal = state.legal_moves;
    if (legal.indexOf(move) === -1) {
      if (legal.indexOf(move + "q") !== -1) { move += "q"; }   // auto-queen
      else { return "snapback"; }
    }
    sendMove(move);
  }

  function onSnapEnd() {
    // After castling / en passant / promotion the server position differs from
    // what chessboard.js guessed; it's fixed when the response arrives.
    if (state && !sending) { board.position(placement(state.fen), false); }
  }

  function sendMove(move) {
    sending = true;
    api(MOVE_URL, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ move: move })
    }).then(function (s) {
      sending = false;
      render(s, true);
    }).catch(function (err) {
      sending = false;
      flashStatus(err.message);
      if (state) { board.position(placement(state.fen)); }   // undo the drag
    });
  }

  // ---------------------------------------------------------------- render

  function playerLabel(color) {
    var name = state.players[color];
    var turn = state.status === "ongoing" && state.ready && state.turn === color;
    var label = (name || "waiting…") + (state.you === color ? " (you)" : "");
    return '<span class="dot ' + color + '"></span>' + escapeHtml(label) +
      (turn ? ' <span class="turn-tag">to move</span>' : "");
  }

  function statusText() {
    var t = state.turn.charAt(0).toUpperCase() + state.turn.slice(1);
    if (state.status === "checkmate") {
      var w = state.winner.charAt(0).toUpperCase() + state.winner.slice(1);
      return "Checkmate · " + w + " wins" + (state.you ? (state.you === state.winner ? " — you won!" : " — you lost.") : "");
    }
    if (state.status === "stalemate") { return "Stalemate · draw"; }
    if (state.status === "repetition") { return "Draw by threefold repetition"; }
    if (!state.ready) { return "Waiting for an opponent to join…"; }
    var s = state.your_turn ? "Your move" : t + " to move";
    if (state.in_check) { s += " · check!"; }
    return s;
  }

  function flashStatus(msg) {
    var el = document.getElementById("status");
    el.textContent = msg;
    el.className = "status error";
  }

  function highlightLastMove() {
    $("#board .square-55d63").removeClass("last-move");
    if (state.last_move) {
      $("#board .square-" + state.last_move.slice(0, 2)).addClass("last-move");
      $("#board .square-" + state.last_move.slice(2, 4)).addClass("last-move");
    }
  }

  function render(s, force) {
    var changed = force || !state || s.version !== state.version;
    state = s;
    if (!changed) { return; }

    var orientation = state.you === "black" ? "black" : "white";
    if (board.orientation() !== orientation) { board.orientation(orientation); }
    board.position(placement(state.fen));
    highlightLastMove();

    var top = orientation === "white" ? "black" : "white";
    document.getElementById("player-top").innerHTML = playerLabel(top);
    document.getElementById("player-bottom").innerHTML = playerLabel(orientation);

    var status = document.getElementById("status");
    status.textContent = statusText();
    status.className = "status" + (state.status !== "ongoing" ? " over" : state.your_turn ? " yours" : "");

    var share = document.getElementById("share");
    share.classList.toggle("hidden", state.mode !== "pvp" || state.ready);

    var list = document.getElementById("moves");
    list.innerHTML = "";
    for (var i = 0; i < state.moves.length; i += 2) {
      var li = document.createElement("li");
      li.textContent = state.moves[i] + (state.moves[i + 1] ? "  " + state.moves[i + 1] : "");
      list.appendChild(li);
    }
    list.scrollTop = list.scrollHeight;
  }

  function poll() {
    if (sending) { return; }
    api(STATE_URL).then(function (s) { if (!sending) { render(s, false); } })
      .catch(function () { /* network blip: try again next tick */ });
  }

  function escapeHtml(s) {
    return String(s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }

  // ---------------------------------------------------------------- start

  board = Chessboard("board", {
    draggable: true,
    position: "start",
    pieceTheme: function (piece) { return PIECE_URL.replace("PIECE", piece); },
    onDragStart: onDragStart,
    onDrop: onDrop,
    onSnapEnd: onSnapEnd
  });
  window.addEventListener("resize", function () { board.resize(); highlightLastMove(); });

  var link = document.getElementById("share-link");
  link.value = window.location.origin + window.location.pathname;
  document.getElementById("copy").addEventListener("click", function () {
    link.select();
    if (navigator.clipboard && window.isSecureContext) { navigator.clipboard.writeText(link.value); }
    else { document.execCommand("copy"); }   // plain http on the LAN isn't a "secure context"
  });

  api(STATE_URL).then(function (s) { render(s, true); }).catch(function (e) { flashStatus(e.message); });
  setInterval(poll, POLL_MS);
})();
