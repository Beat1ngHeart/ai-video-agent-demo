export function createQueueItem(id, title, narration, settings) {
  return {
    id,
    title,
    narration,
    settings: { ...settings },
    status: 'pending',
    error: null,
  }
}

export function buildGeneratePayload(item, fallbackSettings) {
  const settings = item.settings || fallbackSettings

  return {
    copywriting: {
      industry: '',
      title: item.title,
      narration: item.narration,
      shots: [{
        scene: 1,
        duration: 10,
        visual: item.title,
        text_overlay: '',
      }],
    },
    settings: {
      voice: settings.voice,
      useDigitalHuman: settings.useDigitalHuman,
      imageUrl: settings.imageUrl,
    },
  }
}

export function finishQueueItem(queue, itemId, status, error = null) {
  return queue.map(item =>
    item.id === itemId ? { ...item, status, error } : item
  )
}

export function findNextPendingItem(queue) {
  return queue.find(item => item.status === 'pending') || null
}
