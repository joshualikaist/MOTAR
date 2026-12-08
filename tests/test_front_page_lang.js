'use strict';
// docs/status/lang.js: stored choice wins, browser language is the fallback, a click switches and is remembered,
// and blocked storage does not break the switch. Minimal DOM stubs; no browser.
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const source = fs.readFileSync(path.join(__dirname, '..', 'docs/status/lang.js'), 'utf8');

function element(attrs) {
  return {
    attrs: Object.assign({}, attrs), className: '', parentNode: null,
    getAttribute(k) { return k in this.attrs ? this.attrs[k] : null; },
    setAttribute(k, v) { this.attrs[k] = String(v); },
  };
}

function run(options) {
  const store = Object.assign({}, options.stored || {});
  const html = element({lang: 'en'});
  const buttons = [element({'data-lang-set': 'en'}), element({'data-lang-set': 'ko'})];
  const handlers = {};
  const document = {
    documentElement: html,
    querySelectorAll() { return buttons; },
    addEventListener(type, fn) { handlers[type] = fn; },
  };
  buttons.forEach(b => { b.parentNode = document; });
  const localStorage = options.blocked ? {
    getItem() { throw new Error('blocked'); }, setItem() { throw new Error('blocked'); },
  } : {
    getItem(k) { return k in store ? store[k] : null; }, setItem(k, v) { store[k] = String(v); },
  };
  const sandbox = {document, localStorage, navigator: {language: options.language || 'en-US'}};
  vm.runInNewContext(source, sandbox);
  handlers.DOMContentLoaded();
  return {html, buttons, store, click: b => handlers.click({target: b})};
}

let page = run({language: 'en-US'});
assert.strictEqual(page.html.getAttribute('data-lang'), 'en');
assert.ok(/\bjs\b/.test(page.html.className));
assert.deepStrictEqual(page.buttons.map(b => b.getAttribute('aria-pressed')), ['true', 'false']);

page = run({language: 'ko-KR'});
assert.strictEqual(page.html.getAttribute('data-lang'), 'ko');
assert.strictEqual(page.html.getAttribute('lang'), 'ko');

page = run({language: 'ko-KR', stored: {'motar-lang': 'en'}});
assert.strictEqual(page.html.getAttribute('data-lang'), 'en', 'a stored choice beats the browser language');

page = run({language: 'en-US', stored: {'motar-lang': 'xx'}});
assert.strictEqual(page.html.getAttribute('data-lang'), 'en', 'an unknown stored value is ignored');

page = run({language: 'en-US'});
assert.strictEqual(page.store['motar-lang'], undefined, 'nothing is stored before a click');
page.click(page.buttons[1]);
assert.strictEqual(page.html.getAttribute('data-lang'), 'ko');
assert.strictEqual(page.store['motar-lang'], 'ko');
assert.deepStrictEqual(page.buttons.map(b => b.getAttribute('aria-pressed')), ['false', 'true']);

page = run({language: 'en-US', blocked: true});
page.click(page.buttons[1]);
assert.strictEqual(page.html.getAttribute('data-lang'), 'ko', 'the switch works when storage is blocked');

console.log('MOTAR front page language switch: PASS');
