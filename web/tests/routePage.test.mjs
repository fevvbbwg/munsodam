import assert from 'node:assert/strict'
import test from 'node:test'
import { pageForPath } from '../src/routePage.mjs'

test('known deep links and trailing slashes keep their page', () => {
  assert.equal(pageForPath('/'), 'search')
  assert.equal(pageForPath('/documents/'), 'documents')
  assert.equal(pageForPath('/documents/example-id/'), 'detail')
  assert.equal(pageForPath('/saved/'), 'saved')
  assert.equal(pageForPath('/requests/new'), 'request-new')
  assert.equal(pageForPath('/requests/example-id'), 'request-detail')
  assert.equal(pageForPath('/admin/requests'), 'admin-requests')
  assert.equal(pageForPath('/admin/requests/example-id'), 'admin-request-detail')
  assert.equal(pageForPath('/admin/legacy-documents'), 'admin-legacy')
  assert.equal(pageForPath('/admin/documents'), 'admin-documents')
  assert.equal(pageForPath('/demo'), 'demo')
})

test('unknown paths no longer silently open search', () => {
  assert.equal(pageForPath('/old-link'), 'notfound')
  assert.equal(pageForPath('/documents/id/extra'), 'notfound')
})
