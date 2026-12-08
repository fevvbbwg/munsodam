import assert from 'node:assert/strict'
import test from 'node:test'
import { readCurrentAccount } from '../src/readCurrentAccount.mjs'

test('only an explicit unauthorized response opens the sign-in flow', async () => {
  assert.equal(await readCurrentAccount(async () => ({ status: 401, ok: false })), null)
})

test('server errors do not masquerade as a signed-out session', async () => {
  await assert.rejects(() => readCurrentAccount(async () => ({ status: 503, ok: false })), /Account lookup failed/)
})

test('a valid session returns the user', async () => {
  const user = { id: 'member-1', display_name: 'Member' }
  assert.deepEqual(await readCurrentAccount(async () => ({ status: 200, ok: true, json: async () => user })), user)
})
