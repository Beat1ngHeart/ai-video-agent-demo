import assert from 'node:assert/strict'
import {
  buildGeneratePayload,
  createQueueItem,
  findNextPendingItem,
  finishQueueItem,
} from './queueSettings.js'

const alice = {
  avatarId: 'a1',
  avatarName: 'Alice',
  imageUrl: 'alice.jpg',
  voice: '女声-活力',
  useDigitalHuman: true,
}
const james = {
  avatarId: 'a5',
  avatarName: 'James',
  imageUrl: 'james.jpg',
  voice: '男声-沉稳',
  useDigitalHuman: true,
}

const first = createQueueItem('1', '视频一', '文案一', alice)
const second = createQueueItem('2', '视频二', '文案二', james)

james.imageUrl = 'changed-after-add.jpg'
james.voice = '女声-温柔'
james.useDigitalHuman = false

assert.equal(buildGeneratePayload(first).settings.imageUrl, 'alice.jpg')
assert.equal(buildGeneratePayload(second).settings.imageUrl, 'james.jpg')
assert.equal(buildGeneratePayload(first).settings.voice, '女声-活力')
assert.equal(buildGeneratePayload(second).settings.voice, '男声-沉稳')
assert.equal(buildGeneratePayload(second).settings.useDigitalHuman, true)

const editedSecond = {
  ...second,
  settings: {
    ...second.settings,
    imageUrl: 'olivia.jpg',
    voice: '女声-温柔',
    useDigitalHuman: false,
  },
}
assert.deepEqual(buildGeneratePayload(editedSecond).settings, {
  imageUrl: 'olivia.jpg',
  voice: '女声-温柔',
  useDigitalHuman: false,
})
assert.equal(buildGeneratePayload(first).settings.imageUrl, 'alice.jpg')

const runningQueue = [
  { ...first, status: 'running' },
  editedSecond,
]
const completedQueue = finishQueueItem(runningQueue, first.id, 'done')
assert.equal(completedQueue[0].status, 'done')
assert.equal(completedQueue[1].status, 'pending')
assert.equal(findNextPendingItem(completedQueue).id, editedSecond.id)

console.log('queue settings isolation: ok')
