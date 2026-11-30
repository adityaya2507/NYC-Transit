import test from 'node:test';
import assert from 'node:assert/strict';
import {STRINGS, STATUS_WORDS, LANGUAGES, t, tn, tStatus, setLang} from './i18n.js';

const placeholders = (text) => [...text.matchAll(/\{(\w+)\}/g)].map((m) => m[1]).sort();

test('every language has every English key, with the same {placeholders}', () => {
  for (const lang of Object.keys(LANGUAGES)) {
    for (const [key, english] of Object.entries(STRINGS.en)) {
      assert.ok(key in STRINGS[lang], `${lang} is missing "${key}"`);
      assert.deepEqual(placeholders(STRINGS[lang][key]), placeholders(english), `${lang} "${key}" placeholders`);
    }
    assert.deepEqual(Object.keys(STRINGS[lang]).filter((k) => !(k in STRINGS.en)), [], `${lang} has keys English doesn't`);
  }
  assert.deepEqual(Object.keys(STATUS_WORDS.es).sort(), Object.keys(STATUS_WORDS.zh).sort());
});

test('fills placeholders, picks plurals, falls back to English', () => {
  setLang('en');
  assert.equal(t('headline.on', {status: 'Delays'}), 'Delays on ');
  assert.equal(tn('elevatorsOut', 1), '1 elevator out');
  assert.equal(tn('elevatorsOut', 3), '3 elevators out');
  setLang('es');
  assert.equal(t('headline.on', {status: tStatus('Delays')}), 'Retrasos en ');
  assert.equal(tn('station.count', 2), '2 estaciones.');
  assert.equal(tStatus('Some brand new MTA status'), 'Some brand new MTA status');
  assert.equal(t('not.a.real.key'), 'not.a.real.key');
  setLang('xx'); // unknown language is ignored
  assert.equal(t('refresh'), 'Actualizar');
  setLang('en');
});
