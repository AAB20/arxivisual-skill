/* FSRS-4.5 scheduler, default parameters. Mirrors svlib/fsrs.py (tests/test_fsrs.py checks parity).
   Ratings: 1 Again, 2 Hard, 3 Good, 4 Easy. Times are in days (epoch days, float). */
(function (root) {
  "use strict";
  var W = [0.4872, 1.4003, 3.7145, 13.8206, 5.1618, 1.2298, 0.8975, 0.031, 1.6474, 0.1367, 1.0461,
           2.1072, 0.0793, 0.3246, 1.587, 0.2272, 2.8755];
  var DECAY = -0.5, FACTOR = 19 / 81, RETENTION = 0.9, MAX_IVL = 365;
  var STEPS_MIN = {1: 1, 2: 5};

  function clamp(x, lo, hi) { return Math.max(lo, Math.min(hi, x)); }
  function retrievability(elapsed, s) { return s <= 0 ? 0 : Math.pow(1 + FACTOR * elapsed / s, DECAY); }
  function initStability(g) { return Math.max(W[g - 1], 0.1); }
  function initDifficulty(g) { return clamp(W[4] - (g - 3) * W[5], 1, 10); }
  function nextDifficulty(d, g) { return clamp(W[7] * initDifficulty(3) + (1 - W[7]) * (d - W[6] * (g - 3)), 1, 10); }
  function afterSuccess(d, s, r, g) {
    var hard = g === 2 ? W[15] : 1, easy = g === 4 ? W[16] : 1;
    return s * (Math.exp(W[8]) * (11 - d) * Math.pow(s, -W[9]) * (Math.exp(W[10] * (1 - r)) - 1) * hard * easy + 1);
  }
  function afterFailure(d, s, r) {
    return Math.min(W[11] * Math.pow(d, -W[12]) * (Math.pow(s + 1, W[13]) - 1) * Math.exp(W[14] * (1 - r)), s);
  }
  function intervalDays(s) {
    var ivl = s / FACTOR * (Math.pow(RETENTION, 1 / DECAY) - 1);
    // Python's round() is banker's rounding; match it so both schedulers agree exactly.
    var f = Math.floor(ivl), diff = ivl - f;
    var r = diff > 0.5 ? f + 1 : diff < 0.5 ? f : (f % 2 === 0 ? f : f + 1);
    return clamp(r, 1, MAX_IVL);
  }
  function newCard() { return {state: "new", stability: 0, difficulty: 0, reps: 0, lapses: 0, last_review: null, due: null}; }

  function review(card, rating, now) {
    if ([1, 2, 3, 4].indexOf(rating) < 0) throw new Error("rating must be 1-4");
    var c = Object.assign(newCard(), card || {});
    var elapsed = c.last_review == null ? 0 : Math.max(0, now - c.last_review);
    if (c.state === "new") {
      c.stability = initStability(rating);
      c.difficulty = initDifficulty(rating);
      c.state = rating <= 2 ? "learning" : "review";
    } else {
      var r = retrievability(elapsed, c.stability);
      c.difficulty = nextDifficulty(c.difficulty, rating);
      if (rating === 1) {
        c.stability = afterFailure(c.difficulty, c.stability, r);
        if (c.state === "review") c.lapses += 1;
        c.state = "relearning";
      } else {
        c.stability = afterSuccess(c.difficulty, c.stability, r, rating);
        c.state = "review";
      }
    }
    c.reps += 1;
    c.last_review = now;
    c.due = (c.state === "learning" || c.state === "relearning")
      ? now + (STEPS_MIN[rating] || 10) / 1440
      : now + intervalDays(c.stability);
    return c;
  }

  function bucket(card, now) {
    if (!card || !card.state || card.state === "new") return "new";
    var b;
    if ((card.lapses || 0) >= 2 || (card.difficulty || 0) >= 8) b = "difficult";
    else if (card.state === "learning" || card.state === "relearning") b = "learning";
    else if ((card.stability || 0) >= 21) b = "mastered";
    else b = "review";
    if (card.due != null && card.due <= now && b !== "difficult") return "due";
    return b;
  }

  /* Preview of the next interval for each rating, for the buttons. */
  function preview(card, now) {
    var out = {};
    [1, 2, 3, 4].forEach(function (g) { out[g] = review(card, g, now).due - now; });
    return out;
  }

  var api = {review: review, bucket: bucket, preview: preview, retrievability: retrievability,
             newCard: newCard, intervalDays: intervalDays, W: W};
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.FSRS = api;
})(this);
