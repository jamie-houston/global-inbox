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

  const KEEPS = "What you type is kept until you send it."; // under the plan's buttons, on both screens

  /** The words of a press on a plan. `words(i)`: the note typed at part i ("" or nothing: none), `chosen(i)` the answer picked for
   *  choice i (nothing: the first, which is the recommended one), `whole`: what is typed for the plan as a whole. Notes go with either button.
   *  -> the bar's words and `notes`, `label` with `approve` (a yes, what was typed in it) and `feedback` (never a yes; "": nothing typed). */
  function planReply(form, words, chosen, whole = "") {
    const parts = form ? form.parts : [], choices = form ? form.choices : [];
    const notes = parts.map((_, i) => ((words(i) ?? "").trim() ? `part ${i + 1}: ${words(i).trim()}` : "")).filter(Boolean);
    const all = [...notes, whole.trim()].filter(Boolean).join("; ");
    const chose = choices.map(([q, o], i) => `. ${q} ${o[chosen(i) ?? 0]}`).join("");
    const picked = choices.map(([q, o], i) => (chosen(i) === undefined ? "" : `. ${q} ${o[chosen(i)]}`)).filter(Boolean);
    const said = [notes.length && `${notes.length} of ${parts.length} parts have a note.`, picked.length && `Choices picked: ${picked.length} of ${choices.length}.`];
    return { words: said.filter(Boolean).join(" ") || (form ? "No notes: all parts are OK as written" : "Read it to the end, then approve"), notes: [KEEPS],
      label: "Approve", approve: `Approved${chose}${all && `. Changes: ${all}`}`, feedback: all && `${all}${picked.join("")}` };
  }

  /** A text cut at its ``` marks: [{code, text}]. A block is as typed, less the indent of the mark above it; a mark never closed is words. */
  function blocks(text) {
    if (!String(text ?? "").includes("```")) return String(text ?? "").trim() ? [{ code: false, text: String(text) }] : [];
    const lines = String(text).split("\n"), out = [];
    let from = 0;
    const said = (to) => { const words = lines.slice(from, to).join("\n"); if (words.trim()) out.push({ code: false, text: words }); };
    for (let i = 0; i < lines.length; i++) {
      const mark = lines[i].match(/^(\s*)```[^`]*$/);
      if (!mark) continue;
      let end = i + 1;
      while (end < lines.length && !/^\s*```\s*$/.test(lines[end])) end++;
      if (end === lines.length) break;
      said(i);
      out.push({ code: true, text: lines.slice(i + 1, end).map((l) => (l.startsWith(mark[1]) ? l.slice(mark[1].length) : l)).join("\n") });
      from = (i = end) + 1;
    }
    said(lines.length);
    return out;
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

  globalThis.planRules = { FENCE, split, inParts, planReply, cardLines, blocks };
})();
