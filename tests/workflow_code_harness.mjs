import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const workflow = JSON.parse(
  fs.readFileSync(path.join(root, 'workflows', 'stubhub-event-watch.json'), 'utf8')
);
const node = workflow.nodes.find((item) => item.type === 'n8n-nodes-base.code');
assert.ok(node, 'workflow must contain the Code node');
assert.equal(node.name, 'Compare event snapshot');
const code = node.parameters.jsCode;

const realRows = JSON.parse(
  fs.readFileSync(path.join(root, 'examples', 'real-run.json'), 'utf8')
);
const baseEvent = realRows[0];
const secondEvent = realRows[1];

const settings = {
  category: 'mlb',
  searchQuery: '',
  location: '',
  maxItems: 10,
  maxPages: 1,
  includeSoldOut: false,
  keywordFilter: '',
  excludeKeyword: '',
  withinDays: 0,
  slackWebhookUrl: 'https://hooks.slack.com/services/REPLACE/WITH/YOUR/WEBHOOK',
};

function runCode(input, staticData, config = settings) {
  const $input = { all: () => input.map((json) => ({ json })) };
  const $getWorkflowStaticData = (scope) => {
    assert.equal(scope, 'global');
    return staticData;
  };
  const $ = (name) => {
    assert.equal(name, 'Set watch settings');
    return { first: () => ({ json: config }) };
  };
  const fn = new Function('$input', '$getWorkflowStaticData', '$', code);
  return fn($input, $getWorkflowStaticData, $);
}

function pad(value) {
  return String(value).padStart(2, '0');
}

function isoPlusDays(days) {
  const now = new Date();
  const base = Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate());
  const date = new Date(base + days * 86400000);
  return {
    iso: `${date.getUTCFullYear()}-${pad(date.getUTCMonth() + 1)}-${pad(date.getUTCDate())}`,
    year: date.getUTCFullYear(),
    month: date.getUTCMonth() + 1,
    day: date.getUTCDate(),
  };
}

function makeEvent(id, daysFromToday) {
  const date = isoPlusDays(daysFromToday);
  return {
    event_name: `Sat\nTest Event ${id}`,
    url: `https://www.stubhub.com/test-venue-tickets-${date.month}-${date.day}-${date.year}/event/${id}/`,
    date: {
      text: `Test ${date.month}/${date.day}`,
      month: date.month,
      day: date.day,
      year: date.year,
      time: '7:00 PM',
      is_tba: false,
    },
    venue: null,
    city: null,
    state: null,
    country: 'USA',
    category: 'concerts',
    source: 'stubhub',
    scraped_at: '2026-12-18T08:00:00.000000',
  };
}

// First run: every returned event is new, cleaned and stored in workflow static data.
const state = {};
let out = runCode([realRows], state);
assert.equal(out.length, 1);
assert.equal(out[0].json.count, 5);
assert.equal(out[0].json.new_count, 5);
assert.equal(out[0].json.updated_count, 0);
assert.equal(out[0].json.removed_count, 0);
assert.equal(out[0].json.subject, 'StubHub event update: 5 new');
assert.equal(out[0].json.watch_key, 'category:mlb|location:');
assert.equal(out[0].json.slackWebhookUrl, settings.slackWebhookUrl);
assert.equal(out[0].json.changes.length, 5);
const first = out[0].json.changes[0];
assert.equal(first.change_type, 'new');
assert.equal(first.event_id, '161965326');
assert.equal(first.event_name, 'Philadelphia Phillies at Washington Nationals (Home Opener)');
assert.equal(first.url, 'https://www.stubhub.com/washington-nationals-washington-tickets-3-25-2027/event/161965326/');
assert.equal(first.event_date, '2027-03-25');
assert.equal(first.date_text, 'Mar 25');
assert.equal(first.time, '4:05 PM');
assert.equal(first.is_tba, false);
assert.equal(first.venue, '');
assert.equal(first.city, '');
assert.equal(first.state, '');
assert.equal(first.country, 'USA');
assert.equal(first.category, 'mlb');
assert.equal(first.source, 'stubhub');
assert.equal(first.watch_key, 'category:mlb|location:');
assert.ok(out[0].json.digest.includes('Philadelphia Phillies at Washington Nationals (Home Opener) (new)'));
assert.ok(out[0].json.digest.includes('2027-03-25 4:05 PM | USA | mlb | 161965326'));
assert.ok(out[0].json.digest.includes('Event page: https://www.stubhub.com/washington-nationals-washington-tickets-3-25-2027/event/161965326/'));
assert.ok(out[0].json.digest.includes('Powered by https://apify.com/benthepythondev/stubhub-scraper'));
assert.ok(!out[0].json.digest.includes('\nThu\n'));
assert.equal(Object.keys(state.stubhubEventsSeen).length, 5);
assert.equal(state.stubhubEventsSeen['161965326'].event_name, 'Philadelphia Phillies at Washington Nationals (Home Opener)');
assert.equal(state.stubhubEventsSeen['161965326'].watch_key, 'category:mlb|location:');
assert.equal(state.stubhubEventsSeen['161965326'].event_date, '2027-03-25');
assert.ok(state.stubhubEventsSeen['161965326'].first_seen);
assert.ok(state.stubhubEventsSeen['161965326'].last_seen);

// Second run with the same rows returns no items, so Slack and Sheets are skipped.
assert.deepEqual(runCode([realRows], state), []);
assert.equal(Object.keys(state.stubhubEventsSeen).length, 5);

// A changing tracking query string does not change the canonical URL or trigger an update.
const trackedRow = {
  ...baseEvent,
  url: `${baseEvent.url.split('/?')[0]}/?qid=abc&ut=xyz`,
  scraped_at: '2026-12-19T08:00:00.000000',
};
assert.deepEqual(runCode([[trackedRow, secondEvent, realRows[2], realRows[3], realRows[4]]], state), []);

// A new event ID appears: only that event is reported, with tracking params removed.
const newEvent = {
  ...baseEvent,
  event_name: 'Wed\nTest New Event',
  url: 'https://www.stubhub.com/test-city-test-venue-tickets-4-15-2027/event/999001/?qid=tracking&index=stubhub-v2',
  scraped_at: '2026-12-18T08:00:00.000000',
};
out = runCode([[...realRows, newEvent]], state);
assert.equal(out.length, 1);
assert.equal(out[0].json.count, 1);
assert.equal(out[0].json.new_count, 1);
assert.equal(out[0].json.subject, 'StubHub event update: 1 new');
assert.equal(out[0].json.changes[0].event_id, '999001');
assert.equal(out[0].json.changes[0].event_name, 'Test New Event');
assert.equal(out[0].json.changes[0].url, 'https://www.stubhub.com/test-city-test-venue-tickets-4-15-2027/event/999001/');
assert.equal(out[0].json.changes[0].event_date, '2027-04-15');
assert.ok(out[0].json.digest.includes('Test New Event (new)'));
assert.ok(!out[0].json.digest.includes('qid=tracking'));

// A changed start time is reported as updated with the old value.
const updatedEvent = {
  ...baseEvent,
  date: { ...baseEvent.date, time: '7:10 PM' },
  scraped_at: '2026-12-20T08:00:00.000000',
};
const updatedRows = realRows.map((row) => (row.url === baseEvent.url ? updatedEvent : row));
out = runCode([[...updatedRows, newEvent]], state);
assert.equal(out.length, 1);
assert.equal(out[0].json.count, 1);
assert.equal(out[0].json.updated_count, 1);
assert.equal(out[0].json.subject, 'StubHub event update: 1 updated');
assert.equal(out[0].json.changes[0].change_type, 'updated');
assert.deepEqual(out[0].json.changes[0].changed_fields, ['time']);
assert.equal(out[0].json.changes[0].previous.time, '4:05 PM');
assert.ok(out[0].json.digest.includes('updated: time 4:05 PM -> 7:10 PM'));
assert.equal(state.stubhubEventsSeen['161965326'].time, '7:10 PM');

// An event that disappears from a complete result is reported as removed and returns as new later.
const removalState = {};
assert.equal(runCode([[baseEvent, secondEvent]], removalState)[0].json.count, 2);
out = runCode([[baseEvent]], removalState);
assert.equal(out.length, 1);
assert.equal(out[0].json.count, 1);
assert.equal(out[0].json.removed_count, 1);
assert.equal(out[0].json.subject, 'StubHub event update: 1 removed');
assert.equal(out[0].json.changes[0].change_type, 'removed');
assert.equal(out[0].json.changes[0].event_id, '161965343');
assert.ok(out[0].json.digest.includes('Philadelphia Phillies at Washington Nationals (removed)'));
assert.ok(!('161965343' in removalState.stubhubEventsSeen));
out = runCode([[baseEvent, secondEvent]], removalState);
assert.equal(out[0].json.count, 1);
assert.equal(out[0].json.changes[0].event_id, '161965343');
assert.equal(out[0].json.changes[0].change_type, 'new');

// A capped run (rows == maxItems) and an empty run never report removals.
const cappedState = {};
runCode([[baseEvent, secondEvent]], cappedState);
assert.deepEqual(runCode([[baseEvent]], cappedState, { ...settings, maxItems: 1 }), []);
assert.ok('161965343' in cappedState.stubhubEventsSeen);
assert.deepEqual(runCode([[]], cappedState), []);
assert.ok('161965343' in cappedState.stubhubEventsSeen);

// Empty-result markers and malformed rows are ignored.
const markerState = {};
assert.deepEqual(runCode([[{ status: 'no_results' }]], markerState), []);
assert.deepEqual(runCode([[{ event_name: '', url: 'https://www.stubhub.com/a/event/1/' }, { event_name: 'No url', url: '' }]], markerState), []);
assert.deepEqual(markerState.stubhubEventsSeen || {}, {});

// Local keyword, exclude and date-window filters apply before dedupe.
const filterState = {};
out = runCode([realRows], filterState, { ...settings, keywordFilter: 'orioles' });
assert.equal(out[0].json.count, 1);
assert.equal(out[0].json.changes[0].event_id, '161818832');
assert.deepEqual(Object.keys(filterState.stubhubEventsSeen), ['161818832']);
out = runCode([realRows], {}, { ...settings, excludeKeyword: 'nationals' });
assert.equal(out[0].json.count, 1);
assert.equal(out[0].json.changes[0].event_id, '161818832');
assert.deepEqual(runCode([realRows], {}, { ...settings, keywordFilter: 'yankees' }), []);
const windowState = {};
const nearEvent = makeEvent('999101', 5);
const farEvent = makeEvent('999102', 60);
const undatedEvent = {
  ...nearEvent,
  url: 'https://www.stubhub.com/test-venue-tickets/event/999103/',
  date: { text: 'TBA', time: 'TBA', is_tba: true },
};
out = runCode([[nearEvent, farEvent, undatedEvent]], windowState, { ...settings, withinDays: 30 });
assert.equal(out[0].json.count, 1);
assert.equal(out[0].json.changes[0].event_id, '999101');
assert.equal(out[0].json.changes[0].event_date, isoPlusDays(5).iso);
assert.equal(out[0].json.changes[0].event_name, 'Test Event 999101');
assert.deepEqual(Object.keys(windowState.stubhubEventsSeen), ['999101']);
out = runCode([[nearEvent, farEvent]], {}, { ...settings, withinDays: 0 });
assert.equal(out[0].json.count, 2);
out = runCode([[undatedEvent]], {}, { ...settings, withinDays: 30 });
assert.deepEqual(out, []);

// Fallback to the actor date fields when the URL has no date slug.
const fallbackEvent = {
  ...baseEvent,
  url: 'https://www.stubhub.com/fallback-venue/event/999104/',
  date: { text: 'May 1', month: 5, day: 1, year: 2027, time: '8:00 PM', is_tba: false },
};
out = runCode([[fallbackEvent]], {});
assert.equal(out[0].json.changes[0].event_date, '2027-05-01');

// Changing the watch scope does not mark the previous scope's events as removed.
const scopeState = {};
runCode([[baseEvent, secondEvent]], scopeState);
assert.deepEqual(runCode([[baseEvent]], scopeState, { ...settings, category: 'nba' }), []);
assert.ok('161965343' in scopeState.stubhubEventsSeen);
assert.equal(scopeState.stubhubEventsSeen['161965326'].watch_key, 'category:mlb|location:');

// Search scope uses search:<query> in the watch key and cleans location casing.
out = runCode([[baseEvent]], {}, { ...settings, category: '', searchQuery: ' New York Yankees ', location: ' New York ' });
assert.equal(out[0].json.watch_key, 'search:new york yankees|location:new york');
assert.equal(out[0].json.changes[0].category, 'mlb');

// Mixed changes report accurate counts in the subject.
const mixedState = {};
runCode([[baseEvent, secondEvent]], mixedState);
out = runCode([[{ ...baseEvent, date: { ...baseEvent.date, time: '9:00 PM' } }, secondEvent, newEvent, makeEvent('999105', 12)]], mixedState);
assert.equal(out[0].json.count, 3);
assert.equal(out[0].json.new_count, 2);
assert.equal(out[0].json.updated_count, 1);
assert.equal(out[0].json.removed_count, 0);
assert.equal(out[0].json.subject, 'StubHub event update: 2 new, 1 updated');

console.log('workflow code harness: all checks passed');
