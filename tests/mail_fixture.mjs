// Made-up mail for the Mail word of "Needs me": the same list test_email.mjs uses for the old panel.
export const item = (id, group, level, rec, type, extra = {}) => ({ id, group, level, rec, type, title: `Subject ${id}`,
  detail: `detail ${id}`, link: `https://mail.google.com/mail/u/0/#all/${id}`, added: "2026-12-19T10:00:00",
  sent: "2026-12-19T09:00:00+00:00", summary: "", why: "", addr: `${id}@example.com`, sender: id,
  unsub: { kind: "none", done: false }, ...extra });
export const ITEMS = [
  item("bank", "followup", "now", "task", "account"),
  item("school", "followup", "know", "read", "other"),
  item("dated:form", "dated", "know", "made", "account", { detail: "due Friday" }),
  item("form", "followup", "know", "task", "other"),
  item("shop1", "archived", "routine", "archive", "promo", { addr: "shop@example.com", title: "Sale 1",
    unsub: { kind: "oneclick", done: false } }),
  item("shop2", "archived", "routine", "archive", "promo", { addr: "shop@example.com", title: "Last chance" }),
  item("deal", "archived", "routine", "archive", "promo"),
  item("cafe", "archived", "routine", "archive", "receipt"),
  item("gas", "archived", "routine", "archive", "receipt"),
  item("feed", "delete", "routine", "trash", "other"),
  item("feed2", "delete", "routine", "trash", "other"),
  item("chore", "followup", "routine", "task", "receipt"),
  item("chore2", "followup", "routine", "task", "receipt"),
  item("old", "archived", "routine", "archive", ""),
  item("urgent", "archived", "now", "archive", "receipt"),
  item("thread1", "archived", "routine", "archive", "delivery", { link: "https://mail.google.com/x", title: "Parcel 12 sent" }),
  item("thread2", "archived", "routine", "trash", "delivery", { link: "https://mail.google.com/x", title: "Parcel 13 sent" }),
];
export const answer = (items) => ({ groups: ["followup", "delete", "archived", "dated"]
  .map((group) => ({ group, items: items.filter((i) => i.group === group).map(({ group: _, ...i }) => i) })) });
