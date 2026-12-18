// Receipt OCR is on-device. Only the pinned static engine and language models
// are requested. The photo and the recognized text stay in this document's memory.
const base = new URL('./vendor/ocr-v1/', import.meta.url)
const local = (file) => new URL(file, base).href
const langs = ['rus', 'eng']
const fileLimit = 25 * 1024 * 1024

function abortError() {
  return new DOMException('Распознавание отменено', 'AbortError')
}

async function photoBytes(file, signal) {
  if (!(file instanceof Blob) || !file.size || file.size > fileLimit ||
      (file.type && !file.type.startsWith('image/'))) {
    throw Error('Выберите фото чека размером до 25 МБ.')
  }
  const url = URL.createObjectURL(file)
  const image = new Image()
  let canvas
  try {
    await new Promise((resolve, reject) => {
      image.onload = resolve
      image.onerror = () => reject(Error('Не удалось открыть фото. Попробуйте JPG или PNG.'))
      image.src = url
    })
    if (signal?.aborted) throw abortError()
    const { naturalWidth: width, naturalHeight: height } = image
    if (!width || !height) throw Error('Не удалось прочитать размер фото.')
    const scale = Math.min(1, 2950 / Math.max(width, height), Math.sqrt(3200000 / (width * height)))
    canvas = document.createElement('canvas')
    canvas.width = Math.max(1, Math.round(width * scale))
    canvas.height = Math.max(1, Math.round(height * scale))
    const ctx = canvas.getContext('2d', { alpha: false })
    if (!ctx) throw Error('Не удалось подготовить фото.')
    ctx.fillStyle = '#fff'
    ctx.fillRect(0, 0, canvas.width, canvas.height)
    ctx.imageSmoothingQuality = 'high'
    ctx.drawImage(image, 0, 0, canvas.width, canvas.height)
    const png = await new Promise((resolve) => canvas.toBlob(resolve, 'image/png'))
    if (!png) throw Error('Не удалось подготовить фото.')
    return new Uint8Array(await png.arrayBuffer())
  } finally {
    URL.revokeObjectURL(url)
    image.onload = image.onerror = null
    image.removeAttribute('src')
    if (canvas) canvas.width = canvas.height = 0
  }
}

/**
 * Read a local photo via the pinned Tesseract.js 6.0.1 browser worker protocol.
 * Keeping the worker handle from the start lets abort/timeout terminate it
 * even if the device is offline while loading a language asset.
 */
export async function readReceiptText(file, { onProgress, signal } = {}) {
  if (signal?.aborted) throw abortError()
  if (typeof Worker !== 'function' || typeof WebAssembly !== 'object' ||
      base.origin !== location.origin) {
    throw Error('Распознавание недоступно в этом браузере.')
  }
  let worker, pending, stop, timer, progress = -1, finished = false
  const report = (value) => {
    if (value > progress) {
      progress = value
      onProgress?.(value)
    }
  }
  const failure = Error('Не удалось запустить распознавание. При первом запуске нужен интернет для загрузки языков.')
  const cancel = () => stop(abortError())
  const interrupted = new Promise((_, reject) => { stop = reject })
  signal?.addEventListener('abort', cancel, { once: true })
  timer = setTimeout(() => stop(Error('Распознавание заняло слишком много времени. Попробуйте обрезать фото до границ чека.')), 75000)

  const perform = async () => {
    report(0)
    const image = await photoBytes(file, signal)
    if (finished || signal?.aborted) throw abortError()
    report(.04)
    worker = new Worker(local('worker.min.js'), { name: 'receipt-ocr' })
    let job = 0
    const run = (action, payload, start, end, transfer = []) => new Promise((resolve, reject) => {
      const jobId = String(++job)
      pending = { jobId, resolve, reject, start, end }
      worker.postMessage({ workerId: 'receipt', jobId, action, payload }, transfer)
    })
    worker.onmessage = ({ data: packet }) => {
      const p = pending
      if (!p || packet?.jobId !== p.jobId || packet.workerId !== 'receipt') return
      if (packet.status === 'progress') {
        const value = Number(packet.data?.progress)
        if (Number.isFinite(value)) report(p.start + (p.end - p.start) * Math.max(0, Math.min(1, value)))
        return
      }
      pending = null
      if (packet.status === 'resolve') {
        report(p.end)
        p.resolve(packet.data)
      } else {
        p.reject(failure)
      }
    }
    worker.onerror = (event) => {
      event.preventDefault()
      stop(failure)
    }
    worker.onmessageerror = () => stop(failure)
    await run('load', { options: { lstmOnly: true, logging: false, corePath: local('tesseract-core-lstm.js') } }, .04, .20)
    await run('loadLanguage', { langs, options: { langPath: base.href, cacheMethod: 'none', gzip: true, lstmOnly: true } }, .20, .49)
    await run('initialize', { langs, oem: 1, config: {} }, .49, .55)
    const result = await run('recognize', {
      image,
      options: { rotateAuto: true, tessedit_pageseg_mode: '6', user_defined_dpi: '300' },
      output: { text: true },
    }, .55, .99, [image.buffer])
    const text = String(result?.text || '').trim()
    report(1)
    return text
  }

  try {
    return await Promise.race([perform(), interrupted])
  } finally {
    clearTimeout(timer)
    signal?.removeEventListener('abort', cancel)
    finished = true
    // Settle an abandoned job so its async chain cannot retain the image.
    pending?.reject(abortError())
    pending = null
    worker?.terminate()
  }
}

