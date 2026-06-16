import { useState, useEffect, useRef, useCallback } from 'react'
import {
  buildGeneratePayload,
  createQueueItem,
  findNextPendingItem,
  finishQueueItem,
} from './queueSettings.js'

const AVATARS = [
  { id: 'a1', name: 'Alice', sub: '商务女性', url: 'https://d-id-public-bucket.s3.us-west-2.amazonaws.com/alice.jpg' },
  { id: 'a2', name: 'Olivia', sub: '亲和女性', url: 'https://randomuser.me/api/portraits/women/18.jpg' },
  { id: 'a3', name: 'Emma', sub: '活力女性', url: 'https://randomuser.me/api/portraits/women/6.jpg' },
  { id: 'a4', name: 'Sophia', sub: '知性女性', url: 'https://randomuser.me/api/portraits/women/44.jpg' },
  { id: 'a5', name: 'James', sub: '商务男性', url: 'https://randomuser.me/api/portraits/men/32.jpg' },
  { id: 'a6', name: 'Lucas', sub: '阳光男性', url: 'https://randomuser.me/api/portraits/men/75.jpg' },
]

const TPLS = [
  { icon: '💄', label: '美妆种草', title: '30秒让你的皮肤白两个度', narration: '姐妹们，你们有没有觉得自己的皮肤暗沉发黄？今天教你们一个方法，只需要30秒。第一步，用这款精华液打底，轻轻按压吸收。第二步，用这个面霜锁住水分。你看，效果是不是很明显？坚持用一周，你会回来感谢我的。' },
  { icon: '🍜', label: '餐饮探店', title: '这家牛肉面排队两小时也值得', narration: '你知道吗，在我们这座城市，有一家牛肉面，每天早上六点就开始排队。今天我带你们来看看，到底值不值得等。你看这碗面，牛肉大块大块的，汤底是熬了12个小时的骨汤。这一口下去，绝了。' },
  { icon: '📚', label: '知识教育', title: '考研英语阅读满分技巧', narration: '考研英语阅读理解，很多人觉得难，其实是方法不对。今天教你一个技巧，叫做定位法。先看题目，再看文章，找到关键句，答案就在那句话的前后。用这个方法，阅读理解至少能多对三道题。' },
  { icon: '🎧', label: '数码测评', title: '这款降噪耳机太炸了', narration: '坐地铁的时候，你有没有被噪音烦到？今天给大家推荐这款降噪耳机，戴上之后，整个世界都安静了。音质也非常好，低音浑厚，高音清亮。关键是价格还不到五百块，性价比真的高。' },
  { icon: '🏋️', label: '健身教学', title: '每天10分钟练出马甲线', narration: '很多人说没时间健身，今天教你三个动作，每天只要10分钟，在家就能练。第一个动作平板支撑，第二个卷腹，第三个抬腿。坚持一个月，马甲线就出来了。别找借口了，现在就开始。' },
  { icon: '🏠', label: '房产推荐', title: '这套房子首付只要20万', narration: '刚需买房的朋友注意了，今天带你们看一套性价比超高的房子。三室两厅，南北通透，学区房，地铁口步行五分钟。最重要的是，首付只要20万。这个价格在这个地段，真的不多了，赶紧来看看。' },
]

let idCounter = 0
const uid = () => `q_${++idCounter}_${Date.now()}`
const fallbackAvatar = '/avatar-placeholder.svg'

export default function App() {
  const [avatar, setAvatar] = useState(AVATARS[0])
  const [customUrl, setCustomUrl] = useState('')
  const [showUploadModal, setShowUploadModal] = useState(false)
  const [uploadPreview, setUploadPreview] = useState(null)
  const [uploading, setUploading] = useState(false)
  const [uploadError, setUploadError] = useState('')
  const [leftTab, setLeftTab] = useState('avatar')
  const [voice, setVoice] = useState('女声-活力')
  const [voices, setVoices] = useState(['女声-活力', '女声-温柔', '男声-沉稳', '男声-新闻'])
  const [useDigitalHuman, setUseDigitalHuman] = useState(true)
  const [queue, setQueue] = useState([])
  const [selectedQueueId, setSelectedQueueId] = useState(null)
  const [titleInput, setTitleInput] = useState('')
  const [narrInput, setNarrInput] = useState('')
  const [activeVideo, setActiveVideo] = useState(null)
  const [activeResult, setActiveResult] = useState(null)
  const [running, setRunning] = useState(false)
  const [activeId, setActiveId] = useState(null)
  const [taskProgress, setTaskProgress] = useState(0)
  const [taskStep, setTaskStep] = useState('')
  const [promptPlan, setPromptPlan] = useState(null)
  const [showPrompt, setShowPrompt] = useState(false)
  const [fileInputKey, setFileInputKey] = useState(0)
  const [apiStatus, setApiStatus] = useState('checking')

  // Refs for batch state
  const runningRef = useRef(false)
  const pollErrorsRef = useRef(0)
  const pollTimerRef = useRef(null)
  const advancingRef = useRef(false) // 防止 advanceQueue 重复触发
  const activeQueueItemIdRef = useRef(null)
  const genItemRef = useRef(null)

  useEffect(() => {
    fetch('/api/voices').then(r => r.json()).then(v => {
      if (Array.isArray(v) && v.length > 0) setVoices(v)
    }).catch(() => {})

    fetch('/api/health')
      .then(r => {
        if (!r.ok) throw new Error()
        setApiStatus('online')
      })
      .catch(() => setApiStatus('offline'))
  }, [])

  // ── Polling ──
  useEffect(() => {
    if (!activeId) return
    pollErrorsRef.current = 0

    const poll = async () => {
      try {
        const r = await fetch(`/api/status/${activeId}`)
        if (!r.ok) throw new Error(`HTTP ${r.status}`)
        const d = await r.json()

        pollErrorsRef.current = 0
        setTaskProgress(Number(d.progress) || 0)
        setTaskStep(d.current_step || '')

        if (d.status === 'done' && d.results) {
          setActiveVideo(d.results.video)
          setActiveResult(d.results)
          advanceQueue('done', null, !d.results.provider_failed)
        } else if (d.status === 'error') {
          advanceQueue('error', d.error || '生成失败')
        }
      } catch {
        pollErrorsRef.current++
        if (pollErrorsRef.current >= 10) {
          advanceQueue('error', '网络错误，轮询超时')
        }
      }
    }

    pollTimerRef.current = setInterval(poll, 2000)
    return () => { clearInterval(pollTimerRef.current) }
  }, [activeId])

  // ── Advance queue ──
  const advanceQueue = useCallback((status, errorMsg, continueBatch = true) => {
    if (advancingRef.current) return // 防止重复触发
    advancingRef.current = true
    const completedItemId = activeQueueItemIdRef.current

    setQueue(prev => finishQueueItem(
      prev,
      completedItemId,
      status,
      errorMsg || null,
    ))
    // Schedule next outside setQueue
    setTimeout(() => {
      advancingRef.current = false
      setQueue(prev => {
        const next = findNextPendingItem(prev)
        if (next && runningRef.current && continueBatch) {
          genItemRef.current?.(next)
        } else {
          runningRef.current = false
          activeQueueItemIdRef.current = null
          setRunning(false)
          setActiveId(null)
        }
        return prev
      })
    }, 300)
  }, [])

  const currentAvatarSettings = () => customUrl
    ? { avatarId: 'custom', avatarName: '自定义形象', avatarSub: '用户上传', imageUrl: customUrl }
    : { avatarId: avatar.id, avatarName: avatar.name, avatarSub: avatar.sub, imageUrl: avatar.url }

  const currentItemSettings = () => ({
    ...currentAvatarSettings(),
    voice,
    useDigitalHuman,
  })

  const updateSelectedItemSettings = (patch) => {
    if (!selectedQueueId) return
    setQueue(prev => prev.map(item =>
      item.id === selectedQueueId && item.status !== 'running' && item.status !== 'done'
        ? { ...item, settings: { ...item.settings, ...patch } }
        : item
    ))
  }

  const selectAvatar = (nextAvatar) => {
    setAvatar(nextAvatar)
    setCustomUrl('')
    updateSelectedItemSettings({
      avatarId: nextAvatar.id,
      avatarName: nextAvatar.name,
      avatarSub: nextAvatar.sub,
      imageUrl: nextAvatar.url,
    })
  }

  const changeVoice = (nextVoice) => {
    setVoice(nextVoice)
    updateSelectedItemSettings({ voice: nextVoice })
  }

  const changeMode = (nextMode) => {
    setUseDigitalHuman(nextMode)
    updateSelectedItemSettings({ useDigitalHuman: nextMode })
  }

  const selectQueueItem = (item) => {
    if (!item.settings) return
    setSelectedQueueId(item.id)
    setVoice(item.settings.voice)
    setUseDigitalHuman(item.settings.useDigitalHuman)

    const preset = AVATARS.find(a => a.id === item.settings.avatarId)
    if (preset) {
      setAvatar(preset)
      setCustomUrl('')
    } else {
      setCustomUrl(item.settings.imageUrl)
    }
  }

  // ── Add from template ──
  const addFromTpl = (tpl) => {
    // 防止连续快速点击重复添加
    if (queue.some(i => i.title === tpl.title && i.status === 'pending')) return
    const id = uid()
    setQueue(prev => [...prev, createQueueItem(id, tpl.title, tpl.narration, currentItemSettings())])
    fetchPromptPlan(tpl.title, tpl.narration)
  }

  const fetchPromptPlan = async (title, narration) => {
    if (!narration.trim()) return
    try {
      const resp = await fetch('/api/prompt-preview', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ title, narration }),
      })
      if (!resp.ok) { setPromptPlan(null); return }
      const data = await resp.json()
      setPromptPlan(data)
      setShowPrompt(true)
    } catch {
      setPromptPlan(null)
    }
  }

  const addCustom = () => {
    if (!narrInput.trim()) return
    const t = titleInput.trim() || `文案 ${queue.length + 1}`
    const n = narrInput.trim()
    const id = uid()
    setQueue(prev => [...prev, createQueueItem(id, t, n, currentItemSettings())])
    fetchPromptPlan(t, n)
    setTitleInput('')
    setNarrInput('')
  }

  const removeItem = (id) => {
    setQueue(prev => {
      const item = prev.find(i => i.id === id)
      if (item && item.status === 'running') return prev // 不允许删除正在生成的
      return prev.filter(i => i.id !== id)
    })
    if (selectedQueueId === id) setSelectedQueueId(null)
  }

  const retryItem = (id) => {
    setQueue(prev => prev.map(i => i.id === id ? { ...i, status: 'pending', error: null } : i))
  }

  // ── Start batch ──
  const startBatch = () => {
    if (runningRef.current) return
    const pendingItems = queue.filter(i => i.status === 'pending')
    if (pendingItems.length === 0) return

    setActiveVideo(null)
    setActiveResult(null)
    setTaskProgress(0)
    setTaskStep('准备提交任务')
    setSelectedQueueId(null)
    runningRef.current = true
    setRunning(true)
    genItem(pendingItems[0])
  }

  const genItem = async (item) => {
    try {
      activeQueueItemIdRef.current = item.id
      setActiveId(null)
      setTaskProgress(0)
      setTaskStep('提交生成任务')
      setQueue(prev => prev.map(i => i.id === item.id ? { ...i, status: 'running', error: null } : i))
      const itemSettings = item.settings || currentItemSettings()
      const resp = await fetch('/api/generate', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(buildGeneratePayload(item, itemSettings)),
      })
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`)
      const d = await resp.json()
      if (d.task_id) {
        setActiveId(d.task_id)
      } else {
        throw new Error(d.error || '未知错误')
      }
    } catch (e) {
      advanceQueue('error', e.message)
    }
  }
  genItemRef.current = genItem

  const doneN = queue.filter(i => i.status === 'done').length
  const errorN = queue.filter(i => i.status === 'error').length
  const pendingN = queue.filter(i => i.status === 'pending').length
  const runningN = queue.filter(i => i.status === 'running').length
  const totalN = queue.length
  const batchPct = totalN > 0
    ? Math.round(((doneN + errorN + (runningN ? taskProgress / 100 : 0)) / totalN) * 100)
    : 0
  const runningItem = queue.find(i => i.status === 'running')
  const currentTitle = runningItem?.title
  const selectedQueueItem = queue.find(i => i.id === selectedQueueId)
  const previewUsesDigitalHuman = runningItem?.settings?.useDigitalHuman ?? useDigitalHuman
  const narrationLength = narrInput.trim().length

  // ── Upload ──
  const handleFileSelect = (e) => {
    const file = e.target.files[0]
    if (!file) return
    if (file.size > 5 * 1024 * 1024) {
      setUploadError('文件过大，请选择 5MB 以内的图片')
      return
    }
    setUploadError('')
    const reader = new FileReader()
    reader.onload = (ev) => setUploadPreview(ev.target.result)
    reader.readAsDataURL(file)
    e.target.value = '' // 允许重新选同一文件
  }

  const handleUpload = async () => {
    if (!uploadPreview) return
    setUploading(true)
    setUploadError('')
    try {
      const res = await fetch(uploadPreview)
      const blob = await res.blob()
      if (!['image/jpeg', 'image/png', 'image/webp'].includes(blob.type)) {
        setUploadError('不支持的图片格式')
        setUploading(false)
        return
      }
      const ext = blob.type.split('/')[1] || 'jpg'
      const file = new File([blob], `avatar.${ext}`, { type: blob.type })
      const formData = new FormData()
      formData.append('file', file)
      const resp = await fetch('/api/upload-avatar', { method: 'POST', body: formData })
      if (!resp.ok) {
        const err = await resp.json().catch(() => ({}))
        throw new Error(err.error || '上传失败')
      }
      const data = await resp.json()
      if (data.url) {
        setCustomUrl(data.url)
        updateSelectedItemSettings({
          avatarId: 'custom',
          avatarName: '自定义形象',
          avatarSub: '用户上传',
          imageUrl: data.url,
        })
        setShowUploadModal(false)
        setUploadPreview(null)
        setLeftTab('avatar')
      }
    } catch (err) {
      setUploadError(err.message || '上传失败')
    }
    setUploading(false)
  }

  return (
    <div className="app">
      <header className="topbar">
        <div className="logo">
          <div className="logo-icon">AI</div>
          <div className="brand-copy">
            <span className="logo-text">数字人视频工坊</span>
            <span className="logo-caption">批量内容生产 Demo</span>
          </div>
        </div>
        <div className="topbar-actions">
          <span className={`service-state ${apiStatus}`}>
            <i />
            {apiStatus === 'online' ? '服务正常' : apiStatus === 'offline' ? '服务未连接' : '检测中'}
          </span>
          <div className="topbar-stat">
            <span>完成 <b>{doneN}</b></span>
            <span>待生成 <b>{pendingN}</b></span>
            {errorN > 0 && <span className="stat-error">失败 <b>{errorN}</b></span>}
          </div>
          <button className="btn-sm btn-generate" onClick={startBatch} disabled={pendingN === 0 || running}>
            {running ? <><span className="spinner" />生成中</> : pendingN > 0 ? `生成全部（${pendingN}）` : '添加文案后生成'}
          </button>
        </div>
      </header>

      <main className="main3">
        <aside className="col-left">
          <div className="panel-title">
            <span className="step-number">1</span>
            <div><strong>选择内容资产</strong><small>数字人形象与行业模板</small></div>
          </div>
          <div className="tabs">
            <button type="button" className={`tab ${leftTab === 'avatar' ? 'on' : ''}`} onClick={() => setLeftTab('avatar')}>数字人</button>
            <button type="button" className={`tab ${leftTab === 'tpl' ? 'on' : ''}`} onClick={() => setLeftTab('tpl')}>行业模板</button>
          </div>
          <div className="body">
            {leftTab === 'avatar' ? (
              <>
                <p className="section-hint">选择预设形象，或上传已获授权的头像。</p>
                <div className="av-grid">
                  {AVATARS.map(a => (
                    <button type="button" key={a.id} className={`av-item ${avatar.id === a.id && !customUrl ? 'on' : ''}`}
                      onClick={() => selectAvatar(a)}>
                      <img src={a.url} alt={a.name} onError={e => { e.currentTarget.src = fallbackAvatar }} />
                      <span className="name"><strong>{a.name}</strong><small>{a.sub}</small></span>
                      <span className="sel">✓</span>
                    </button>
                  ))}
                  <button type="button" className="av-custom" onClick={() => { setShowUploadModal(true); setUploadError(''); setUploadPreview(null) }}>
                    <span className="plus-icon">+</span><span>上传头像</span>
                  </button>
                </div>
                {customUrl && (
                  <div className="custom-avatar-state">
                    <span>已使用自定义头像</span>
                    <button type="button" onClick={() => selectAvatar(avatar)}>移除</button>
                  </div>
                )}
              </>
            ) : (
              <>
                <p className="section-hint">点击模板加入批次，并自动生成分镜预览。</p>
                <div className="tpl-list">
                  {TPLS.map(t => (
                    <button type="button" key={t.label} className="tpl-item" onClick={() => addFromTpl(t)}>
                      <span className="icon">{t.icon}</span>
                      <span className="tpl-copy"><strong>{t.label}</strong><small>{t.title}</small></span>
                      <span className="add">+</span>
                    </button>
                  ))}
                </div>
              </>
            )}
          </div>
        </aside>

        <section className="col-center">
          <div className="workspace-head">
            <div><span className="eyebrow">实时预览</span><h1>{currentTitle || activeResult?.title || '等待生成内容'}</h1></div>
            <span className={`mode-pill ${previewUsesDigitalHuman ? 'digital' : 'local'}`}>{previewUsesDigitalHuman ? '数字人口播' : '本地合成'}</span>
          </div>
          <div className="preview-area">
            <div className="preview-stage">
              <div className="ambient ambient-one" />
              <div className="ambient ambient-two" />
              <div className="phone-shell">
                <div className="phone-speaker" />
                <div className="phone-frame">
                  {activeVideo ? (
                    <video key={activeVideo} src={activeVideo} controls autoPlay />
                  ) : running ? (
                    <>
                      <div className="preview-watermark">AI</div>
                      <div className="progress-overlay">
                        <svg className="progress-ring" viewBox="0 0 60 60">
                          <circle className="bg" cx="30" cy="30" r="26" />
                          <circle className="fg" cx="30" cy="30" r="26"
                            strokeDasharray={2 * Math.PI * 26}
                            strokeDashoffset={2 * Math.PI * 26 * (1 - batchPct / 100)} />
                        </svg>
                        <div className="progress-pct">{batchPct}%</div>
                        <div className="progress-label"><strong>{taskStep || '准备中'}</strong><span>当前任务 {taskProgress}%</span></div>
                      </div>
                    </>
                  ) : (
                    <div className="empty-state">
                      <div className="empty-mark">9:16</div>
                      <strong>竖屏视频预览</strong>
                      <span>选择形象、添加文案后开始批量生成</span>
                    </div>
                  )}
                </div>
              </div>
            </div>
          </div>
          <div className="workflow-strip">
            <span className="done"><i>1</i>选择形象</span><b />
            <span className={queue.length > 0 ? 'done' : ''}><i>2</i>添加文案</span><b />
            <span className={running || doneN > 0 ? 'done' : ''}><i>3</i>批量生成</span>
          </div>
        </section>

        <aside className="col-right">
          <div className="panel-title">
            <span className="step-number">2</span>
            <div><strong>配置生成任务</strong><small>音色、模式与自定义文案</small></div>
          </div>
          <div className="body">
            <section className="settings-card">
              <div className="settings-card-head"><span>出镜配置</span><span className="badge badge-ready">已就绪</span></div>
              <div className={`editing-state ${selectedQueueItem ? 'active' : ''}`}>
                <div>
                  <strong>{selectedQueueItem ? `正在编辑：${selectedQueueItem.title}` : '新任务默认配置'}</strong>
                  <small>{selectedQueueItem ? '下方修改仅作用于当前视频' : '新加入队列的视频会保存当前参数'}</small>
                </div>
                {selectedQueueItem && <button type="button" onClick={() => setSelectedQueueId(null)}>完成编辑</button>}
              </div>
              <div className="selected-avatar">
                <img src={customUrl || avatar.url} alt={customUrl ? '自定义数字人' : avatar.name}
                  onError={e => { e.currentTarget.src = fallbackAvatar }} />
                <div><strong>{customUrl ? '自定义形象' : avatar.name}</strong><small>{customUrl ? '用户上传' : avatar.sub}</small></div>
              </div>
              <div className="fg">
                <label htmlFor="voice-select">语音音色</label>
                <select id="voice-select" value={voice} onChange={e => changeVoice(e.target.value)}>
                  {voices.map(v => <option key={v} value={v}>{v}</option>)}
                </select>
              </div>
              <div className="toggle-row">
                <div><span>数字人模式</span><small>{useDigitalHuman ? 'D-ID 口播生成' : '本地卡片合成'}</small></div>
                <button type="button" aria-label="切换数字人模式" aria-pressed={useDigitalHuman}
                  className={`toggle ${useDigitalHuman ? 'on' : ''}`} onClick={() => changeMode(!useDigitalHuman)} />
              </div>
            </section>

            {activeResult && (
              <div className={`result-notice ${activeResult.warning ? 'warning' : 'success'}`}>
                <strong>{activeResult.mode === 'digital_human' ? '数字人视频生成完成' : '本地视频生成完成'}</strong>
                <span>{activeResult.warning || '视频已完成，可在中间预览播放。'}</span>
              </div>
            )}

            <section className="settings-card">
              <div className="settings-card-head"><span>添加自定义文案</span><span className="count-text">{narrationLength} / 800</span></div>
              <div className="fg">
                <label htmlFor="title-input">视频标题</label>
                <input id="title-input" type="text" placeholder="例如：30秒护肤技巧" value={titleInput} onChange={e => setTitleInput(e.target.value)} />
              </div>
              <div className="fg">
                <label htmlFor="narration-input">口述文案</label>
                <textarea id="narration-input" maxLength={800} placeholder="粘贴上游智能体生成的口播文案…" value={narrInput} onChange={e => setNarrInput(e.target.value)} />
              </div>
              <button className="btn-sm btn-secondary btn-full" onClick={addCustom} disabled={!narrInput.trim()}>
                <span>+</span>添加到批次
              </button>
            </section>

            {promptPlan && (
              <section className="settings-card prompt-section">
                <button type="button" className="prompt-toggle" onClick={() => setShowPrompt(!showPrompt)}>
                  <span><strong>AI 分镜预览</strong><small>{promptPlan.shots?.length || 0} 个镜头 · 约 {promptPlan.total_duration || 0} 秒</small></span>
                  <span>{showPrompt ? '收起' : '展开'}</span>
                </button>
                {showPrompt && (
                  <div className="prompt-content">
                    <div className="style-note">{promptPlan.style_notes || ''}</div>
                    {(promptPlan.shots || []).map((shot, i) => (
                      <div key={i} className="shot-card">
                        <div className="shot-head"><span>镜头 {shot.scene}</span><span>{shot.duration}s</span></div>
                        <p>{shot.prompt_cn}</p><small>{shot.camera}</small>
                      </div>
                    ))}
                  </div>
                )}
              </section>
            )}
          </div>
        </aside>
      </main>

      <footer className="bottom">
        <div className="queue-title"><span>批次队列</span><strong>{totalN}</strong></div>
        {queue.length === 0 ? (
          <span className="queue-empty">从行业模板添加，或在右侧粘贴上游文案</span>
        ) : queue.map((item, idx) => (
          <div key={item.id} className={`q-chip ${item.status} ${selectedQueueId === item.id ? 'selected' : ''}`}>
            <button type="button" className="q-config" onClick={() => selectQueueItem(item)}
              disabled={item.status === 'running' || item.status === 'done'}>
              <img src={item.settings?.imageUrl || fallbackAvatar} alt="" onError={e => { e.currentTarget.src = fallbackAvatar }} />
              <span className="n">{idx + 1}</span>
              <span className="q-copy">
                <strong>{item.title.length > 12 ? item.title.slice(0, 12) + '…' : item.title}</strong>
                <small>{item.settings?.avatarName || '默认形象'} · {item.settings?.voice || '默认音色'}</small>
              </span>
            </button>
            {item.status === 'running' && <span className="spinner" />}
            {item.status === 'done' && <span className="status-ok">✓</span>}
            {item.status === 'error' && <button type="button" className="retry-button" onClick={() => retryItem(item.id)}>重试</button>}
            {item.status === 'pending' && <button type="button" aria-label={`删除 ${item.title}`} className="del" onClick={() => removeItem(item.id)}>×</button>}
          </div>
        ))}
      </footer>

      {showUploadModal && (
        <div className="modal-bg" onClick={() => { setShowUploadModal(false); setUploadPreview(null); setUploadError('') }}>
          <div className="modal" role="dialog" aria-modal="true" aria-labelledby="upload-title" onClick={e => e.stopPropagation()}>
            <div className="modal-head"><div><span>自定义资产</span><h3 id="upload-title">上传数字人头像</h3></div>
              <button type="button" onClick={() => setShowUploadModal(false)}>×</button></div>
            {uploadError && <div className="upload-error">{uploadError}</div>}
            {!uploadPreview ? (
              <label className="upload-dropzone">
                <span className="upload-icon">+</span><span>点击选择头像照片</span><small>JPG / PNG / WebP，最大 5MB</small>
                <input key={fileInputKey} type="file" accept="image/png,image/jpeg,image/webp" hidden onChange={handleFileSelect} />
              </label>
            ) : (
              <div className="upload-preview">
                <img src={uploadPreview} alt="头像预览" /><span>头像预览</span>
                <button type="button" onClick={() => { setUploadPreview(null); setFileInputKey(k => k + 1) }}>重新选择</button>
              </div>
            )}
            <div className="actions">
              <button className="btn-sm btn-cancel" onClick={() => { setShowUploadModal(false); setUploadPreview(null); setUploadError('') }}>取消</button>
              <button className="btn-sm btn-generate" onClick={handleUpload} disabled={!uploadPreview || uploading}>{uploading ? '上传中…' : '使用此头像'}</button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
