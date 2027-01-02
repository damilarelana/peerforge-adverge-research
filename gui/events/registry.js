/* /peerforge-adverge-research/gui/events/registry.js
 * Central event registry for the PeerForge Adverge GUI. Declares the seven
 * supported event types with payload schemas, validates emitted payloads,
 * and offers subscribe/unsubscribe where every subscribe returns a disposer
 * that removes exactly the listener it added. No external dependencies.
 */
(function () {
  "use strict";

  // Payload schemas: field name to expected typeof tag. Fields marked with
  // a trailing "?" are optional; all others are required.
  var EVENT_TYPES = {
    observability_update: {
      service: "string",
      metric: "string",
      value: "number",
      at: "string",
    },
    blackboard_update: {
      board: "string",
      revision: "number",
      author: "string",
    },
    admission_decision: {
      subject: "string",
      decision: "string",
      reason: "string",
    },
    filter_degraded: {
      filter: "string",
      severity: "string",
      detail: "string",
    },
    chaos_fault: {
      fault: "string",
      target: "string",
      enabled: "boolean",
    },
    docs_tutorial_ready: {
      tutorial: "string",
      version: "string",
    },
    test_result: {
      suite: "string",
      passed: "number",
      failed: "number",
    },
  };

  var LISTENERS = {};
  Object.keys(EVENT_TYPES).forEach(function (name) {
    LISTENERS[name] = [];
  });

  function validate(type, payload) {
    var schema = EVENT_TYPES[type];
    if (!schema) {
      return { valid: false, errors: ["unknown event type: " + type] };
    }
    if (payload === null || typeof payload !== "object") {
      return { valid: false, errors: ["payload must be an object"] };
    }
    var errors = [];
    Object.keys(schema).forEach(function (field) {
      var expected = schema[field];
      var value = payload[field];
      if (value === undefined) {
        errors.push("missing field: " + field);
        return;
      }
      if (typeof value !== expected) {
        errors.push("field '" + field + "' must be " + expected);
      }
    });
    return { valid: errors.length === 0, errors: errors };
  }

  // Subscribe to one event type. Returns a disposer that unsubscribes the
  // same listener; calling it twice is safe and has no further effect.
  function subscribe(type, listener) {
    if (!EVENT_TYPES[type]) {
      throw new Error("unknown event type: " + type);
    }
    if (typeof listener !== "function") {
      throw new Error("listener must be a function");
    }
    LISTENERS[type].push(listener);
    var removed = false;
    return function disposer() {
      if (removed) {
        return;
      }
      removed = true;
      var keep = [];
      LISTENERS[type].forEach(function (fn) {
        if (fn !== listener) {
          keep.push(fn);
        }
      });
      LISTENERS[type] = keep;
    };
  }

  function unsubscribe(type, listener) {
    if (!EVENT_TYPES[type]) {
      throw new Error("unknown event type: " + type);
    }
    var keep = [];
    LISTENERS[type].forEach(function (fn) {
      if (fn !== listener) {
        keep.push(fn);
      }
    });
    LISTENERS[type] = keep;
  }

  // Emit validates first; invalid payloads are reported back and never
  // delivered, so listeners only see schema-clean events.
  function emit(type, payload) {
    var check = validate(type, payload);
    if (!check.valid) {
      return { delivered: 0, errors: check.errors };
    }
    var snapshot = LISTENERS[type].slice();
    snapshot.forEach(function (fn) {
      fn(payload);
    });
    return { delivered: snapshot.length, errors: [] };
  }

  function eventTypes() {
    return Object.keys(EVENT_TYPES);
  }

  function listenerCount(type) {
    if (!EVENT_TYPES[type]) {
      throw new Error("unknown event type: " + type);
    }
    return LISTENERS[type].length;
  }

  var api = {
    EVENT_TYPES: EVENT_TYPES,
    validate: validate,
    subscribe: subscribe,
    unsubscribe: unsubscribe,
    emit: emit,
    eventTypes: eventTypes,
    listenerCount: listenerCount,
  };

  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  }
  if (typeof window !== "undefined") {
    window.PeerForgeEvents = api;
  }
})();
