import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

const listeners = new Map();
let focused = 0;
const background = {closest: () => null};
const input = {closest: () => input};
const body = {};
const search = {disabled: false, getClientRects: () => [{}], focus: () => focused++};
const document = {
    body, documentElement: {}, activeElement: body,
    querySelector: () => null,
    getElementById: () => search,
    addEventListener: (type, listener, capture) => {
        if (type === 'keydown' && capture) listeners.set('pageTab', listener);
    },
};
vm.runInNewContext(fs.readFileSync(new URL('../assets/hover.js', import.meta.url), 'utf8'), {document, setTimeout});
const handle = listeners.get('pageTab');
function event(overrides = {}) {
    return {key: 'Tab', prevented: false, preventDefault() {this.prevented = true;}, ...overrides};
}
for (const active of [body, background]) {
    document.activeElement = active;
    const e = event();
    const before = focused;
    handle(e);
    assert.equal(focused, before + 1);
    assert.equal(e.prevented, true);
}
document.activeElement = input;
let e = event();
handle(e);
assert.equal(e.prevented, false, 'Normal tabbing from controls must remain native');
document.activeElement = body;
for (const overrides of [{shiftKey:true}, {ctrlKey:true}, {metaKey:true}, {altKey:true}, {isComposing:true}, {key:'Enter'}, {defaultPrevented:true}]) {
    e = event(overrides);
    handle(e);
    assert.equal(e.prevented, false);
}
document.querySelector = () => ({});
e = event();handle(e);
assert.equal(e.prevented, false, 'Modal focus must remain inside the dialog');
document.querySelector = () => null;
search.disabled = true;
e = event();handle(e);
assert.equal(e.prevented, false);
search.disabled = false;
search.getClientRects = () => [];
e = event();handle(e);
assert.equal(e.prevented, false);
console.log('Search Tab focus: page/background entry, native control tabbing, modifiers, dialogs and hidden inputs verified.');
