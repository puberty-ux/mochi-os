// Behaviour tests for Mochi's polkit rules: who gets what without a password.
// Usage: node tests/test_polkit.js   (run from the repo root)
"use strict";
const fs = require("fs");
const vm = require("vm");

function loadRules(file) {
    const rules = [];
    const polkit = {
        Result: { YES: "yes", NO: "no", AUTH_ADMIN: "auth_admin", AUTH_ADMIN_KEEP: "auth_admin_keep", NOT_HANDLED: undefined },
        addRule: (fn) => rules.push(fn),
        log: () => {},
    };
    vm.runInNewContext(fs.readFileSync(file, "utf8"), { polkit }, { filename: file });
    return (action, subject) => {
        for (const rule of rules) {
            const result = rule(action, subject);
            if (result !== undefined) return result;
        }
        return "not handled";
    };
}

const action = (id, details = {}) => ({ id, lookup: (k) => details[k] });
const subject = ({ wheel = true, local = true, active = true, user = "mochi" } = {}) => ({
    user, local, active, isInGroup: (g) => g === "wheel" && wheel,
});

let failures = 0;
function expect(name, got, want) {
    if (got === want) {
        console.log(`ok   ${name}`);
    } else {
        failures++;
        console.log(`FAIL ${name}: got ${got}, want ${want}`);
    }
}

const ai = loadRules("rootfs/etc/polkit-1/rules.d/50-mochi-ai.rules");
const units = "org.freedesktop.systemd1.manage-units";
expect("AI: admin at the PC starts the engine", ai(action(units, { unit: "ollama.service", verb: "start" }), subject()), "yes");
expect("AI: admin at the PC stops the engine", ai(action(units, { unit: "ollama.service", verb: "stop" }), subject()), "yes");
expect("AI: cannot disable the engine without a password", ai(action(units, { unit: "ollama.service", verb: "disable" }), subject()), "not handled");
expect("AI: other services still ask", ai(action(units, { unit: "sshd.service", verb: "start" }), subject()), "not handled");
expect("AI: non-admin still asks", ai(action(units, { unit: "ollama.service", verb: "start" }), subject({ wheel: false })), "not handled");
expect("AI: remote (ssh) user still asks", ai(action(units, { unit: "ollama.service", verb: "start" }), subject({ local: false })), "not handled");
expect("AI: drivers are not covered", ai(action("org.mochi.drivers.install"), subject()), "not handled");

const lowram = loadRules("rootfs/etc/polkit-1/rules.d/50-mochi-lowram.rules");
expect("Low-RAM: admin at the PC", lowram(action("org.mochi.lowram"), subject()), "yes");
expect("Low-RAM: logged-in elsewhere (inactive)", lowram(action("org.mochi.lowram"), subject({ active: false })), "not handled");

if (process.argv[2]) {   // the live-USB installer rule, extracted by run-checks
    const live = loadRules(process.argv[2]);
    expect("live USB: installer opens without a password",
        live(action("org.fedoraproject.pkexec.liveinst"), subject({ user: "liveuser" })), "yes");
    expect("live USB: other root programs still ask",
        live(action("org.freedesktop.policykit.exec", { program: "/usr/bin/bash" }), subject({ user: "liveuser" })), "not handled");
    expect("live USB: only the live user",
        live(action("org.fedoraproject.pkexec.liveinst"), subject({ user: "guest" })), "not handled");
}

console.log(failures ? `${failures} failed` : "all polkit rules behave");
process.exit(failures ? 1 : 0);
