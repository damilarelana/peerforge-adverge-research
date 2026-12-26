/* Absolute path: /opt/peerforge
 * Multi-tab synchronisation for the PeerForge console. Tabs elect one
 * leader over BroadcastChannel "peerforge-tab-sync": the lowest tab id
 * wins, heartbeats advertise liveness, and a dead-leader timeout
 * triggers re-election. Only the leader owns an EventSource; it
 * broadcasts each payload and followers render from broadcasts via the
 * onPayload callback. When BroadcastChannel is absent (older browsers,
 * disabled contexts) the module takes an explicit single-tab fallback:
 * it opens the EventSource directly in this tab and reports
 * mode "single-tab" through getState() plus a console notice, so the
 * fallback is documented at runtime rather than silent.
 * No external dependencies; browser natives only.
 */
(function () {
  "use strict";

  var CHANNEL_NAME = "peerforge-tab-sync";
  var HEARTBEAT_MS = 1500;
  var DEAD_LEADER_MS = 4000;
  var ELECTION_JITTER_MS = 250;

  function makeTabId() {
    var rand = Math.floor(Math.random() * 0xffffffff).toString(16);
    while (rand.length < 8) {
      rand = "0" + rand;
    }
    return Date.now().toString(36) + "-" + rand;
  }

  function createSync(options) {
    var opts = options || {};
    var streamPath = opts.streamPath || "/api/v3/console/stream";
    var onPayload = typeof opts.onPayload === "function" ? opts.onPayload : function () {};
    var onMode = typeof opts.onMode === "function" ? opts.onMode : function () {};

    var state = {
      tabId: makeTabId(),
      mode: "starting",
      leaderId: null,
      peers: {},
      channel: null,
      source: null,
      heartbeatTimer: null,
      electionTimer: null,
      disposed: false
    };

    function setMode(mode, leaderId) {
      state.mode = mode;
      state.leaderId = leaderId === undefined ? state.leaderId : leaderId;
      try {
        onMode(state.mode, state.leaderId);
      } catch (err) {
        void err;
      }
    }

    function closeSource() {
      if (state.source) {
        try {
          state.source.close();
        } catch (err) {
          void err;
        }
        state.source = null;
      }
    }

    function openSource() {
      closeSource();
      var source = null;
      try {
        source = new EventSource(streamPath);
      } catch (err) {
        onPayload({ error: "EventSource construction failed", singleTab: state.mode === "single-tab" });
        return;
      }
      source.addEventListener("message", function (evt) {
        var payload = null;
        try {
          payload = JSON.parse(evt.data);
        } catch (err) {
          onPayload({ error: "unparseable frame", raw: evt.data });
          return;
        }
        if (state.mode === "leader" && state.channel) {
          try {
            state.channel.postMessage({ type: "payload", from: state.tabId, data: payload });
          } catch (err) {
            void err;
          }
        }
        onPayload(payload);
      });
      source.addEventListener("error", function () {
        onPayload({ error: "stream interrupted" });
      });
      state.source = source;
    }

    function livePeers() {
      var now = Date.now();
      var ids = [state.tabId];
      Object.keys(state.peers).forEach(function (id) {
        if (now - state.peers[id] <= DEAD_LEADER_MS) {
          ids.push(id);
        }
      });
      ids.sort();
      return ids;
    }

    function evaluateLeadership() {
      if (state.disposed || !state.channel) {
        return;
      }
      var contenders = livePeers();
      var winner = contenders[0];
      if (winner === state.tabId) {
        if (state.mode !== "leader") {
          setMode("leader", winner);
          openSource();
        }
      } else {
        if (state.mode === "leader") {
          closeSource();
        }
        if (state.mode !== "follower" || state.leaderId !== winner) {
          setMode("follower", winner);
        }
      }
    }

    function sendHeartbeat() {
      if (state.disposed || !state.channel) {
        return;
      }
      try {
        state.channel.postMessage({ type: "heartbeat", id: state.tabId, ts: Date.now() });
      } catch (err) {
        void err;
      }
    }

    function startSingleTabFallback(reason) {
      setMode("single-tab", state.tabId);
      try {
        console.info("[peerforge-tab-sync] BroadcastChannel unavailable (" + reason + "); explicit single-tab fallback active.");
      } catch (err) {
        void err;
      }
      openSource();
    }

    function dispose() {
      state.disposed = true;
      if (state.heartbeatTimer) {
        window.clearInterval(state.heartbeatTimer);
        state.heartbeatTimer = null;
      }
      if (state.electionTimer) {
        window.clearInterval(state.electionTimer);
        state.electionTimer = null;
      }
      if (state.channel) {
        try {
          state.channel.postMessage({ type: "bye", id: state.tabId });
          state.channel.close();
        } catch (err) {
          void err;
        }
        state.channel = null;
      }
      closeSource();
      try {
        window.removeEventListener("beforeunload", dispose);
      } catch (err) {
        void err;
      }
    }

    function init() {
      if (typeof window.BroadcastChannel === "undefined") {
        startSingleTabFallback("missing BroadcastChannel");
        window.addEventListener("beforeunload", dispose);
        return state;
      }
      var channel = null;
      try {
        channel = new BroadcastChannel(CHANNEL_NAME);
      } catch (err) {
        startSingleTabFallback("constructor threw");
        window.addEventListener("beforeunload", dispose);
        return state;
      }
      state.channel = channel;
      channel.onmessage = function (evt) {
        var msg = evt && evt.data;
        if (!msg || typeof msg !== "object") {
          return;
        }
        if (msg.type === "heartbeat" && msg.id && msg.id !== state.tabId) {
          state.peers[msg.id] = Date.now();
        } else if (msg.type === "bye" && msg.id) {
          delete state.peers[msg.id];
        } else if (msg.type === "payload" && msg.from !== state.tabId) {
          onPayload(msg.data);
        }
        evaluateLeadership();
      };
      sendHeartbeat();
      state.heartbeatTimer = window.setInterval(sendHeartbeat, HEARTBEAT_MS);
      state.electionTimer = window.setInterval(evaluateLeadership, HEARTBEAT_MS + ELECTION_JITTER_MS);
      window.setTimeout(evaluateLeadership, ELECTION_JITTER_MS);
      window.addEventListener("beforeunload", dispose);
      return state;
    }

    function getState() {
      return {
        tabId: state.tabId,
        mode: state.mode,
        leaderId: state.leaderId,
        peerCount: livePeers().length - 1,
        channel: CHANNEL_NAME,
        streamPath: streamPath
      };
    }

    init();

    return {
      getState: getState,
      dispose: dispose
    };
  }

  window.PeerForgeTabSync = {
    CHANNEL: CHANNEL_NAME,
    create: createSync,
    createSync: createSync
  };
})();
