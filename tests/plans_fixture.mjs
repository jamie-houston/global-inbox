// Ten made-up plans, what somebody presses on each, and what must come out (criterion 6). The Mac's tab (test_plan.mjs) and the
// phone's page (page_check.mjs) are both held against this one list.
// `press`: [part, "OK" | "Change" | "Ask", words] and ["choice", choice, option]; counted from 0. `parts` null: it can't be drawn in parts.
const two = "## Parts\n### The wall\nStrip it.\n### The floor\nSand it.";
const colour = "## Choices\n### Which colour?\n- red (recommended)\n- blue";
const when = "### When?\n- Now\n- Later (next week)";
const plan = (name, text, parts, choices, press, answer) => ({ name, text, parts, choices, press, answer });

export const PLANS = [
  plan("nothing marked", two, ["The wall", "The floor"], [], [], "Approved"),
  plan("a choice left as recommended", `${two}\n\n${colour}`, ["The wall", "The floor"], [["Which colour?", ["red", "blue"]]], [], "Approved. Which colour? red"),
  plan("the other choice picked", `${two}\n\n${colour}\n${when}`, ["The wall", "The floor"], [["Which colour?", ["red", "blue"]], ["When?", ["Now", "Later (next week)"]]],
    [["choice", 0, 1]], "Approved. Which colour? blue. When? Now"),
  plan("every part OK", two, ["The wall", "The floor"], [], [[0, "OK"], [1, "OK"]], "Approved"),
  plan("one to change", two, ["The wall", "The floor"], [], [[0, "OK"], [1, "Change", "oil it too"]], "Change: part 2, change: oil it too"),
  plan("one to change, one asked with no words", `${two}\n\n${colour}`, ["The wall", "The floor"], [["Which colour?", ["red", "blue"]]],
    [[0, "Change", "  only one wall  "], [1, "Ask"], ["choice", 0, 1]], "Change: part 1, change: only one wall; part 2, ask: (no words). Which colour? blue"),
  plan("a heading inside code is none", "## Parts\n### The script\n```\n### not a part\n## Choices\n```\nRun it.", ["The script"], [], [[0, "Ask", "where?"]], "Change: part 1, ask: where?"),
  plan("words above and after", `Why this.\n\n## parts\n### One\nDo it.\n\n## Not here\nThe roof.`, ["One"], [], [[0, "OK"]], "Approved"),
  plan("a table and HTML", "## Parts\n### Costs\n| What | Sum |\n|---|---|\n| paint | 40 |\n\n<script>alert(1)</script>\n### Time\nA day.", ["Costs", "Time"], [], [[1, "Change", "two days"]],
    "Change: part 2, change: two days"),
  plan("two Parts headings: shown whole", `${two}\n\n## Parts\n### Again\nMore.`, null, null, [], "Approved"),
];

export const big = (parts) => `## Parts\n${Array.from({ length: parts }, (_, i) => `### Part ${i + 1}\n${"| a | b |\n|---|---|\n| one long cell of made-up words | two |\n".repeat(8)}`).join("\n")}`;
