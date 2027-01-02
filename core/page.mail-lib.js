// Mail is grouped and worded by the Mac's own rules (screens/task-list/mail-lib.js), which is a module: this hands them to page.mail.js.
import * as rules from "./mail-lib.js";

globalThis.mailRules = rules;
if (document.getElementById("list")) draw(); // it may have been drawn before they were here
