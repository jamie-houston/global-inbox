// Ten made-up plans, what somebody presses on each, and what must come out (criterion 6). The Mac's tab (test_plan.mjs) and the
// phone's page (page_check.mjs) are both held against this one list.
// `press`: [part, note] and ["choice", choice, option]; counted from 0.
// `approve` and `feedback`: the words of the two buttons; `feedback` nothing: there is nothing typed, so it sends nothing. `parts` null: it can't be drawn in parts.
const two = "## Parts\n### The wall\nStrip it.\n### The floor\nSand it.";
const colour = "## Choices\n### Which colour?\n- red (recommended)\n- blue";
const when = "### When?\n- Now\n- Later (next week)";
const plan = (name, text, parts, choices, press, approve, feedback = null) => ({ name, text, parts, choices, press, approve, feedback });

export const PLANS = [
  plan("nothing marked", two, ["The wall", "The floor"], [], [], "Approved"),
  plan("a choice left as recommended", `${two}\n\n${colour}`, ["The wall", "The floor"], [["Which colour?", ["red", "blue"]]], [], "Approved. Which colour? red"),
  plan("the other choice picked", `${two}\n\n${colour}\n${when}`, ["The wall", "The floor"], [["Which colour?", ["red", "blue"]], ["When?", ["Now", "Later (next week)"]]],
    [["choice", 0, 1]], "Approved. Which colour? blue. When? Now"),
  plan("a note opened and left empty", two, ["The wall", "The floor"], [], [[0], [1, "  "]], "Approved"),
  plan("a note at a part", two, ["The wall", "The floor"], [], [[1, "oil it too"]], "Approved. Changes: part 2: oil it too", "part 2: oil it too"),
  plan("one note, one empty, a choice picked", `${two}\n\n${colour}`, ["The wall", "The floor"], [["Which colour?", ["red", "blue"]]],
    [[0, "  only one wall  "], [1], ["choice", 0, 1]], "Approved. Which colour? blue. Changes: part 1: only one wall", "part 1: only one wall. Which colour? blue"),
  plan("a heading inside code is none", "## Parts\n### The script\n```\n### not a part\n## Choices\n```\nRun it.", ["The script"], [], [[0, "where?"]], "Approved. Changes: part 1: where?", "part 1: where?"),
  plan("words above and after", `Why this.\n\n## parts\n### One\nDo it.\n\n## Not here\nThe roof.`, ["One"], [], [], "Approved"),
  plan("a table and HTML", "## Parts\n### Costs\n| What | Sum |\n|---|---|\n| paint | 40 |\n\n<script>alert(1)</script>\n### Time\nA day.", ["Costs", "Time"], [], [[1, "two days"]],
    "Approved. Changes: part 2: two days", "part 2: two days"),
  plan("two Parts headings: shown whole", `${two}\n\n## Parts\n### Again\nMore.`, null, null, [], "Approved"),
];

export const big = (parts) => `## Parts\n${Array.from({ length: parts }, (_, i) => `### Part ${i + 1}\n${"| a | b |\n|---|---|\n| one long cell of made-up words | two |\n".repeat(8)}`).join("\n")}`;
