import assert from 'node:assert/strict'
import test from 'node:test'
import { revokeSession } from '../src/revokeSession.mjs'

test('logout waits for a successful server response', async () => {
  let requested = false
  await revokeSession(async (path, options) => {
    assert.equal(path, '/api/auth/logout')
    assert.equal(options.method, 'POST')
    requested = true
    return { ok: true }
  })
  assert.equal(requested, true)
})

test('logout does not treat a rejected response as success', async () => {
  await assert.rejects(() => revokeSession(async () => ({ ok: false })), /로그아웃을 완료하지 못했어요/)
})

test('logout does not treat a network error as success', async () => {
  await assert.rejects(() => revokeSession(async () => { throw new TypeError('offline') }), /연결을 확인/)
})
