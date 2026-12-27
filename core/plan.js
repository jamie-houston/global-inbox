// A plan's text by its parts, and the words of an answer to it. One copy for the phone's page, which
// loads it as a plain script, and the Mac's Overview tab (screens/task-list/lib-plan.js is a link here; the install makes it a real file):
// so it imports and exports nothing, and leaves what it offers in `planRules`.
(() => {
  "use strict";
  const FENCE = /^\s*```/;

  /** The text cut at its headings of this depth: [[heading or null, what is under it]]. A heading inside a code block is none. */
  function split(text, depth) {
    const mark = new RegExp(`^#{${depth}}\\s+(.*?)\\s*$`), out = [[null, []]];
    let code = false;
    for (const line of String(text).split("\n")) {
      if (FENCE.test(line)) code = !code;
      const m = !code && line.match(mark);
      if (m) out.push([m[1], []]);
      else out[out.length - 1][1].push(line);
    }
    return out.map(([head, lines]) => [head, lines.join("\n").trim()]);
  }

  /** A plan in the form the page can mark part by part: `## Parts` with a `###` line for each, and `## Choices` with a `###` question and its
   *  `-` answers, the recommended one first. null: it isn't written so, and is shown whole. */
  function inParts(text) {
    const top = split(text, 2), find = (name) => top.filter(([h]) => h && h.toLowerCase() === name);
    const inPart = find("parts"), inChoices = find("choices");
    if (inPart.length !== 1 || inChoices.length > 1) return null; // whatever can't be drawn is never left out: a second heading here, words there
    const [[, above], ...parts] = split(inPart[0][1], 3);
    if (above || !parts.length) return null;
    let choices = [];
    if (inChoices.length) {
      const [[, before], ...questions] = split(inChoices[0][1], 3);
      choices = questions.map(([q, body]) => [q, body.split("\n").filter((l) => l.trim()).map((l) => l.match(/^[-*]\s+(.+?)\s*$/)?.[1])]);
      // only answers under a question, two or more, and no other than the first called the recommended one
      if (before || !choices.length || choices.some(([, o]) => o.length < 2 || o.includes(undefined) || o.slice(1).some((x) => /\(recommended\b/i.test(x)))) return null;
      for (const [, o] of choices) o[0] = o[0].replace(/\s*\(recommended\)/i, "");
    }
    const rest = top.filter(([h, body]) => !(h && ["parts", "choices"].includes(h.toLowerCase())) && (h || body)).map(([h, body]) => (h ? `## ${h}\n\n${body}` : body)).join("\n\n");
    return { parts, choices, rest };
  }

  const KEEPS = "What you type is kept until you send it."; // under the plan's button, on both screens

  /** What the person marked on a plan in parts: `mine(i)` is "OK", "Change", "Ask" or nothing, `words(i)` what they typed there, and
   *  `chosen(i)` the answer picked for choice i (nothing: the first, which is the recommended one). -> the bar's words, its small lines `notes`
   *  and its button `label` with the `answer`. Once something is marked Change or Ask there can be a second button, `approveLabel`: `approve` is its
   *  answer, a yes with what was typed in it. `lead`: that one is the main button. `missing`: a part marked Change has no words, and neither goes. */
  function planReply(form, mine, words, chosen) {
    const marked = form.parts.map((_, i) => mine(i));
    const n = (word) => marked.filter((m) => m === word).length, changes = n("Change"), asked = n("Ask"), ok = n("OK");
    const chose = form.choices.map(([q, o], i) => `. ${q} ${o[chosen(i) ?? 0]}`).join("");
    const mineOf = form.choices.filter((_, i) => chosen(i) !== undefined).length;
    const picked = mineOf ? ` Choices picked: ${mineOf} of ${form.choices.length}.` : "";
    if (!changes && !asked) return { words: (ok ? `${ok} of ${form.parts.length} marked OK` : "Nothing marked: all parts are OK as written") + (picked && `.${picked}`), label: "Approve all", answer: `Approved${chose}`, notes: [KEEPS] };
    const back = marked.map((m, i) => (m === "Change" || m === "Ask" ? `part ${i + 1}, ${m.toLowerCase()}: ${(words(i) ?? "").trim() || "(no words)"}` : "")).filter(Boolean).join("; ");
    const count = [changes && `${changes} to change`, asked && `${asked} asked`].filter(Boolean).join(", ");
    const typed = (word) => marked.map((m, i) => (m === word && (words(i) ?? "").trim() ? `part ${i + 1}, ${word.toLowerCase()}: ${words(i).trim()}` : "")).filter(Boolean).join("; ");
    const questions = typed("Ask"), asking = questions && `. Questions: ${questions}`;
    if (changes) {
      const empty = marked.map((m, i) => (m === "Change" && !(words(i) ?? "").trim() ? `part ${i + 1}` : "")).filter(Boolean);
      return { words: `${count}. The rest is OK.${picked}`, label: "Send answers", answer: `Change: ${back}${chose}`, approveLabel: "Approve with my changes",
        approve: `Approved${chose}. Changes: ${typed("Change")}${asking}`, lead: true, notes: ["Send answers sends your marks and notes. It isn't a yes yet.", KEEPS],
        ...(empty.length && { missing: `Write what should change in ${empty.join(" and ")} first` }) };
    }
    return { words: `${count}. Approve says yes now${questions && ", and your questions go with it"}.${picked}`, label: "Send my questions", answer: `Change: ${back}${chose}`,
      approveLabel: "Approve", approve: `Approved${chose}${asking}`, notes: [KEEPS] };
  }

  /** A card's text as lines to draw: [{mark, text}], with {gap: true} for an empty one. `mark`: a step's number or a bullet's dot, "" for none. */
  function cardLines(text) {
    const out = [];
    for (const raw of String(text ?? "").split("\n")) {
      if (!raw.trim()) {
        if (out.length && !out[out.length - 1].gap) out.push({ gap: true });
        continue;
      }
      for (const line of unpack(raw.trim())) {
        const m = line.match(/^(\d{1,2}[.)]|[-*•·])\s+(.*)$/);
        out.push(m ? { mark: /\d/.test(m[1]) ? m[1] : "•", text: m[2] } : { mark: "", text: line });
      }
    }
    if (out.length && out[out.length - 1].gap) out.pop();
    return out;
  }

  /** A card saved as one long paragraph: each bold label, and each step counted from 1, begins a line of its own. */
  function unpack(line) {
    if (line.length < 160) return [line];
    return line.split(/(?<=[.?!:)])\s+(?=\*\*[^*]{1,60}:\*\*)/).flatMap((part) => {
      const at = [0];
      // the first step follows a sentence's end; the next ones may follow a command, which has none
      for (const m of part.matchAll(/\s(\d{1,2})\.\s+(?=[A-Z*])/g)) if (+m[1] === at.length && (at.length > 1 || /[.?!:)]\s*$/.test(part.slice(0, m.index)))) at.push(m.index);
      return at.length < 3 ? [part] : at.map((from, i) => part.slice(from, at[i + 1]).trim()); // a list has two steps at least
    });
  }

  globalThis.planRules = { FENCE, split, inParts, planReply, cardLines };
})();
